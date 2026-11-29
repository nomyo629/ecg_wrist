#include "ads1220.h"
#include "board.h"
#include "clock.h"
#include "spi.h"

#define CMD_RESET     0x06
#define CMD_START     0x08
#define CMD_POWERDOWN 0x02
#define CMD_RREG      0x20
#define CMD_WREG      0x40

/* REG0: MUX=1000b (AIN0-AVSS), GAIN=000b (1), PGA_BYPASS=1 */
#define REG0_VAL      0x81
/* REG1: DR[7:5], MODE[4:3]=00 normal, CM[2]=1 continuous */
#define REG1_VAL(dr)  ((uint8_t)(((dr) << 5) | (1u << 2)))
/* REG2: VREF=11b (AVDD-AVSS), 50/60 filter off, PSW off, IDAC off */
#define REG2_VAL      0xC0
/* REG3: IDACs off, DRDYM=0 (dedicated DRDY pin only) */
#define REG3_VAL      0x00

static const uint16_t k_rates[] = { 20, 45, 90, 175, 330, 600, 1000 };

uint16_t ads1220_rate_sps(ads_dr_t dr) { return k_rates[dr]; }

static inline void cs_low(void)  { gpio_clr(ADS_CS_PORT, ADS_CS_PIN); }
static inline void cs_high(void) { spi_wait_idle(ADS_SPI); gpio_set(ADS_CS_PORT, ADS_CS_PIN); }

static void send_cmd(uint8_t cmd)
{
    cs_low();
    spi_xfer(ADS_SPI, cmd);
    cs_high();
}

static void write_regs(const uint8_t r[4])
{
    cs_low();
    spi_xfer(ADS_SPI, CMD_WREG | 0x03);          /* start at reg 0, 4 registers */
    for (int i = 0; i < 4; i++) spi_xfer(ADS_SPI, r[i]);
    cs_high();
}

static void read_regs(uint8_t r[4])
{
    cs_low();
    spi_xfer(ADS_SPI, CMD_RREG | 0x03);
    for (int i = 0; i < 4; i++) r[i] = spi_xfer(ADS_SPI, 0x00);
    cs_high();
}

bool ads1220_init(ads_dr_t dr)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOBEN;
    RCC->APB2ENR |= RCC_APB2ENR_SPI1EN | RCC_APB2ENR_SYSCFGEN;
    (void)RCC->APB2ENR;

    gpio_set(ADS_CS_PORT, ADS_CS_PIN);
    gpio_mode(ADS_CS_PORT, ADS_CS_PIN, GPIO_OUT);
    gpio_speed(ADS_CS_PORT, ADS_CS_PIN, SPEED_FAST);

    gpio_af(ADS_SCK_PORT, ADS_SCK_PIN, 5);
    gpio_af(ADS_MISO_PORT, ADS_MISO_PIN, 5);
    gpio_af(ADS_MOSI_PORT, ADS_MOSI_PIN, 5);
    gpio_speed(ADS_SCK_PORT, ADS_SCK_PIN, SPEED_FAST);
    gpio_speed(ADS_MOSI_PORT, ADS_MOSI_PIN, SPEED_FAST);

    gpio_mode(ADS_DRDY_PORT, ADS_DRDY_PIN, GPIO_IN);
    gpio_pull(ADS_DRDY_PORT, ADS_DRDY_PIN, PULL_UP);

    /* SPI mode 1, 96 MHz / 16 = 6 MHz (ADS1220 tSCLK min 150 ns -> 6.67 MHz) */
    spi_init(ADS_SPI, SPI_DIV16, 1);

    /* DRDY on PB0 -> EXTI0, falling edge; enabled in ads1220_start() */
    SYSCFG->EXTICR[0] = (SYSCFG->EXTICR[0] & ~SYSCFG_EXTICR1_EXTI0) | SYSCFG_EXTICR1_EXTI0_PB;
    EXTI->FTSR |= EXTI_FTSR_TR0;
    EXTI->RTSR &= ~EXTI_RTSR_TR0;
    EXTI->IMR  &= ~EXTI_IMR_MR0;
    NVIC_SetPriority(EXTI0_IRQn, 1);

    delay_ms(1);                          /* power-up reset takes ~50 us */
    send_cmd(CMD_RESET);
    delay_ms(1);

    const uint8_t want[4] = { REG0_VAL, REG1_VAL(dr), REG2_VAL, REG3_VAL };
    uint8_t got[4];
    write_regs(want);
    read_regs(got);
    send_cmd(CMD_POWERDOWN);

    for (int i = 0; i < 4; i++) {
        if (got[i] != want[i]) return false;
    }
    return true;
}

