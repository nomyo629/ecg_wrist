/* Pin map for WeAct Black Pill V3.1 (STM32F411CEU6) — matches docs/WIRING.md */
#pragma once
#include "stm32f4xx.h"
#include <stdbool.h>
#include <stdint.h>

/* ---- ADS1220 on SPI1 (AF5) ---------------------------------------------- */
#define ADS_SPI          SPI1
#define ADS_SCK_PORT     GPIOA
#define ADS_SCK_PIN      5
#define ADS_MISO_PORT    GPIOA
#define ADS_MISO_PIN     6
#define ADS_MOSI_PORT    GPIOA
#define ADS_MOSI_PIN     7
#define ADS_CS_PORT      GPIOA
#define ADS_CS_PIN       4
#define ADS_DRDY_PORT    GPIOB      /* EXTI0, falling edge */
#define ADS_DRDY_PIN     0

/* ---- AD8232 -------------------------------------------------------------- */
#define AD_LOP_PORT      GPIOB      /* LO+  : high = +IN electrode off */
#define AD_LOP_PIN       1
#define AD_LON_PORT      GPIOB      /* LO-  : high = -IN electrode off */
#define AD_LON_PIN       10
#define AD_SDN_PORT      GPIOA      /* SDN  : high = run, low = shutdown (10k pull-up) */
#define AD_SDN_PIN       8

/* ---- microSD on SPI2 (AF5) ----------------------------------------------- */
#define SD_SPI           SPI2
#define SD_SCK_PORT      GPIOB
#define SD_SCK_PIN       13
#define SD_MISO_PORT     GPIOB
#define SD_MISO_PIN      14
#define SD_MOSI_PORT     GPIOB
#define SD_MOSI_PIN      15
#define SD_CS_PORT       GPIOB
#define SD_CS_PIN        12

/* ---- On-board ------------------------------------------------------------ */
#define LED_PORT         GPIOC      /* blue LED, active low */
#define LED_PIN          13
#define KEY_PORT         GPIOA      /* user key, active low (internal pull-up) */
#define KEY_PIN          0

/* ---- GPIO helpers -------------------------------------------------------- */
enum { GPIO_IN = 0, GPIO_OUT = 1, GPIO_AF = 2, GPIO_AN = 3 };
enum { PULL_NONE = 0, PULL_UP = 1, PULL_DOWN = 2 };
enum { SPEED_LOW = 0, SPEED_MED = 1, SPEED_FAST = 2, SPEED_HIGH = 3 };

static inline void gpio_mode(GPIO_TypeDef *p, uint32_t pin, uint32_t mode)
{
    p->MODER = (p->MODER & ~(3u << (pin * 2))) | (mode << (pin * 2));
}
static inline void gpio_pull(GPIO_TypeDef *p, uint32_t pin, uint32_t pull)
{
    p->PUPDR = (p->PUPDR & ~(3u << (pin * 2))) | (pull << (pin * 2));
}
static inline void gpio_speed(GPIO_TypeDef *p, uint32_t pin, uint32_t spd)
{
    p->OSPEEDR = (p->OSPEEDR & ~(3u << (pin * 2))) | (spd << (pin * 2));
}
static inline void gpio_af(GPIO_TypeDef *p, uint32_t pin, uint32_t af)
{
    volatile uint32_t *r = &p->AFR[pin >> 3];
    uint32_t s = (pin & 7u) * 4u;
    *r = (*r & ~(0xFu << s)) | (af << s);
    gpio_mode(p, pin, GPIO_AF);
}
static inline void gpio_set(GPIO_TypeDef *p, uint32_t pin) { p->BSRR = 1u << pin; }
static inline void gpio_clr(GPIO_TypeDef *p, uint32_t pin) { p->BSRR = 1u << (pin + 16); }
static inline bool gpio_read(GPIO_TypeDef *p, uint32_t pin) { return (p->IDR >> pin) & 1u; }

static inline void led_on(void)  { gpio_clr(LED_PORT, LED_PIN); }
static inline void led_off(void) { gpio_set(LED_PORT, LED_PIN); }
static inline bool key_pressed(void) { return !gpio_read(KEY_PORT, KEY_PIN); }
