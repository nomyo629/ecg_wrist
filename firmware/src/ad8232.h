/* ADI AD8232 control: SDN (shutdown) output, LO+/LO- lead-off inputs. */
#pragma once
#include <stdbool.h>
#include <stdint.h>

/* Electrode configuration (AD8232 datasheet p.18-19)
 *   1 = two electrodes (wrist + finger): AC lead-off mode. Requires the module's
 *       AC/DC pin tied to +3.3 V and the 10 MOhm input bias moved from +3.3 V to
 *       RLD (Fig. 51/62; module mod: docs/AD8232_2ELECTRODE_MOD.md). Only LO+ is
 *       valid (high = either electrode off).
 *   0 = three electrodes (RA/LA/RL): DC lead-off mode (module default).
 *       LO+ / LO- report each input separately. */
#define AD8232_TWO_ELECTRODE  1   /* 2-electrode: module modified (R19->R20, R17->RL jumper, LED off) */

#define AD8232_LO_PLUS   0x01u   /* +IN off (DC) / any electrode off (AC) */
#define AD8232_LO_MINUS  0x02u   /* -IN off (DC only) */

void    ad8232_init(void);           /* SDN driven high (running) */
void    ad8232_enable(bool on);      /* false = shutdown (< 200 nA), lead-off detection off too */
uint8_t ad8232_leadoff(void);        /* AD8232_LO_* bits valid for the configured mode */
