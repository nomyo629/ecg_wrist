/* hsi_trim_dfu — tiny (<512 B) rescue firmware for a Black Pill whose USB DFU
 * download fails.
 *
 * Theory (AN2606 Rev 40, Table 60): the ROM bootloader measures HSE with TIM11
 * clocked from HSI, then builds the USB clock from the measured value. If HSI
 * is off by a few %, 25 MHz is misread and USB packets get lost.
 *
 * This firmware:
 *   1. measures HSI against the 25 MHz crystal (TIM11 input capture of
 *      HSE/25 = 1 MHz, the same path the bootloader uses)
 *   2. reports the HSI error on the LED (PC13)
 *   3. tries every HSITRIM value and keeps the one closest to 16 MHz
 *   4. while KEY (PA0) is held at the end of a report, jumps straight into the
 *      ROM bootloader with the trimmed HSI, so the DFU download can be retried.
 *
 * LED report (repeats until KEY is pressed):
 *   N short blinks (0.2 s)  : HSI FAST by about N x 0.5 %
 *   N long  blinks (0.6 s)  : HSI SLOW by about N x 0.5 %
 *   one 2 s blink           : HSI within +-0.25 % (no error)
 *   continuous fast flicker : HSE (25 MHz crystal) did not start
 */
#include "stm32f4xx.h"

#define NOMINAL   51200u        /* 400 captures x 8 us x 16 MHz */
#define CAPTURES  400u

static void delay(volatile uint32_t n) { while (n--) { } }

static void led(int on) { GPIOC->BSRR = on ? (1u << (13 + 16)) : (1u << 13); }

static void blink(uint32_t on_ticks, uint32_t off_ticks)
{
    led(1); delay(on_ticks);
    led(0); delay(off_ticks);
}

/* HSI ticks during 400 x 8 periods of the 1 MHz HSE_RTC signal (3.2 ms). */
static uint32_t measure(void)
{
    uint16_t first, last = 0;
    TIM11->SR = 0;
    while (!(TIM11->SR & TIM_SR_CC1IF)) { }
    first = (uint16_t)TIM11->CCR1;
    for (uint32_t i = 0; i < CAPTURES; i++) {
        while (!(TIM11->SR & TIM_SR_CC1IF)) { }
        last = (uint16_t)TIM11->CCR1;
    }
    return (uint16_t)(last - first);
}

static void set_trim(uint32_t t)
{
    RCC->CR = (RCC->CR & ~RCC_CR_HSITRIM_Msk) | (t << RCC_CR_HSITRIM_Pos);
    delay(2000);
}

static uint32_t absdiff(uint32_t a, uint32_t b) { return a > b ? a - b : b - a; }

void Reset_Handler(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOCEN;
    RCC->APB2ENR |= RCC_APB2ENR_TIM11EN | RCC_APB2ENR_SYSCFGEN;
    (void)RCC->APB2ENR;

    GPIOC->BSRR = 1u << 13;                                   /* LED off */
    GPIOC->MODER |= 1u << (13 * 2);                           /* PC13 output */
    GPIOA->PUPDR |= 1u << (0 * 2);                            /* PA0 pull-up */

    /* HSE on, HSE/25 = 1 MHz on the RTC prescaler output */
    RCC->CR |= RCC_CR_HSEON;
    for (uint32_t t = 0; !(RCC->CR & RCC_CR_HSERDY); t++) {
        if (t > 400000u) { for (;;) blink(40000, 40000); }    /* no crystal */
    }
    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_RTCPRE_Msk) | (25u << RCC_CFGR_RTCPRE_Pos);

    /* TIM11: counts HSI (APB2 = 16 MHz), IC1 = HSE_RTC, capture every 8 edges */
    TIM11->OR    = TIM_OR_TI1_RMP_1;
    TIM11->CCMR1 = TIM_CCMR1_CC1S_0 | TIM_CCMR1_IC1PSC_0 | TIM_CCMR1_IC1PSC_1;
    TIM11->CCER  = TIM_CCER_CC1E;
    TIM11->CR1   = TIM_CR1_CEN;

    uint32_t m0 = measure();

    /* find the HSITRIM value closest to 16 MHz */
    uint32_t best = 16, best_d = 0xFFFFFFFFu;
    for (uint32_t t = 0; t < 32; t++) {
        set_trim(t);
        uint32_t d = absdiff(measure(), NOMINAL);
        if (d < best_d) { best_d = d; best = t; }
    }
    set_trim(best);

    /* error in 0.5 % steps, rounded: 0.5 % of 51200 = 256 ticks */
    uint32_t steps = (absdiff(m0, NOMINAL) + 128u) / 256u;
    int fast = m0 > NOMINAL;
    uint32_t unit = 300000u;                                  /* ~0.2 s at 16 MHz */

    uint32_t n  = steps ? steps : 1;
    uint32_t on = steps ? (fast ? unit : 3 * unit) : 10 * unit;
    do {                                   /* KEY is checked once per report */
        for (uint32_t i = 0; i < n; i++) blink(on, 2 * unit);
        delay(10 * unit);
    } while (GPIOA->IDR & 1u);
    /* return peripherals to reset-like state, keep HSI on with the new trim */
    TIM11->CR1 = 0;
    RCC->APB2RSTR |= RCC_APB2RSTR_TIM11RST;
    RCC->APB2RSTR &= ~RCC_APB2RSTR_TIM11RST;
    RCC->CFGR = 0;
    RCC->CR &= ~RCC_CR_HSEON;
    SYSCFG->MEMRMP = SYSCFG_MEMRMP_MEM_MODE_0;               /* system flash at 0x0 */

    uint32_t sp = *(volatile uint32_t *)0x1FFF0000u;
    uint32_t pc = *(volatile uint32_t *)0x1FFF0004u;
    __asm volatile ("msr msp, %0\n bx %1" : : "r"(sp), "r"(pc));
    for (;;) { }
}

void Default_Handler(void) { for (;;) { } }

extern uint32_t _estack;
__attribute__((section(".isr_vector"), used))
const void *vectors[4] = { &_estack, Reset_Handler, Default_Handler, Default_Handler };
