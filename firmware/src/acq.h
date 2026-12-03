/* Acquisition: DRDY interrupt -> ring buffer.
 *
 * Only valid data reaches the buffer. When the electrodes come off, the
 * running segment is ended and the ADS1220 is powered down (the AD8232 stays
 * on so it can see the electrodes come back). acq_poll() restarts the ADC
 * when they are back; after the settling time a new segment begins.
 *
 * Ring-buffer records (uint32_t):
 *   sample : bit 31 = 0. bits 0..23 = ADS1220 code (24-bit two's complement),
 *            bits 24..30 = flags (ACQ_F_*)
 *   marker : bit 31 = 1. bits 24..30 = ACQ_MARK_*, bits 0..23 = segment index.
 *            The NEXT record is a timestamp: ms since acq_start().
 *            SEG_START carries the time of the segment's first sample,
 *            SEG_END the time of its last sample.
 */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define ACQ_F_GAP        0x08u   /* samples were dropped right before this one */

#define ACQ_REC_MARKER   0x80000000u
#define ACQ_MARK_START   1u
#define ACQ_MARK_END     2u
#define ACQ_REC_IS_MARKER(r)   (((r) & ACQ_REC_MARKER) != 0)
#define ACQ_MARK_TYPE(r)       (((r) >> 24) & 0x7Fu)
#define ACQ_MARK_SEGMENT(r)    ((r) & 0x00FFFFFFu)

#define ACQ_BUF_LEN      8192u   /* power of two; 32 KB, ~8 s at 1000 SPS */

void     acq_start(uint16_t rate_sps);  /* resets buffer, enables AD8232 + ADC */
void     acq_stop(void);                /* ends the running segment, ADC off, AD8232 shutdown */
void     acq_poll(void);                /* call from the main loop: resumes after lead-off */
uint32_t acq_pop(uint32_t *dst, uint32_t max);
uint32_t acq_dropped(void);             /* total dropped since acq_start */
uint32_t acq_high_water(void);          /* most records waiting in the buffer since acq_start */
bool     acq_paused(void);              /* true while electrodes are off or settling */

typedef struct {
    uint32_t drdy;          /* DRDY interrupts since acq_start */
    uint32_t lo_high;       /* of those, how many saw LO+/LO- high */
    uint32_t resumes;       /* ADC restarts after lead-off */
    uint32_t state;         /* 0 idle, 1 settling, 2 run, 3 off */
    uint32_t settle_left;   /* samples still to discard */
    uint32_t segments;      /* segments started */
} acq_debug_t;
void     acq_debug(acq_debug_t *d);     /* bench diagnostics (REC_DIAG.TXT) */
