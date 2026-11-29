# Rescuing an STM32F411 "Black Pill" whose USB DFU kept failing — by trimming the HSI with a 504-byte firmware

*A debugging story from a wrist ECG project (AD8232 → ADS1220 → STM32F411 → microSD)*

## TL;DR

- **Symptom:** USB DFU on a WeAct-style STM32F411 Black Pill could connect, read, and erase, but **writes always failed** (`Write failed at address 0x8000800`). Two boards, two laptops, different ports and cables, both STM32CubeProgrammer and dfu-util — same result.
- **Root cause:** the chip's internal **HSI oscillator was about +4.5 % fast**. The ROM bootloader measures the 25 MHz crystal *using* the HSI, so it misread the crystal (≈24 MHz) and generated a USB clock that was ~4 % off. Short commands survived; long data transfers lost packets.
- **Fix:** a **504-byte** firmware (small enough to survive the broken DFU link) measures the HSI against the crystal, **trims it**, and **jumps into the ROM bootloader**. The bootloader keeps the trim, and the full firmware then flashed and verified over USB DFU.
- The same logic now lives in the main firmware: **hold KEY + press NRST** → trimmed HSI → DFU. One-button updates, no debugger.

---

## 1. The symptom

The board enumerated as `STM32 BOOTLOADER`, and these all worked:

| Operation | Result |
|---|---|
| Connect, read option bytes | OK |
| Read flash (16 KB) | OK |
| Sector / mass erase | OK |
| **Write firmware (10.9 KB)** | **Fails** |

Reading back the flash after a failed write showed the real story:

| Attempt | First 2 KB block after the "successful" first write |
|---|---|
| dfu-util, 2048-byte transfers | first 0x240 bytes correct, **rest zeros** |
| CubeProgrammer | first 0x500 bytes correct, **rest zeros** |
| dfu-util, 64-byte transfers | first 0x440 bytes correct |
| 512-byte pieces, one per DFU entry | piece 3: **last 64 bytes (one USB packet) zero** |

So it wasn't "block 1 works, block 2 fails". USB packets were being **lost at random** during long host-to-device transfers, and the bootloader programmed the missing parts as zeros. DFU has no data CRC, so the error only surfaced at the next block.

The important clue: **everything with little data worked** (erase = one short command; read = device-to-host, which the host retries). Only long OUT transfers failed.

## 2. What we ruled out

- Laptops (2), USB ports, cables, docking station, running on battery
- Tools: STM32CubeProgrammer (GUI + CLI) and dfu-util 0.11, transfer sizes from 2048 down to 64 bytes
- Warming the chip
- **PA10 floating:** the ROM bootloader also listens on USART1 RX (PA10). Tying **PA10 to GND** made DFU *entry* reliable — but writes still failed. Two different problems.

## 3. The root cause, from the spec

ST's application note **AN2606** (Rev 40, STM32F411 section, Table 60) explains how the DFU bootloader gets its USB clock:

1. It starts on the **HSI** (internal 16 MHz RC oscillator).
2. It uses **TIM11, clocked from HSI, to measure the HSE** (external crystal). The HSE must be a multiple of 1 MHz between 4 and 26 MHz.
3. From that measurement it configures the PLL for the 48 MHz USB clock.

If the HSI is off, step 2 measures the wrong crystal frequency. The STM32F411 datasheet allows HSI error of **±1 % at 25 °C** (factory-calibrated, before soldering) and **±4 % over −10…85 °C**. With a few percent of error, a 25 MHz crystal can be read as 24 or 26 MHz, and the USB clock (which needs ±0.25 %) is wrong by ~4 %.

The same note also contains the escape hatch: the **USART, I2C and SPI bootloaders run only on HSI** — they never measure the crystal.

## 4. Measuring it: a firmware small enough to get through

We had learned that ~512 bytes could be written over the flaky DFU link (in a separate DFU session after erasing sector 0). So the idea was: **write a tiny firmware that measures and fixes the problem itself.**

It uses exactly the bootloader's measurement path, but in reverse — the **crystal is the reference**:

