/* ECG_Wrist firmware — AD8232 -> ADS1220 (1000 SPS) -> microSD
 *
 * Behaviour
 *   - Power-up: initialise, then start a recording session.
 *   - Only valid data is recorded. Each continuous stretch with the
 *     electrodes on (after settling) becomes its own file ECG_nnnn.BIN.
 *     When the electrodes come off the file is closed and the ADS1220 is
 *     powered down; when they are back a new file is started.
 *   - User key (PA0): stop the session / start a new session.
 *   - KEY held while pressing NRST (or powering up): HSI is trimmed against
 *     the crystal and the ROM USB DFU bootloader starts (firmware update).
 *   - While stopped, the AD8232 is shut down (SDN low) and the ADS1220 is
 *     powered down.
 *
 * LED (PC13)
 *   recording valid data       : short flash every 1 s
 *   electrodes off / settling  : blink 2 Hz (nothing is recorded)
 *   stopped                    : short flash every 3 s
 *   error                      : N blinks, pause   (1 = clock, 2 = ADC, 3 = SD)
 */
#include "acq.h"
#include "ad8232.h"
#include "ads1220.h"
#include "board.h"
#include "clock.h"
#include "dfu_entry.h"
#include "ecglog.h"

#define DATA_RATE        ADS_DR_1000
#define SYNC_INTERVAL_MS 2000u      /* f_sync period: limits data lost on power cut */
#define REC_DIAG_MS      10000u     /* REC_DIAG.TXT written this long after recording starts */
#define BOOT_DIAG        0          /* 1 = ADC_DIAG.TXT at boot (21.5 s trace); 0 = start recording at once */

typedef enum { ST_IDLE, ST_REC, ST_ERROR } state_t;
enum { ERR_NONE = 0, ERR_CLOCK = 1, ERR_ADC = 2, ERR_SD = 3 };

static state_t  s_state;
static uint8_t  s_err;
static bool     s_adc_ok;
static uint32_t s_t_sync;
static uint16_t s_session;          /* number of the session's first file, 0 = none yet */
static bool     s_mark_pending;     /* marker seen, its timestamp record comes next */
static uint32_t s_mark;
static uint32_t s_chunk[512];

static void board_init(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOBEN | RCC_AHB1ENR_GPIOCEN;
    (void)RCC->AHB1ENR;

    led_off();
    gpio_mode(LED_PORT, LED_PIN, GPIO_OUT);

    gpio_mode(KEY_PORT, KEY_PIN, GPIO_IN);
    gpio_pull(KEY_PORT, KEY_PIN, PULL_UP);
}

static bool key_event(void)            /* debounced press edge */
{
    static bool stable, last_raw;
    static uint32_t t_change;
    bool raw = key_pressed();
    uint32_t now = millis();
    if (raw != last_raw) { last_raw = raw; t_change = now; }
    if ((uint32_t)(now - t_change) >= 30u && stable != raw) {
        stable = raw;
        return stable;
    }
    return false;
}

static void led_update(void)
{
    uint32_t t = millis();
    bool on;
    switch (s_state) {
    case ST_REC:
        on = acq_paused() ? ((t % 500u) < 250u) : ((t % 1000u) < 50u);
        break;
    case ST_IDLE:
        on = (t % 3000u) < 20u;
        break;
    default: {                          /* N blinks of 150 ms, then a pause */
        uint32_t period = s_err * 400u + 1500u;
        uint32_t p = t % period;
        on = (p < s_err * 400u) && ((p % 400u) < 150u);
        break;
    }
    }
    if (on) led_on(); else led_off();
}

static void fail(uint8_t code)
{
    s_err = code;
    s_state = ST_ERROR;
}

/* ---- ring-buffer records -> files ---------------------------------------- */

static bool close_file(uint32_t end_ms)
{
    if (!ecglog_is_open()) return true;
    return ecglog_close(end_ms, acq_dropped(), acq_high_water());
}

static bool on_marker(uint32_t mark, uint32_t t_ms)
{
    switch (ACQ_MARK_TYPE(mark)) {
    case ACQ_MARK_START:
        if (!close_file(0)) return false;           /* only if an END marker was lost */
        if (!ecglog_open(ads1220_rate_sps(DATA_RATE), s_session,
                         (uint16_t)ACQ_MARK_SEGMENT(mark), t_ms)) return false;
        if (!s_session) s_session = ecglog_number();
        s_t_sync = millis();
        return true;
    case ACQ_MARK_END:
        return close_file(t_ms);
    default:
        return true;
    }
}

