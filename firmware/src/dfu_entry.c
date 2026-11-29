#include "dfu_entry.h"
#include "board.h"

#define HSI_NOMINAL  51200u     /* 400 captures x 8 us x 16 MHz */
#define CAPTURES     400u
#define KEY_HOLD     100000u    /* ~50 ms of busy-wait polls at 16 MHz */

static void spin(volatile uint32_t n) { while (n--) { } }

/* HSI ticks during 400 x 8 periods of the 1 MHz HSE_RTC signal (3.2 ms).
 * Returns 0 if the capture never comes (no crystal). */
static uint32_t measure(void)
{
    uint16_t first = 0, last = 0;
    TIM11->SR = 0;
    for (uint32_t i = 0; i <= CAPTURES; i++) {
        uint32_t t = 0;
        while (!(TIM11->SR & TIM_SR_CC1IF)) {
            if (++t > 1000000u) return 0;
        }
        last = (uint16_t)TIM11->CCR1;
        if (i == 0) first = last;
    }
    return (uint16_t)(last - first);
}

static void set_trim(uint32_t t)
{
    RCC->CR = (RCC->CR & ~RCC_CR_HSITRIM_Msk) | (t << RCC_CR_HSITRIM_Pos);
    spin(2000);
}

static void trim_hsi(void)
{
    RCC->CR |= RCC_CR_HSEON;
    for (uint32_t t = 0; !(RCC->CR & RCC_CR_HSERDY); t++) {
        if (t > 400000u) return;                 /* no crystal: jump untrimmed */
    }
    RCC->APB2ENR |= RCC_APB2ENR_TIM11EN;
    (void)RCC->APB2ENR;
    RCC->CFGR = (RCC->CFGR & ~RCC_CFGR_RTCPRE_Msk) | (25u << RCC_CFGR_RTCPRE_Pos);

    TIM11->OR    = TIM_OR_TI1_RMP_1;                                  /* IC1 = HSE_RTC */
    TIM11->CCMR1 = TIM_CCMR1_CC1S_0 | TIM_CCMR1_IC1PSC_0 | TIM_CCMR1_IC1PSC_1;
    TIM11->CCER  = TIM_CCER_CC1E;
    TIM11->CR1   = TIM_CR1_CEN;

    uint32_t best = (RCC->CR & RCC_CR_HSITRIM_Msk) >> RCC_CR_HSITRIM_Pos;
    uint32_t best_d = 0xFFFFFFFFu;
    for (uint32_t t = 0; t < 32; t++) {
        set_trim(t);
        uint32_t m = measure();
        if (!m) break;
        uint32_t d = m > HSI_NOMINAL ? m - HSI_NOMINAL : HSI_NOMINAL - m;
        if (d < best_d) { best_d = d; best = t; }
    }
    set_trim(best);

    /* back to reset-like state for the bootloader; HSI stays on, trimmed */
    TIM11->CR1 = 0;
    RCC->APB2RSTR |= RCC_APB2RSTR_TIM11RST;
    RCC->APB2RSTR &= ~RCC_APB2RSTR_TIM11RST;
    RCC->APB2ENR &= ~RCC_APB2ENR_TIM11EN;
    RCC->CFGR = 0;
    RCC->CR &= ~RCC_CR_HSEON;
}

void dfu_entry_check(void)
{
    RCC->AHB1ENR |= RCC_AHB1ENR_GPIOAEN | RCC_AHB1ENR_GPIOCEN;
    (void)RCC->AHB1ENR;
    gpio_mode(KEY_PORT, KEY_PIN, GPIO_IN);
    gpio_pull(KEY_PORT, KEY_PIN, PULL_UP);
    spin(1000);                                   /* let the pull-up settle */

    for (uint32_t i = 0; i < KEY_HOLD; i++) {
        if (!key_pressed()) return;               /* normal start */
    }

    led_off();
    gpio_mode(LED_PORT, LED_PIN, GPIO_OUT);
    led_on();                                     /* LED on while trimming */
    trim_hsi();
    led_off();

    RCC->APB2ENR |= RCC_APB2ENR_SYSCFGEN;
    (void)RCC->APB2ENR;
    SYSCFG->MEMRMP = SYSCFG_MEMRMP_MEM_MODE_0;    /* system flash at 0x0 */
    __disable_irq();
    SysTick->CTRL = 0;
    SCB->VTOR = 0x1FFF0000u;                      /* SystemInit() pointed it at our flash */
    __DSB();
    __ISB();
    __enable_irq();                               /* bootloader expects PRIMASK clear */

    uint32_t sp = *(volatile uint32_t *)0x1FFF0000u;
    uint32_t pc = *(volatile uint32_t *)0x1FFF0004u;
    __asm volatile ("msr msp, %0\n bx %1" : : "r"(sp), "r"(pc));
    for (;;) { }
}
