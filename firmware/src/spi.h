#pragma once
#include "stm32f4xx.h"
#include <stdbool.h>
#include <stdint.h>

/* Baud-rate divider codes for SPI_CR1.BR: f_SCK = f_PCLK / 2^(code+1) */
enum { SPI_DIV2 = 0, SPI_DIV4, SPI_DIV8, SPI_DIV16, SPI_DIV32, SPI_DIV64, SPI_DIV128, SPI_DIV256 };

/* Master, 8-bit, MSB first, software NSS. mode = SPI mode 0..3 */
void    spi_init(SPI_TypeDef *s, uint32_t div, uint32_t mode);
void    spi_set_div(SPI_TypeDef *s, uint32_t div);
uint8_t spi_xfer(SPI_TypeDef *s, uint8_t b);
void    spi_wait_idle(SPI_TypeDef *s);
