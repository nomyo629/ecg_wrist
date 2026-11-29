/* FatFs low-level glue -> sdcard.c (single drive 0) */
#include "ff.h"
#include "diskio.h"
#include "sdcard.h"

static DSTATUS s_stat = STA_NOINIT;

DSTATUS disk_status(BYTE pdrv)
{
    return pdrv ? STA_NOINIT : s_stat;
}

DSTATUS disk_initialize(BYTE pdrv)
{
    if (pdrv) return STA_NOINIT;
    s_stat = sd_init() ? 0 : STA_NOINIT;
    return s_stat;
}

DRESULT disk_read(BYTE pdrv, BYTE *buff, LBA_t sector, UINT count)
{
    if (pdrv || !count) return RES_PARERR;
    if (s_stat & STA_NOINIT) return RES_NOTRDY;
    return sd_read(buff, (uint32_t)sector, count) ? RES_OK : RES_ERROR;
}

DRESULT disk_write(BYTE pdrv, const BYTE *buff, LBA_t sector, UINT count)
{
    if (pdrv || !count) return RES_PARERR;
    if (s_stat & STA_NOINIT) return RES_NOTRDY;
    return sd_write(buff, (uint32_t)sector, count) ? RES_OK : RES_ERROR;
}

DRESULT disk_ioctl(BYTE pdrv, BYTE cmd, void *buff)
{
    (void)buff;
    if (pdrv) return RES_PARERR;
    if (s_stat & STA_NOINIT) return RES_NOTRDY;
    switch (cmd) {
    case CTRL_SYNC: return sd_sync() ? RES_OK : RES_ERROR;
    default:        return RES_PARERR;
    }
}