- `RCC_CFGR.RTCPRE = 25` → HSE/25 = **exactly 1 MHz** (`HSE_RTC`)
- `TIM11_OR.TI1_RMP = 0b10` → `HSE_RTC` is routed to **TIM11 channel 1**
- TIM11 counts **HSI** (APB2 = 16 MHz at reset), input capture every 8 edges
- 400 captures × 8 µs = 3.2 ms → nominal **51 200** HSI ticks

```c
/* HSI ticks during 400 x 8 periods of the 1 MHz HSE_RTC signal (3.2 ms). */
static uint32_t measure(void)
{
    uint16_t first, last = 0;
    TIM11->SR = 0;
    while (!(TIM11->SR & TIM_SR_CC1IF)) { }
    first = (uint16_t)TIM11->CCR1;
    for (uint32_t i = 0; i < 400; i++) {
        while (!(TIM11->SR & TIM_SR_CC1IF)) { }
        last = (uint16_t)TIM11->CCR1;
    }
    return (uint16_t)(last - first);   /* nominal 51200 */
}
```

The firmware then:

1. reports the error on the LED — N short blinks = HSI fast by N × 0.5 %, N long blinks = slow;
2. tries all 32 `HSITRIM` values and keeps the one closest to 51 200 ticks;
3. when KEY is held, resets the peripherals it used, remaps system memory to 0x0, and jumps to the ROM bootloader at `0x1FFF0000` — **without a reset**, so the trim survives.

```c
SYSCFG->MEMRMP = SYSCFG_MEMRMP_MEM_MODE_0;          /* system flash at 0x0 */
uint32_t sp = *(volatile uint32_t *)0x1FFF0000u;
uint32_t pc = *(volatile uint32_t *)0x1FFF0004u;
__asm volatile ("msr msp, %0\n bx %1" : : "r"(sp), "r"(pc));
```

No startup code, no libc, a 4-entry vector table and a 512-byte linker region: **504 bytes** total.

## 5. Result

- LED: **9 short blinks** → the HSI was **about +4.5 % fast**, outside the datasheet range.
  The bootloader was reading the 25 MHz crystal as ≈23.9 MHz → 24 MHz.
- After trimming and jumping with KEY, the bootloader **kept the HSITRIM value** (this is not documented — we only knew by trying).
- The full 10.9 KB application then flashed over USB DFU and **verified successfully**.

## 6. Making it permanent

The same code (`dfu_entry.c`) now runs at the very start of the application, **before** the clock setup, while the core still runs from HSI:

- **KEY held + NRST** → trim HSI → jump to the ROM DFU bootloader
- otherwise → normal start

One detail that the tiny firmware didn't need: the CMSIS `SystemInit()` sets `SCB->VTOR` to the application's flash. Before jumping, VTOR must point back to `0x1FFF0000`, or the bootloader's USB interrupts would land in the application's vector table.

The update path was then verified end-to-end on the board: KEY + NRST → DFU → write → verify OK.

## 7. Lessons

- **Measure before you replace hardware.** We spent a long time swapping laptops, cables and tools. A 504-byte measurement turned "random USB failures" into one number: +4.5 %.
- **Read the bootloader's own description** (AN2606). It told us both the failure mechanism and which interfaces don't depend on the crystal.
- **Look at what works, not only what fails.** Erase and read worked; only long writes failed. That pointed at the USB data path, not the flash.
- **Readback beats error messages.** The tool said "failed at 0x0800"; the flash said the damage started inside the first block.

## 8. Notes and caveats

- This was measured on **one specific board**. Your HSI error may differ; measure yours.
- Keep **PA10 tied to GND** (or a ~10 kΩ pull-down) for reliable bootloader entry.
- Use **KEY + NRST**, not BOOT0, for updates — entering through BOOT0 skips the trim.
- If the application is ever broken, the recovery is: BOOT0 → erase sector 0 → BOOT0 → write the 504-byte trimmer → KEY → flash.

## References

- ST AN2606 Rev 40, *STM32 microcontroller system memory boot mode* — STM32F411 section, Table 60
- ST RM0383, *STM32F411xC/E reference manual* — RCC_CR.HSITRIM, RCC_CFGR.RTCPRE, TIM11_OR.TI1_RMP, SYSCFG_MEMRMP
- ST DS10314, *STM32F411xC/E datasheet* — HSI oscillator accuracy table
