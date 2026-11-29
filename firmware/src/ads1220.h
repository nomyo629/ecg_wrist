/* TI ADS1220 24-bit ADC driver (SPI mode 1, dedicated DRDY pin).
 * Configuration for this project (docs/WIRING.md):
 *   AIN0 vs AVSS single-ended, PGA bypassed, gain 1, VREF = AVDD (3.3 V),
 *   continuous conversion, DRDYM = 0. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Normal-mode data-rate codes (DR[2:0]) */
typedef enum {
    ADS_DR_20 = 0, ADS_DR_45, ADS_DR_90, ADS_DR_175,
    ADS_DR_330, ADS_DR_600, ADS_DR_1000
} ads_dr_t;

uint16_t ads1220_rate_sps(ads_dr_t dr);

/* Configures pins, SPI1 and the EXTI line, resets the chip, writes and
 * verifies the registers. Leaves the device powered down. */
bool ads1220_init(ads_dr_t dr);

/* START/SYNC + enable DRDY interrupt. */
void ads1220_start(void);

/* Disable DRDY interrupt + POWERDOWN command. */
void ads1220_stop(void);

/* POWERDOWN / START without touching the DRDY interrupt (lead-off pause).
 * Callers must not race with the DRDY ISR on SPI1. */
void ads1220_pause(void);
void ads1220_resume(void);

/* Diagnostic: average of n conversions with REG0.MUX = mux (PGA bypassed),
 * polling DRDY. Use only while the DRDY interrupt is off (before
 * ads1220_start). Restores the normal REG0 and powers down. Returns the
 * 24-bit code; *ok = false on DRDY timeout.
 * mux: 8..11 = AIN0..AIN3 vs AVSS, 13 = (AVDD-AVSS)/4 monitor,
 *      14 = inputs shorted to mid-supply. */
int32_t ads1220_measure_mux(uint8_t mux, uint32_t n, bool *ok);

/* Read one 24-bit result (sign-extended). Call after DRDY falls. */
int32_t ads1220_read_data(void);

/* Implemented by the acquisition layer, called from EXTI0 on each DRDY. */
void ads1220_on_drdy(void);
