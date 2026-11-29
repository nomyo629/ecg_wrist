# STM32F411 Black Pill (WeAct MiniF4x1 V3.1)

**English** | [한국어](README.ko.md)

Sources: `datasheet/STM32F411xC_xE_datasheet_DS10314.pdf` (Rev 7), `board/BlackPill_V3.1_schematic.pdf` (not in the GitHub repo; links in [`../README.md`](../README.md))

## MCU: STM32F411CEU6 (UFQFPN48)

| Item | Specification |
|---|---|
| Core | Arm Cortex-M4 with FPU (single precision), DSP instructions, MPU, ART accelerator |
| Clock | Up to 100 MHz, 125 DMIPS |
| Memory | 512 KB flash / 128 KB SRAM |
| Supply | 1.7 – 3.6 V (3.3 V on the board) |
| ADC | One 12-bit ADC, up to 2.4 MSPS, up to 16 channels (**no DAC**) |
| DMA | 16 streams (FIFO, burst) |
| Timers | Up to 11 (6× 16-bit, 2× 32-bit, 2 watchdogs, SysTick) |
| Interfaces | 3× I2C, 3× USART, 5× SPI/I2S (up to 50 Mbit/s), SDIO, USB 2.0 FS OTG (PHY on chip) |
| Other | CRC, 96-bit unique ID, RTC (VBAT 1 µA) |

### Current consumption (datasheet page 1, 25 °C)

| Mode | Current |
|---|---|
| Run | 100 µA/MHz (peripherals off), so about 10 mA at 100 MHz |
| Stop (flash in Stop mode, fast wake-up) | 42 µA typ |
| Stop (flash in deep power-down) | 9 µA typ |
| Standby (no RTC, 1.7 V) | 1.8 µA |

> For wearable battery-life estimates, include the board's LDO quiescent current and the power LED (see below).

## Board (per the V3.1 schematic)

| Function | Pin / part |
|---|---|
| HSE crystal | 25 MHz (PH0/PH1) |
| LSE crystal | 32.768 kHz (PC14/PC15), for the RTC |
| User LED | PC13 (blue) |
| Power LED | Red (always on from 3.3 V) |
| User button | PA0 (KEY) |
| BOOT0 / NRST | One button each |
| USB Type-C | PA11 (D−), PA12 (D+), 5.1 kΩ CC pull-downs |
| SWD header | 3.3V, SWDIO (PA13), SWCLK (PA14), GND |
| Supply | USB 5 V → SOT23 LDO → 3.3 V (ME6231 or AP7343D depending on board version) |
| Optional SPI flash (not fitted) | W25Qxx: CS = PA4, SCK = PA5, MISO = PA6, MOSI = PA7 |

- Pins on the headers: PA0–PA15, PB0–PB10, PB12–PB15, PC13–PC15, 5V, 3.3V, GND, VBAT, NRST.
- The optional flash pads share **PA4–PA7 (SPI1)**. This project connects the ADS1220 to SPI1, so **do not fit the flash** (see `../WIRING.md`).

## V3.0 board (the version printed on the board in use, checked 2026-11-23)

Comparing `board/BlackPill_V3.0_schematic.pdf` with V3.1, everything relevant to this project is **the same**:
- HSE 25 MHz with 2 × 8 pF load capacitors;
- LED on PC13 (low = on);
- button on PA0 (330 Ω series, low = pressed);
- USB on PA11/PA12;
- SWD header (3.3V · SWDIO · SWCLK · GND).

The firmware therefore **runs on V3.0 unchanged**. The USB DFU write failures were not a design difference. They point to component quality (possibly a cloned board). Community reports on the same V3.0 board show SWD writing normally.

### Known DFU problems on WeAct F4x1 boards (community reports, researched 2026-11-23)

- **Reports:** there is no official erratum, but **unstable DFU (entry failures, write failures)** is reported repeatedly on V2.0/V3.0. One V3.0 case matches ours: erase works, write fails, SWD is fine.
- **Likely mechanism:**
  - The ST bootloader **measures the external crystal with the HSI** to set the USB clock. Telling 25 MHz from 26 MHz needs the HSI within about ±2 %.
  - Measurements on V3.0 boards found some at ±1.2 % and some **more than 3 % off**.
  - With a wrong clock, short commands work but long transfers lose packets.
  - The HSI drifts with temperature, which is why WeAct suggests warming the chip.
- **PA10:** if PA10 (USART1 RX) floats, bootloader entry is unstable. Tie it to GND or similar.
- **V3.1:** its changes concern USB host power and do not affect DFU.
- **Workaround:** SWD (ST-Link). This project solved it differently, with an HSI trim (see below).

### Required changes on this project's board (2026-11-23)

- **Keep A10 (PA10) tied to GND.** This stabilises ROM bootloader entry. PA10 is USART1 RX, and if it floats, noise makes the bootloader pick USART. The ECG firmware does not use PA10. If UART is needed later, replace the wire with a 10 kΩ pull-down.
- Update the firmware with **KEY + NRST** (HSI trim, then DFU). Do not use BOOT0. See `../../firmware/FLASHING.md`.

## Development notes

- **Firmware upload:** KEY + NRST → USB DFU (see above). The usual methods, SWD or BOOT0 DFU, are not used on this board.
- **100 MHz example:** HSE 25 MHz → PLLM = 25, PLLN = 200, PLLP = 2. If USB needs 48 MHz, use PLLN = 192 and PLLQ = 4 for 96 MHz.
- **Register-level details** (ADC, SPI, DMA, low-power modes): `reference/RM0383...pdf`.