static bool process(const uint32_t *rec, uint32_t n)
{
    for (uint32_t i = 0; i < n; i++) {
        uint32_t r = rec[i];
        if (s_mark_pending) {
            s_mark_pending = false;
            if (!on_marker(s_mark, r)) return false;
        } else if (ACQ_REC_IS_MARKER(r)) {
            s_mark = r;
            s_mark_pending = true;
        } else if (ecglog_is_open()) {
            if (!ecglog_write(&r, 1)) return false;
        }
    }
    return true;
}

/* ---- ADC diagnostics (written to ADC_DIAG.TXT at boot) ------------------ */

static char *put_str(char *p, const char *t) { while (*t) *p++ = *t++; return p; }

static char *put_int(char *p, int32_t v)
{
    char b[12];
    int i = 0;
    uint32_t u = v < 0 ? (uint32_t)(-(int64_t)v) : (uint32_t)v;
    if (v < 0) *p++ = '-';
    do { b[i++] = (char)('0' + u % 10u); u /= 10u; } while (u);
    while (i) *p++ = b[--i];
    return p;
}

/* Reads every ADS1220 input and two internal references so wiring or
 * pin-label problems can be told apart from firmware problems. */
static void adc_diagnostics(void)
{
    static const struct { uint8_t mux; const char *name; } ch[] = {
        { 8,  "AIN0-AVSS" },
        { 9,  "AIN1-AVSS" },
        { 10, "AIN2-AVSS" },
        { 11, "AIN3-AVSS" },
        { 13, "(AVDD-AVSS)/4 monitor: uses internal 2.048 V ref, AVDD = code*8.192/8388608 V (mV column assumes 3.3 V ref, ignore)" },
        { 14, "inputs shorted to mid-supply (expect ~0)" },
    };
    static char buf[3072];
    char *p = buf;

    ad8232_enable(true);
    delay_ms(1500);                      /* AD8232 output settles */
    p = put_str(p, AD8232_TWO_ELECTRODE ? "AD8232 mode: 2-electrode (AC lead-off, LO+ only)\r\n"
                                        : "AD8232 mode: 3-electrode (DC lead-off, LO+ and LO-)\r\n");
    p = put_str(p, "ADS1220 diagnostics: VREF = AVDD (3.3 V nominal), PGA bypassed, 32-sample average\r\n");
    for (uint32_t i = 0; i < sizeof ch / sizeof ch[0]; i++) {
        bool ok;
        int32_t c = ads1220_measure_mux(ch[i].mux, 32, &ok);
        p = put_str(p, ch[i].name);
        p = put_str(p, ": ");
        if (ok) {
            p = put_str(p, "code=");
            p = put_int(p, c);
            p = put_str(p, "  mV=");
            p = put_int(p, (int32_t)((int64_t)c * 3300 / 8388608));
        } else {
            p = put_str(p, "DRDY timeout");
        }
        p = put_str(p, "\r\n");
    }

    /* Trace: AIN0 and the raw LO+/LO- pins every 0.5 s for 20 s while the LED
     * is on. Attaching / removing the electrodes during the trace shows whether
     * the AD8232 output actually reaches AIN0 and whether lead-off works. */
    p = put_str(p, "\r\nTrace while the LED is on (20 s, every 0.5 s). Attach / remove the electrodes during it.\r\n"
                   "LO+ / LO- are raw pin levels: 1 = high (electrode off). Expected with electrodes on: AIN0 ~1650 mV, LO+=0\r\n");
    led_on();
    uint32_t t0 = millis();
    for (uint32_t k = 0; k < 40; k++) {
        while ((uint32_t)(millis() - t0) < k * 500u) { }
        bool ok;
        int32_t c = ads1220_measure_mux(8, 16, &ok);
        bool lop = gpio_read(AD_LOP_PORT, AD_LOP_PIN);
        bool lon = gpio_read(AD_LON_PORT, AD_LON_PIN);
        p = put_str(p, "t=");
        p = put_int(p, (int32_t)(k * 500u));
        p = put_str(p, " ms  AIN0 mV=");
        p = ok ? put_int(p, (int32_t)((int64_t)c * 3300 / 8388608)) : put_str(p, "timeout");
        p = put_str(p, lop ? "  LO+=1" : "  LO+=0");
        p = put_str(p, lon ? "  LO-=1\r\n" : "  LO-=0\r\n");
    }
    led_off();

    /* AD8232 stays on: recording starts right after, and a shutdown/restart
     * cycle would make the high-pass filters and lead-off detection settle again. */
    ecglog_write_text("ADC_DIAG.TXT", buf, (uint32_t)(p - buf));
}

