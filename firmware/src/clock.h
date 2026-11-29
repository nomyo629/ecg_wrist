#pragma once
#include <stdbool.h>
#include <stdint.h>

/* SYSCLK 96 MHz from 25 MHz HSE (PLL: M=25, N=192, P=2, Q=4 -> USB 48 MHz).
 * AHB 96 MHz, APB2 96 MHz (SPI1), APB1 48 MHz (SPI2). */
#define SYSCLK_HZ  96000000u
#define APB1_HZ    48000000u
#define APB2_HZ    96000000u

bool     clock_init(void);           /* false if HSE or PLL failed to start */
uint32_t millis(void);
void     delay_ms(uint32_t ms);
void     delay_us(uint32_t us);
