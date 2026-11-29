/* ECG recording files on the SD card: ECG_nnnn.BIN
 *
 * One file = one continuous segment of valid data (electrodes on, settled).
 * When the electrodes come off the file is closed; when they are back a new
 * file is started. Files of one recording session share `session` (= the
 * number of the session's first file) and are ordered by `segment`.
 *
 * Layout (little endian):
 *   [0..511]   ecg_header_t, zero padded to 512 bytes
 *   [512..]    uint32 samples: bits 0..23 ADS1220 code (24-bit two's
 *              complement), bit 27 GAP (samples dropped before this one)
 *
 * Timing: seg_start_ms is the time of the first sample since the session
 * started; duration_ms is first -> last sample, so the measured rate is
 * (sample_count - 1) / duration. sample_count / duration_ms / buf_high_water
 * are 0 if the file was not closed normally (power loss).
 */
#pragma once
#include <stdbool.h>
#include <stdint.h>

#define ECG_MAGIC        "ECGWRST1"
#define ECG_HEADER_SIZE  512u
#define ECG_VERSION      3

typedef struct __attribute__((packed)) {
    char     magic[8];          /* "ECGWRST1" */
    uint16_t version;           /* 3 */
    uint16_t header_size;       /* 512 */
    uint16_t nominal_sps;       /* ADS1220 data rate setting */
    uint8_t  adc_bits;          /* 24 */
    uint8_t  pga_gain;          /* 1 */
    uint32_t vref_uv;           /* 3300000 (VREF = AVDD, nominal) */
    uint32_t record_size;       /* 4 */
    uint32_t sample_count;      /* samples in this file (filled on close) */
    uint32_t duration_ms;       /* first -> last sample, MCU HSE clock (filled on close) */
    uint32_t dropped;           /* samples lost to buffer overflow, whole session so far */
    char     frontend[16];      /* "AD8232+ADS1220" */
    /* version >= 2 */
    uint32_t buf_capacity;      /* ring buffer size, records (8192) */
    uint32_t buf_high_water;    /* peak records waiting, whole session so far (filled on close) */
    /* version >= 3 */
    uint16_t session;           /* file number of the session's first file */
    uint16_t segment;           /* 0, 1, 2 ... within the session */
    uint32_t seg_start_ms;      /* first sample, ms since the session started */
} ecg_header_t;

bool        ecglog_mount(void);
bool        ecglog_write_text(const char *name, const char *text, uint32_t len);  /* overwrite */
bool        ecglog_open(uint16_t nominal_sps, uint16_t session, uint16_t segment,
                        uint32_t start_ms);   /* session 0 = this file starts a session */
bool        ecglog_is_open(void);
uint16_t    ecglog_number(void);              /* nnnn of the current / last file */
bool        ecglog_write(const uint32_t *rec, uint32_t n);
bool        ecglog_sync(void);
bool        ecglog_close(uint32_t end_ms, uint32_t dropped, uint32_t high_water);
                                              /* end_ms = time of last sample, 0 = unknown */
