#include "ad8232.h"
#include "board.h"

void ad8232_init(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOBEN;
    (void)RCC->AHB1ENR;

    /* Set the output latch high before switching to output: no shutdown glitch.
     * The external 10k pull-up holds SDN high while the MCU is in reset. */
    gpio_set(AD_SDN_PORT, AD_SDN_PIN);
    gpio_mode(AD_SDN_PORT, AD_SDN_PIN, GPIO_OUT);

    /* LO+/LO- are push-pull outputs on the AD8232: no pull resistors. */
    gpio_mode(AD_LOP_PORT, AD_LOP_PIN, GPIO_IN);
    gpio_pull(AD_LOP_PORT, AD_LOP_PIN, PULL_NONE);
    gpio_mode(AD_LON_PORT, AD_LON_PIN, GPIO_IN);
    gpio_pull(AD_LON_PORT, AD_LON_PIN, PULL_NONE);
}

void ad8232_enable(bool on)
{
    if (on) gpio_set(AD_SDN_PORT, AD_SDN_PIN);
    else    gpio_clr(AD_SDN_PORT, AD_SDN_PIN);
}

uint8_t ad8232_leadoff(void)
{
    uint8_t f = 0;
    if (gpio_read(AD_LOP_PORT, AD_LOP_PIN)) f |= AD8232_LO_PLUS;
#if !AD8232_TWO_ELECTRODE
    if (gpio_read(AD_LON_PORT, AD_LON_PIN)) f |= AD8232_LO_MINUS;   /* LO- stays low in AC mode */
#endif
    return f;
}
