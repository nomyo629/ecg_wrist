#include "ecglog.h"
#include "acq.h"
#include "ff.h"
#include <stddef.h>
#include <string.h>

_Static_assert(sizeof(ecg_header_t) <= ECG_HEADER_SIZE, "header must fit in one sector");
_Static_assert(offsetof(ecg_header_t, buf_capacity) == 52, "v2 fields must follow the v1 layout (tools/ecg_bin2csv.py)");
_Static_assert(offsetof(ecg_header_t, session) == 60, "v3 fields must follow the v2 layout (tools/ecg_bin2csv.py)");

static FATFS    s_fs;
static FIL      s_file;
static bool     s_open;
static char     s_name[16];
static uint16_t s_num;          /* number of the current / last file */
static uint16_t s_next = 1;     /* first number to try for the next file */
static uint32_t s_count;
static uint16_t s_sps, s_session, s_segment;
static uint32_t s_start_ms;

/* Records are staged into a whole sector before f_write (fewer, aligned writes). */
static uint32_t s_sec[128];
static uint32_t s_fill;

bool ecglog_mount(void)
{
    s_next = 1;                 /* card may have been swapped: rescan */
    return f_mount(&s_fs, "", 1) == FR_OK;
}

bool ecglog_write_text(const char *name, const char *text, uint32_t len)
{
    FIL f;
    UINT bw;
    if (f_open(&f, name, FA_WRITE | FA_CREATE_ALWAYS) != FR_OK) return false;
    bool ok = f_write(&f, text, len, &bw) == FR_OK && bw == len;
    return (f_close(&f) == FR_OK) && ok;
}

static void make_name(uint32_t n)
{
    memcpy(s_name, "ECG_0000.BIN", 13);
    for (int i = 7; i >= 4; i--) { s_name[i] = (char)('0' + n % 10u); n /= 10u; }
}

static bool write_header(uint32_t duration_ms, uint32_t dropped, uint32_t high_water)
{
    static uint8_t hdr[ECG_HEADER_SIZE];
    ecg_header_t h;
    memset(&h, 0, sizeof h);
    memcpy(h.magic, ECG_MAGIC, 8);
    h.version        = ECG_VERSION;
    h.header_size    = ECG_HEADER_SIZE;
    h.nominal_sps    = s_sps;
    h.adc_bits       = 24;
    h.pga_gain       = 1;
    h.vref_uv        = 3300000u;
    h.record_size    = 4;
    h.sample_count   = s_count;
    h.duration_ms    = duration_ms;
    h.dropped        = dropped;
    memcpy(h.frontend, "AD8232+ADS1220", 14);
    h.buf_capacity   = ACQ_BUF_LEN;
    h.buf_high_water = high_water;
    h.session        = s_session;
    h.segment        = s_segment;
    h.seg_start_ms   = s_start_ms;

    memset(hdr, 0, sizeof hdr);
    memcpy(hdr, &h, sizeof h);
    UINT bw;
    return f_write(&s_file, hdr, sizeof hdr, &bw) == FR_OK && bw == sizeof hdr;
}

bool ecglog_open(uint16_t nominal_sps, uint16_t session, uint16_t segment, uint32_t start_ms)
{
    FILINFO fi;
    uint32_t n;
    for (n = s_next; n <= 9999u; n++) {
        make_name(n);
        if (f_stat(s_name, &fi) == FR_NO_FILE) break;
    }
    if (n > 9999u) return false;
    if (f_open(&s_file, s_name, FA_WRITE | FA_CREATE_NEW) != FR_OK) return false;

    s_num      = (uint16_t)n;
    s_next     = (uint16_t)(n + 1u);
    s_open     = true;
    s_count    = 0;
    s_fill     = 0;
    s_sps      = nominal_sps;
    s_session  = session ? session : s_num;
    s_segment  = segment;
    s_start_ms = start_ms;
    if (!write_header(0, 0, 0) || f_sync(&s_file) != FR_OK) {
        f_close(&s_file);
        s_open = false;
        return false;
    }
    return true;
}

bool ecglog_is_open(void) { return s_open; }

uint16_t ecglog_number(void) { return s_num; }

static bool flush_sector(void)
{
    if (!s_fill) return true;
    UINT bw, len = s_fill * sizeof(uint32_t);
    if (f_write(&s_file, s_sec, len, &bw) != FR_OK || bw != len) return false;
    s_fill = 0;
    return true;
}

bool ecglog_write(const uint32_t *rec, uint32_t n)
{
    if (!s_open) return false;
    while (n--) {
        s_sec[s_fill++] = *rec++;
        s_count++;
        if (s_fill == 128u && !flush_sector()) return false;
    }
    return true;
}

bool ecglog_sync(void)
{
    return s_open && f_sync(&s_file) == FR_OK;
}

bool ecglog_close(uint32_t end_ms, uint32_t dropped, uint32_t high_water)
{
    if (!s_open) return false;
    uint32_t duration = (end_ms > s_start_ms) ? end_ms - s_start_ms : 0;
    bool ok = flush_sector();
    ok = ok && f_lseek(&s_file, 0) == FR_OK && write_header(duration, dropped, high_water);
    ok = (f_close(&s_file) == FR_OK) && ok;
    s_open = false;
    return ok;
}
