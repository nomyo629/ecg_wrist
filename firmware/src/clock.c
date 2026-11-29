#include "clock.h"
#include "stm32f4xx.h"

static volatile uint32_t s_ms;

void SysTick_Handler(void) { s_ms++; }

uint32_t millis(void) { return s_ms; }

void delay_ms(uint32_t ms)
{
    uint32_t t0 = s_ms;
    while ((uint32_t)(s_ms - t0) < ms) { }
}

void delay_us(uint32_t us)
{
    uint32_t t0 = DWT->CYCCNT;
    uint32_t n = us * (SystemCoreClock / 1000000u);
    while ((uint32_t)(DWT->CYCCNT - t0) < n) { }
}

static bool wait_flag(volatile uint32_t *reg, uint32_t mask, uint32_t want)
{
    for (uint32_t i = 0; i < 2000000u; i++) {
        if ((*reg & mask) == want) return true;
    }
    return false;
}

bool clock_init(void)
{
    bool ok = true;

    RCC->CR |= RCC_CR_HSEON;
    if (!wait_flag(&RCC->CR, RCC_CR_HSERDY, RCC_CR_HSERDY)) {
        ok = false;                         /* stay on HSI 16 MHz */
    } else {
        RCC->APB1ENR |= RCC_APB1ENR_PWREN;
        (void)RCC->APB1ENR;
        PWR->CR |= PWR_CR_VOS;              /* voltage scale 1 (needed above 84 MHz) */

        FLASH->ACR = FLASH_ACR_ICEN | FLASH_ACR_DCEN | FLASH_ACR_PRFTEN | FLASH_ACR_LATENCY_3WS;

        RCC->PLLCFGR = (25u  << RCC_PLLCFGR_PLLM_Pos)
                     | (192u << RCC_PLLCFGR_PLLN_Pos)
                     | (0u   << RCC_PLLCFGR_PLLP_Pos)   /* P = 2 */
                     | (4u   << RCC_PLLCFGR_PLLQ_Pos)
                     | RCC_PLLCFGR_PLLSRC_HSE;
        RCC->CFGR = RCC_CFGR_HPRE_DIV1 | RCC_CFGR_PPRE1_DIV2 | RCC_CFGR_PPRE2_DIV1;

        RCC->CR |= RCC_CR_PLLON;
        if (!wait_flag(&RCC->CR, RCC_CR_PLLRDY, RCC_CR_PLLRDY) ||
            !wait_flag(&PWR->CSR, PWR_CSR_VOSRDY, PWR_CSR_VOSRDY)) {
            ok = false;
        } else {
            RCC->CFGR |= RCC_CFGR_SW_PLL;
            if (!wait_flag(&RCC->CFGR, RCC_CFGR_SWS, RCC_CFGR_SWS_PLL)) ok = false;
        }
    }
    SystemCoreClockUpdate();

    /* Cycle counter for delay_us */
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;

    SysTick_Config(SystemCoreClock / 1000u);
    NVIC_SetPriority(SysTick_IRQn, 3);
    return ok;
}