void ads1220_start(void)
{
    /* An unread result (e.g. the power-up conversion) keeps DRDY low and there
     * would be no falling edge to trigger on. Reading it returns DRDY high. */
    if (!gpio_read(ADS_DRDY_PORT, ADS_DRDY_PIN)) (void)ads1220_read_data();

    EXTI->PR = EXTI_PR_PR0;
    NVIC_ClearPendingIRQ(EXTI0_IRQn);
    EXTI->IMR |= EXTI_IMR_MR0;
    NVIC_EnableIRQ(EXTI0_IRQn);
    send_cmd(CMD_START);
}

void ads1220_pause(void)
{
    send_cmd(CMD_POWERDOWN);       /* finishes the running conversion first */
}

void ads1220_resume(void)
{
    if (!gpio_read(ADS_DRDY_PORT, ADS_DRDY_PIN)) (void)ads1220_read_data();
    EXTI->PR = EXTI_PR_PR0;
    send_cmd(CMD_START);
}

void ads1220_stop(void)
{
    NVIC_DisableIRQ(EXTI0_IRQn);
    EXTI->IMR &= ~EXTI_IMR_MR0;
    send_cmd(CMD_POWERDOWN);
}

static bool wait_drdy(uint32_t ms)
{
    uint32_t t0 = millis();
    while (gpio_read(ADS_DRDY_PORT, ADS_DRDY_PIN)) {
        if ((uint32_t)(millis() - t0) >= ms) return false;
    }
    return true;
}

int32_t ads1220_measure_mux(uint8_t mux, uint32_t n, bool *ok)
{
    cs_low();
    spi_xfer(ADS_SPI, CMD_WREG | 0x00);                 /* REG0 only */
    spi_xfer(ADS_SPI, (uint8_t)((mux << 4) | 0x01));    /* gain 1, PGA bypassed */
    cs_high();
    send_cmd(CMD_START);

    int64_t sum = 0;
    *ok = true;
    for (uint32_t i = 0; i <= n; i++) {                 /* first result discarded */
        if (!wait_drdy(20)) { *ok = false; break; }
        int32_t v = ads1220_read_data();
        if (i) sum += v;
    }
    send_cmd(CMD_POWERDOWN);
    cs_low();
    spi_xfer(ADS_SPI, CMD_WREG | 0x00);
    spi_xfer(ADS_SPI, REG0_VAL);
    cs_high();
    return *ok ? (int32_t)(sum / (int64_t)n) : 0;
}

int32_t ads1220_read_data(void)
{
    uint32_t v;
    cs_low();
    v  = (uint32_t)spi_xfer(ADS_SPI, 0x00) << 16;   /* DIN held low while reading */
    v |= (uint32_t)spi_xfer(ADS_SPI, 0x00) << 8;
    v |= (uint32_t)spi_xfer(ADS_SPI, 0x00);
    cs_high();
    return (int32_t)(v << 8) >> 8;                  /* sign-extend 24 -> 32 bit */
}

void EXTI0_IRQHandler(void)
{
    EXTI->PR = EXTI_PR_PR0;
    ads1220_on_drdy();
}
