#include "acq.h"
#include "ad8232.h"
#include "ads1220.h"
#include "clock.h"
#include "stm32f4xx.h"

/* Discard windows (AD8232 datasheet: HPF needs time to settle) */
#define SETTLE_START_MS     1000u
#define SETTLE_RECONNECT_MS 1500u
/* Lead-off must persist this long before it counts. In 2-electrode AC mode,
 * mains interference makes LO+ blip once per 60 Hz cycle (bench, 2026-11-29:
 * 600 blips in 10 s, ~8 % of samples), which restarted settling forever. */
#define LEADOFF_DEBOUNCE_MS 200u

typedef enum {
    A_IDLE,         /* acquisition stopped */
    A_SETTLING,     /* ADC running, samples discarded */
    A_RUN,          /* ADC running, samples recorded */
    A_OFF           /* electrodes off: ADC powered down, waiting in acq_poll() */
} astate_t;

static uint32_t          s_buf[ACQ_BUF_LEN];
static volatile uint32_t s_head;          /* written by the producer only */
static volatile uint32_t s_tail;          /* written by main only */
static volatile uint32_t s_dropped;
static volatile uint32_t s_high_water;
static volatile bool     s_gap;
static volatile astate_t s_state;
static uint32_t          s_settle_left, s_settle_reconn;
static uint32_t          s_lo_run, s_lo_debounce;   /* consecutive LO-high samples, threshold */
static uint32_t          s_segment;
static uint32_t          s_t0;             /* millis() at acq_start */
static uint32_t          s_last_ms;        /* time of the last recorded sample */
static volatile uint32_t s_dbg_drdy, s_dbg_lohigh, s_dbg_resumes, s_dbg_segments;

/* ---- producer side (DRDY ISR, or main with EXTI0 masked) ----------------- */

static bool push(const uint32_t *rec, uint32_t n)
{
    uint32_t h = s_head;
    uint32_t fill = h - s_tail;
    if (fill + n > ACQ_BUF_LEN) {
        s_dropped += n;
        s_gap = true;
        s_high_water = ACQ_BUF_LEN;
        return false;
    }
    for (uint32_t i = 0; i < n; i++) s_buf[(h + i) & (ACQ_BUF_LEN - 1u)] = rec[i];
    __DMB();
    s_head = h + n;
    if (fill + n > s_high_water) s_high_water = fill + n;
    return true;
}

static bool push_marker(uint32_t type, uint32_t t_ms)
{
    uint32_t m[2] = { ACQ_REC_MARKER | (type << 24) | (s_segment & 0x00FFFFFFu), t_ms };
    return push(m, 2);
}

static void push_sample(int32_t raw, uint32_t t_ms)
{
    uint32_t r = (uint32_t)raw & 0x00FFFFFFu;
    if (s_gap) r |= (uint32_t)ACQ_F_GAP << 24;
    if (push(&r, 1)) s_gap = false;
    s_last_ms = t_ms;
}

static void end_segment(void)
{
    push_marker(ACQ_MARK_END, s_last_ms);   /* if this is lost, main closes on the next START */
    s_segment++;
}

void ads1220_on_drdy(void)
{
    int32_t raw = ads1220_read_data();
    uint8_t lo  = ad8232_leadoff();
    uint32_t now = millis() - s_t0;
    s_dbg_drdy++;
    if (lo) { s_dbg_lohigh++; s_lo_run++; } else { s_lo_run = 0; }
    bool off = s_lo_run >= s_lo_debounce;          /* short blips are ignored */

    switch (s_state) {
    case A_RUN:
        if (off) break;                             /* -> pause below */
        push_sample(raw, now);
        return;

    case A_SETTLING:
        if (off) break;
        if (s_settle_left) { s_settle_left--; return; }
        if (!push_marker(ACQ_MARK_START, now)) return;   /* buffer full: retry next sample */
        s_state = A_RUN;
        s_dbg_segments++;
        push_sample(raw, now);
        return;

    default:                                        /* A_OFF / A_IDLE: conversion that */
        return;                                     /* finished after POWERDOWN */
    }

    /* electrodes came off */
    if (s_state == A_RUN) end_segment();
    s_state = A_OFF;
    ads1220_pause();
}

/* ---- main side ----------------------------------------------------------- */

void acq_start(uint16_t rate_sps)
{
    s_head = s_tail = 0;
    s_dropped = 0;
    s_high_water = 0;
    s_gap = false;
    s_segment = 0;
    s_settle_reconn = (uint32_t)rate_sps * SETTLE_RECONNECT_MS / 1000u;
    s_settle_left   = (uint32_t)rate_sps * SETTLE_START_MS / 1000u;
    s_lo_debounce   = (uint32_t)rate_sps * LEADOFF_DEBOUNCE_MS / 1000u;
    s_lo_run        = 0;
    s_t0 = millis();
    s_last_ms = 0;
    s_dbg_drdy = s_dbg_lohigh = s_dbg_resumes = s_dbg_segments = 0;
    s_state = A_SETTLING;

    ad8232_enable(true);
    ads1220_start();
}

void acq_poll(void)
{
    if (s_state != A_OFF || ad8232_leadoff()) return;

    NVIC_DisableIRQ(EXTI0_IRQn);                /* SPI1 is shared with the ISR */
    s_settle_left = s_settle_reconn;
    s_lo_run = 0;
    s_state = A_SETTLING;
    s_dbg_resumes++;
    ads1220_resume();
    NVIC_EnableIRQ(EXTI0_IRQn);
}

void acq_stop(void)
{
    NVIC_DisableIRQ(EXTI0_IRQn);
    if (s_state == A_RUN) end_segment();
    s_state = A_IDLE;
    ads1220_stop();
    ad8232_enable(false);
}

uint32_t acq_pop(uint32_t *dst, uint32_t max)
{
    uint32_t t = s_tail;
    uint32_t n = s_head - t;
    if (n > max) n = max;
    for (uint32_t i = 0; i < n; i++) dst[i] = s_buf[(t + i) & (ACQ_BUF_LEN - 1u)];
    __DMB();
    s_tail = t + n;
    return n;
}

uint32_t acq_dropped(void) { return s_dropped; }

uint32_t acq_high_water(void) { return s_high_water; }

bool acq_paused(void) { return s_state != A_RUN; }

void acq_debug(acq_debug_t *d)
{
    d->drdy = s_dbg_drdy;
    d->lo_high = s_dbg_lohigh;
    d->resumes = s_dbg_resumes;
    d->state = (uint32_t)s_state;
    d->settle_left = s_settle_left;
    d->segments = s_dbg_segments;
}
