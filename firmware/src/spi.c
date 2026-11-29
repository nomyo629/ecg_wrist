#include "spi.h"

void spi_init(SPI_TypeDef *s, uint32_t div, uint32_t mode)
{
    s->CR1 = 0;
    s->CR2 = 0;
    s->CR1 = SPI_CR1_MSTR | SPI_CR1_SSM | SPI_CR1_SSI
           | (div << SPI_CR1_BR_Pos)
           | ((mode & 2u) ? SPI_CR1_CPOL : 0)
           | ((mode & 1u) ? SPI_CR1_CPHA : 0);
    s->CR1 |= SPI_CR1_SPE;
}

void spi_set_div(SPI_TypeDef *s, uint32_t div)
{
    spi_wait_idle(s);
    s->CR1 &= ~SPI_CR1_SPE;
    s->CR1 = (s->CR1 & ~SPI_CR1_BR) | (div << SPI_CR1_BR_Pos);
    s->CR1 |= SPI_CR1_SPE;
}

uint8_t spi_xfer(SPI_TypeDef *s, uint8_t b)
{
    while (!(s->SR & SPI_SR_TXE)) { }
    *(volatile uint8_t *)&s->DR = b;
    while (!(s->SR & SPI_SR_RXNE)) { }
    return *(volatile uint8_t *)&s->DR;
}

void spi_wait_idle(SPI_TypeDef *s)
{
    while (s->SR & SPI_SR_BSY) { }
}
