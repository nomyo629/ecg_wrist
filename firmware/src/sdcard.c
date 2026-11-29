#include "sdcard.h"
#include "board.h"
#include "clock.h"
#include "spi.h"

#define CMD0    0               /* GO_IDLE_STATE */
#define CMD1    1               /* SEND_OP_COND (MMC) */
#define CMD8    8               /* SEND_IF_COND */
#define CMD12   12              /* STOP_TRANSMISSION */
#define CMD16   16              /* SET_BLOCKLEN */
#define CMD17   17              /* READ_SINGLE_BLOCK */
#define CMD18   18              /* READ_MULTIPLE_BLOCK */
#define CMD24   24              /* WRITE_BLOCK */
#define CMD25   25              /* WRITE_MULTIPLE_BLOCK */
#define CMD55   55              /* APP_CMD */
#define CMD58   58              /* READ_OCR */
#define ACMD23  (0x80 | 23)     /* SET_WR_BLK_ERASE_COUNT */
#define ACMD41  (0x80 | 41)     /* SD_SEND_OP_COND */

#define CT_MMC   0x01
#define CT_SD1   0x02
#define CT_SD2   0x04
#define CT_BLOCK 0x08           /* block addressing (SDHC/SDXC) */

/* SPI2 DMA (RM0383 Table 27): RX = DMA1 Stream 3 ch 0, TX = DMA1 Stream 4 ch 0 */
#define DMA_RX          DMA1_Stream3
#define DMA_TX          DMA1_Stream4
#define DMA_RX_FLAGS    (DMA_LIFCR_CTCIF3 | DMA_LIFCR_CHTIF3 | DMA_LIFCR_CTEIF3 | DMA_LIFCR_CDMEIF3 | DMA_LIFCR_CFEIF3)
#define DMA_TX_FLAGS    (DMA_HIFCR_CTCIF4 | DMA_HIFCR_CHTIF4 | DMA_HIFCR_CTEIF4 | DMA_HIFCR_CDMEIF4 | DMA_HIFCR_CFEIF4)
#define DMA_TIMEOUT_MS  50u
/* Card busy limit. Spec: 250 ms (SDHC) / 500 ms (SDXC), but some cards stall
 * longer during internal housekeeping. The CPU sleeps while waiting and the
 * 8192-sample ring buffer (~8 s) absorbs the delay. */
#define SD_BUSY_TIMEOUT_MS 2000u

static uint8_t s_type;
static volatile bool s_dma_done, s_dma_err;
static uint8_t s_dma_ff = 0xFF;      /* TX source when only receiving (RAM, not flash) */
static uint8_t s_dma_sink;           /* RX target when only transmitting */

static inline uint8_t xchg(uint8_t b) { return spi_xfer(SD_SPI, b); }

/* Poll the card until it releases MISO (0xFF). Between polls the CPU sleeps
 * until the next interrupt (SysTick 1 ms or ADS1220 DRDY). */
static bool wait_ready(uint32_t ms)
{
    uint32_t t0 = millis();
    for (;;) {
        if (xchg(0xFF) == 0xFF) return true;
        if ((uint32_t)(millis() - t0) >= ms) return false;
        __WFI();
    }
}

void DMA1_Stream3_IRQHandler(void)
{
    uint32_t isr = DMA1->LISR;
    if (isr & (DMA_LISR_TEIF3 | DMA_LISR_DMEIF3)) s_dma_err = true;
    if (isr & (DMA_LISR_TCIF3 | DMA_LISR_TEIF3 | DMA_LISR_DMEIF3)) s_dma_done = true;
    DMA1->LIFCR = DMA_RX_FLAGS;
}

static void dma_init(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_DMA1EN;
    (void)RCC->AHB1ENR;
    NVIC_SetPriority(DMA1_Stream3_IRQn, 2);    /* below ADS1220 DRDY (1) */
    NVIC_EnableIRQ(DMA1_Stream3_IRQn);
}

/* Full-duplex block transfer on SPI2 by DMA. tx == NULL sends 0xFF bytes,
 * rx == NULL discards received bytes. The CPU sleeps until RX completes,
 * which also guarantees every byte has been clocked out. */
