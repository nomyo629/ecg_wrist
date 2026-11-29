/* Enter the ROM USB DFU bootloader when KEY (PA0) is held at power-up/reset.
 *
 * This board's HSI is ~4.5 % fast (measured 2026-11-23), so the ROM
 * bootloader misreads the 25 MHz crystal and USB DFU downloads fail.
 * Before jumping, the HSI is trimmed against the crystal (same TIM11 +
 * HSE/25 path the bootloader uses); the bootloader keeps HSITRIM, so the
 * download then works. See firmware/tools/hsi_trim_dfu/README.md.
 *
 * Must be called first in main(), while the core still runs from HSI.
 * Returns only if KEY is not held.
 */
#pragma once

void dfu_entry_check(void);