/* Ten seconds into recording: what the acquisition state machine saw. */
static void rec_diagnostics(void)
{
    static char b[512];
    acq_debug_t d;
    acq_debug(&d);
    static const char *const st[] = { "idle", "settling", "run", "off (lead-off, ADC paused)" };
    char *p = b;
    p = put_str(p, "Recording mode, first 10 s\r\n");
    p = put_str(p, "DRDY interrupts: ");
    p = put_int(p, (int32_t)d.drdy);
    p = put_str(p, " (expect ~10000 if the ADC ran the whole time)\r\n");
    p = put_str(p, "  of which LO high: ");
    p = put_int(p, (int32_t)d.lo_high);
    p = put_str(p, "\r\nADC restarts after lead-off: ");
    p = put_int(p, (int32_t)d.resumes);
    p = put_str(p, "\r\nSegments started: ");
    p = put_int(p, (int32_t)d.segments);
    p = put_str(p, "\r\nState now: ");
    p = put_str(p, d.state < 4 ? st[d.state] : "?");
    p = put_str(p, "\r\nSettle samples left: ");
    p = put_int(p, (int32_t)d.settle_left);
    p = put_str(p, "\r\nECG file open: ");
    p = put_str(p, ecglog_is_open() ? "yes" : "no");
    p = put_str(p, "\r\nLO+ pin now: ");
    p = put_str(p, gpio_read(AD_LOP_PORT, AD_LOP_PIN) ? "1 (off)" : "0 (on)");
    p = put_str(p, "\r\n");
    ecglog_write_text("REC_DIAG.TXT", b, (uint32_t)(p - b));
}

/* ---- session control ----------------------------------------------------- */

static void start_recording(void)
{
    if (!s_adc_ok) {
        s_adc_ok = ads1220_init(DATA_RATE);
        if (!s_adc_ok) { fail(ERR_ADC); return; }
    }
    if (!ecglog_mount()) {              /* fail early if there is no card */
        fail(ERR_SD);
        return;
    }
    s_session = 0;
    s_mark_pending = false;
    acq_start(ads1220_rate_sps(DATA_RATE));
    s_state = ST_REC;
}

static void abort_recording(void)
{
    acq_stop();
    close_file(0);
    fail(ERR_SD);
}

static void stop_recording(void)
{
    acq_stop();                          /* queues the END marker of a running segment */
    bool ok = true;
    uint32_t n;
    while ((n = acq_pop(s_chunk, 512)) != 0) {
        ok = ok && process(s_chunk, n);
    }
    ok = close_file(0) && ok;            /* no-op unless the END marker was lost */
    if (ok) s_state = ST_IDLE; else fail(ERR_SD);
}

static void recording_step(void)
{
    acq_poll();                          /* restart the ADC once the electrodes are back */

    uint32_t n = acq_pop(s_chunk, 512);
    if (n && !process(s_chunk, n)) {
        abort_recording();
        return;
    }
    if (ecglog_is_open() && (uint32_t)(millis() - s_t_sync) >= SYNC_INTERVAL_MS) {
        s_t_sync = millis();
        if (!ecglog_sync()) abort_recording();
    }
}

int main(void)
{
    dfu_entry_check();                  /* KEY held at reset -> trimmed HSI -> ROM DFU */
    bool clk_ok = clock_init();
    board_init();
    ad8232_init();
    ad8232_enable(false);

    if (!clk_ok) {
        fail(ERR_CLOCK);                /* SPI timing assumes 96 MHz: do not run */
        for (;;) { led_update(); __WFI(); }
    }

    s_adc_ok = ads1220_init(DATA_RATE);
    if (BOOT_DIAG && s_adc_ok && ecglog_mount()) adc_diagnostics();
    if (s_adc_ok) start_recording(); else fail(ERR_ADC);
    uint32_t t_rec = millis();
    bool rec_diag_done = false;

    for (;;) {
        bool key = key_event();
        switch (s_state) {
        case ST_REC:
            recording_step();
            if (!rec_diag_done && (uint32_t)(millis() - t_rec) >= REC_DIAG_MS) {
                rec_diag_done = true;
                rec_diagnostics();
            }
            if (key && s_state == ST_REC) stop_recording();
            break;
        case ST_IDLE:
        case ST_ERROR:
            if (key) start_recording();   /* also retries after an error */
            break;
        }
        led_update();
        __WFI();                          /* wake on SysTick (1 ms) or DRDY */
    }
}