static bool dma_xfer(const uint8_t *tx, uint8_t *rx, uint32_t len)
{
    spi_wait_idle(SD_SPI);
    (void)SD_SPI->DR;                           /* drop any stale RX byte */
    (void)SD_SPI->SR;

    DMA_RX->CR = 0;
    DMA_TX->CR = 0;
    while ((DMA_RX->CR | DMA_TX->CR) & DMA_SxCR_EN) { }
    DMA1->LIFCR = DMA_RX_FLAGS;
    DMA1->HIFCR = DMA_TX_FLAGS;

    DMA_RX->PAR  = (uint32_t)&SD_SPI->DR;
    DMA_RX->M0AR = (uint32_t)(rx ? rx : &s_dma_sink);
    DMA_RX->NDTR = len;
    DMA_RX->CR   = (rx ? DMA_SxCR_MINC : 0) | DMA_SxCR_TCIE | DMA_SxCR_TEIE | DMA_SxCR_DMEIE
                 | DMA_SxCR_PL_1;               /* channel 0, periph -> mem, bytes */

    DMA_TX->PAR  = (uint32_t)&SD_SPI->DR;
    DMA_TX->M0AR = (uint32_t)(tx ? tx : &s_dma_ff);
    DMA_TX->NDTR = len;
    DMA_TX->CR   = (tx ? DMA_SxCR_MINC : 0) | DMA_SxCR_DIR_0;   /* channel 0, mem -> periph */

    s_dma_done = false;
    s_dma_err  = false;
    DMA_RX->CR |= DMA_SxCR_EN;
    DMA_TX->CR |= DMA_SxCR_EN;
    SD_SPI->CR2 |= SPI_CR2_RXDMAEN;             /* RX first (RM0383 SPI DMA procedure) */
    SD_SPI->CR2 |= SPI_CR2_TXDMAEN;

    uint32_t t0 = millis();
    while (!s_dma_done) {
        if ((uint32_t)(millis() - t0) >= DMA_TIMEOUT_MS) { s_dma_err = true; break; }
        __WFI();
    }

    while (!(SD_SPI->SR & SPI_SR_TXE)) { }
    spi_wait_idle(SD_SPI);
    SD_SPI->CR2 &= ~(SPI_CR2_TXDMAEN | SPI_CR2_RXDMAEN);
    DMA_RX->CR = 0;
    DMA_TX->CR = 0;
    (void)SD_SPI->DR;
    (void)SD_SPI->SR;
    return !s_dma_err;
}

static void deselect(void)
{
    spi_wait_idle(SD_SPI);
    gpio_set(SD_CS_PORT, SD_CS_PIN);
    xchg(0xFF);                 /* one extra clock so the card releases MISO */
}

static bool select(void)
{
    gpio_clr(SD_CS_PORT, SD_CS_PIN);
    xchg(0xFF);
    if (wait_ready(SD_BUSY_TIMEOUT_MS)) return true;
    deselect();
    return false;
}

static uint8_t send_cmd(uint8_t cmd, uint32_t arg)
{
    if (cmd & 0x80) {           /* ACMD<n> = CMD55 + CMD<n> */
        cmd &= 0x7F;
        uint8_t r = send_cmd(CMD55, 0);
        if (r > 1) return r;
    }
    if (cmd != CMD12) {
        deselect();
        if (!select()) return 0xFF;
    }
    xchg(0x40 | cmd);
    xchg((uint8_t)(arg >> 24));
    xchg((uint8_t)(arg >> 16));
    xchg((uint8_t)(arg >> 8));
    xchg((uint8_t)arg);
    uint8_t crc = 0x01;
    if (cmd == CMD0) crc = 0x95;
    if (cmd == CMD8) crc = 0x87;
    xchg(crc);
    if (cmd == CMD12) xchg(0xFF);   /* skip stuff byte */

    uint8_t r, n = 10;
    do { r = xchg(0xFF); } while ((r & 0x80) && --n);
    return r;
}

static bool rcvr_block(uint8_t *buf, uint32_t len)
{
    uint8_t token;
    uint32_t t0 = millis();
    for (;;) {
        token = xchg(0xFF);
        if (token != 0xFF || (uint32_t)(millis() - t0) >= 200) break;
        __WFI();
    }
    if (token != 0xFE) return false;
    if (!dma_xfer(0, buf, len)) return false;
    xchg(0xFF); xchg(0xFF);     /* discard CRC */
    return true;
}

static bool xmit_block(const uint8_t *buf, uint8_t token)
{
    if (!wait_ready(SD_BUSY_TIMEOUT_MS)) return false;
    xchg(token);
    if (token == 0xFD) return true;     /* stop-tran token, no data */
    if (!dma_xfer(buf, 0, 512)) return false;
    xchg(0xFF); xchg(0xFF);             /* dummy CRC */
    return (xchg(0xFF) & 0x1F) == 0x05; /* data accepted */
}

