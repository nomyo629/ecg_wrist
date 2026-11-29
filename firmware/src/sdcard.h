/* SD / SDHC card over SPI2 (SPI mode). 512-byte sectors. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

bool sd_init(void);              /* true when a card answered and is ready */
bool sd_is_ready(void);
bool sd_read(uint8_t *buf, uint32_t sector, uint32_t count);
bool sd_write(const uint8_t *buf, uint32_t sector, uint32_t count);
bool sd_sync(void);              /* wait until the card finished internal writes */