static void bus_init(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOBEN;
    RCC->APB1ENR |= RCC_APB1ENR_SPI2EN;
    (void)RCC->APB1ENR;

    gpio_set(SD_CS_PORT, SD_CS_PIN);
    gpio_mode(SD_CS_PORT, SD_CS_PIN, GPIO_OUT);
    gpio_speed(SD_CS_PORT, SD_CS_PIN, SPEED_FAST);

    gpio_af(SD_SCK_PORT, SD_SCK_PIN, 5);
    gpio_af(SD_MISO_PORT, SD_MISO_PIN, 5);
    gpio_af(SD_MOSI_PORT, SD_MOSI_PIN, 5);
    gpio_pull(SD_MISO_PORT, SD_MISO_PIN, PULL_UP);   /* card DO is open while idle */
    gpio_speed(SD_SCK_PORT, SD_SCK_PIN, SPEED_FAST);
    gpio_speed(SD_MOSI_PORT, SD_MOSI_PIN, SPEED_FAST);
}

bool sd_init(void)
{
    uint8_t ocr[4];

    bus_init();
    dma_init();
    spi_init(SD_SPI, SPI_DIV128, 0);    /* 48 MHz / 128 = 375 kHz for init */
    s_type = 0;

    delay_ms(10);
    gpio_set(SD_CS_PORT, SD_CS_PIN);
    for (int i = 0; i < 10; i++) xchg(0xFF);   /* >= 74 clocks with CS high */

    uint8_t ty = 0;
    if (send_cmd(CMD0, 0) == 1) {
        uint32_t t0 = millis();
        if (send_cmd(CMD8, 0x1AA) == 1) {                    /* SD v2 */
            for (int i = 0; i < 4; i++) ocr[i] = xchg(0xFF);
            if (ocr[2] == 0x01 && ocr[3] == 0xAA) {
                while ((uint32_t)(millis() - t0) < 1000 && send_cmd(ACMD41, 1UL << 30)) { }
                if ((uint32_t)(millis() - t0) < 1000 && send_cmd(CMD58, 0) == 0) {
                    for (int i = 0; i < 4; i++) ocr[i] = xchg(0xFF);
                    ty = (ocr[0] & 0x40) ? (CT_SD2 | CT_BLOCK) : CT_SD2;
                }
            }
        } else {                                             /* SD v1 or MMC */
            uint8_t cmd;
            if (send_cmd(ACMD41, 0) <= 1) { ty = CT_SD1; cmd = ACMD41; }
            else                          { ty = CT_MMC; cmd = CMD1; }
            while ((uint32_t)(millis() - t0) < 1000 && send_cmd(cmd, 0)) { }
            if ((uint32_t)(millis() - t0) >= 1000 || send_cmd(CMD16, 512) != 0) ty = 0;
        }
    }
    s_type = ty;
    deselect();

    if (ty) spi_set_div(SD_SPI, SPI_DIV4);   /* 12 MHz for data transfer */
    return ty != 0;
}

bool sd_is_ready(void) { return s_type != 0; }

bool sd_read(uint8_t *buf, uint32_t sector, uint32_t count)
{
    if (!s_type || !count) return false;
    if (!(s_type & CT_BLOCK)) sector *= 512u;

    if (count == 1) {
        if (send_cmd(CMD17, sector) == 0 && rcvr_block(buf, 512)) count = 0;
    } else if (send_cmd(CMD18, sector) == 0) {
        do {
            if (!rcvr_block(buf, 512)) break;
            buf += 512;
        } while (--count);
        send_cmd(CMD12, 0);
    }
    deselect();
    return count == 0;
}

bool sd_write(const uint8_t *buf, uint32_t sector, uint32_t count)
{
    if (!s_type || !count) return false;
    if (!(s_type & CT_BLOCK)) sector *= 512u;

    if (count == 1) {
        if (send_cmd(CMD24, sector) == 0 && xmit_block(buf, 0xFE)) count = 0;
    } else {
        if (s_type & (CT_SD1 | CT_SD2)) send_cmd(ACMD23, count);   /* pre-erase hint */
        if (send_cmd(CMD25, sector) == 0) {
            do {
                if (!xmit_block(buf, 0xFC)) break;
                buf += 512;
            } while (--count);
            if (!xmit_block(0, 0xFD)) count = 1;
        }
    }
    deselect();
    return count == 0;
}

bool sd_sync(void)
{
    if (!s_type) return false;
    bool ok = select();
    deselect();
    return ok;
}
