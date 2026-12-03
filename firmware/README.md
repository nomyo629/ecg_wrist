# ECG_Wrist firmware

**English** | [한국어](README.ko.md)

This firmware records AD8232 → ADS1220 (1000 SPS, 24-bit) → STM32F411 Black Pill → microSD.
- It drives the registers directly through CMSIS, so no HAL or CubeMX is needed.
- The file system is FatFs R0.15.
- Wiring follows [`../docs/WIRING.md`](../docs/WIRING.md).

## Build

You need the Arm GNU Toolchain (winget `Arm.GnuArmEmbeddedToolchain`), CMake 3.20+ and Ninja.

```powershell
cmake -S . -B build -G Ninja
```

```powershell
cmake --build build
```

Output: `build/ecg_wrist.elf`, `build/ecg_wrist.bin`, `build/ecg_wrist.hex` (about 13 KB of flash, 42 KB of RAM).

## Flashing (KEY + NRST → USB DFU)

**Full procedure and troubleshooting history: [FLASHING.md](FLASHING.md)**

1. Hold **KEY** and press **NRST**. The firmware trims the HSI and jumps into the ROM USB DFU bootloader.
2. Write the image:

```powershell
& "C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe" -c port=usb1 -w build\ecg_wrist.hex -v
```

3. Press NRST to run.

Rules for this board:
- **Do not enter DFU through BOOT0.** This board's HSI runs about +4.5 % fast, and USB writes fail on the BOOT0 path.
- **Keep A10 (PA10) tied to GND.**
- If the application is broken, see FLASHING.md and [`tools/hsi_trim_dfu`](tools/hsi_trim_dfu/README.md) for recovery.
- ST-Link (SWD) is not used in this project.

## Setting up another PC

1. Copy the whole project folder. You can leave out `firmware\build\`, which is regenerated. The copy is about 25 MB.
2. Install the tools (PowerShell):

```powershell
winget install --id Arm.GnuArmEmbeddedToolchain --exact
```

```powershell
winget install --id Kitware.CMake --exact
```

```powershell
winget install --id Ninja-build.Ninja --exact
```

   - Install STM32CubeProgrammer from the ST website.
   - Python 3 (with numpy, scipy and matplotlib) is needed for the PC tools.
3. Open a new terminal and build:

```powershell
cd C:\codes\ECG_Wrist\firmware; cmake -S . -B build -G Ninja; cmake --build build
```

`cmake/arm-none-eabi.cmake` finds the compiler in its default install folder. If you installed it elsewhere, set the environment variable `ARM_TOOLCHAIN_DIR` to that folder.

## Flashing troubleshooting (summary)

From 2026-11-21 to 23, USB DFU writes kept failing, while connecting, reading and erasing worked.
- **Cause:** the first board's **HSI was about +4.5 % fast**. The ROM bootloader measures the 25 MHz crystal with the HSI, read it as 24 MHz, and set up a wrong USB clock.
- **Fix:** `src/dfu_entry.c` in this firmware trims the HSI and then jumps to the bootloader.
- **More:** the full log is in [FLASHING.md](FLASHING.md), and a write-up is in [`../docs/blog/`](../docs/blog/stm32f411_dfu_hsi_rescue_en.md).

Check the connection:

```powershell
& "C:\Program Files\STMicroelectronics\STM32Cube\STM32CubeProgrammer\bin\STM32_Programmer_CLI.exe" -l
```

## Behaviour

| Situation | Action |
|---|---|
| Power on | Initialise and start a **session**. The first file is written once the electrodes are on and 1 s of settling has passed. |
| Electrode off (LO+ high) | Close the current file and power down the ADS1220. **Invalid data is never recorded.** The AD8232 stays on and only LO+ is watched. |
| Electrodes back on | Restart the ADS1220, discard the 1.5 s settling window, and continue in a **new file**. |
| Press KEY (PA0) | During a session: stop (close the file, shut down the AD8232). When stopped: start a new session. In an error state: retry. |
| **Hold KEY while pressing NRST (or powering up)** | Trim the HSI against the crystal and **enter the ROM USB DFU bootloader** for a firmware update (`src/dfu_entry.c`). The LED lights briefly during the trim. |
| While recording | `f_sync` every 2 s, so a sudden power loss costs at most about 2 s of data. |

All files of one session share a `session` number in the header (the number of the session's first file) and carry consecutive `segment` numbers. `seg_start_ms` is the time since the session started, so the files can be put back on a common time axis. Gaps between files are times when the electrodes were off.

**Press KEY to stop before switching off.** Otherwise the last file's header does not get the measured sample rate.

**Lead-off setting:** `AD8232_TWO_ELECTRODE` in `src/ad8232.h` is **currently 1** (since 2026-11-29). That means 2 electrodes (left wrist + right-hand finger) with AC lead-off detection, using LO+ only. It needs the modified module ([`../docs/AD8232_2ELECTRODE_MOD.md`](../docs/AD8232_2ELECTRODE_MOD.md)). With an unmodified module, set it back to 0: 3 electrodes, DC lead-off, LO+ and LO−.

### LED (PC13)

| Pattern | Meaning |
|---|---|
| Short flash every second | Recording valid data |
| Blinking at 2 Hz | In a session but **not recording**: electrode off, or settling |
| Very short flash every 3 s | Stopped |
| N blinks, pause, repeat | Error. **1** = HSE/PLL clock. **2** = no ADS1220 response (register read-back failed). **3** = SD card missing, or mount or write failed. |

## File format (`ECG_nnnn.BIN`)

| Offset | Contents |
|---|---|
| 0 – 511 | Header (`ecg_header_t` in `src/ecglog.h`, **version 3**). Fields: magic `ECGWRST1`, nominal SPS, VREF, sample count, first-to-last sample time in ms, dropped count, ring-buffer capacity and peak use, **session number, segment number, segment start time** |
| 512 – | One little-endian `uint32` per sample |

Sample `uint32` layout:

| Bits | Contents |
|---|---|
| 0 – 23 | ADS1220 code (24-bit two's complement). Voltage = code / 2²³ × 3.3 V |
| 27 | GAP: samples were lost to a buffer overflow just before this one |

v3 files contain only valid samples, so the old LO+/LO−/SETTLING bits (24–26) are always 0. The sample rate is (sample count − 1) / `duration_ms`.

Storage: 1000 SPS × 4 B = 4 KB/s ≈ 14 MB per hour.

**Ring-buffer peak (`buf_high_water`):** the most samples that ever waited in the buffer for an SD write.
- It is written when the file is closed normally. The converter prints it, for example `ring buffer peak: 312 / 8192 samples (3.8 %, 316 ms of SD write backlog)`.
- If long recordings push it to tens of percent, use a faster card or a larger buffer.
- A value of 8192 means the buffer overflowed: check `dropped` and the GAP flags.

Convert to CSV on the PC. You get one CSV per file, and `time_s` is seconds since the session started. `--plot` draws all files of a session on one time axis and needs matplotlib.

```powershell
python ..\tools\ecg_bin2csv.py "E:\ECG_*.BIN" --plot
```

For the full analysis (QRS detection, HRV, quality, arrhythmia), see [`../algorithm/`](../algorithm/) and [`../docs/ALGORITHMS.md`](../docs/ALGORITHMS.md).

## Source layout

| File | Role |
|---|---|
| `src/board.h` | Pin map and GPIO helpers |
| `src/clock.c` | HSE 25 MHz → SYSCLK 96 MHz (APB2 96 MHz, APB1 48 MHz), 1 ms SysTick, DWT µs delay |
| `src/spi.c` | Polled SPI driver |
| `src/ads1220.c` | ADS1220: reset, register write with read-back check, START/POWERDOWN/resume, DRDY (PB0) → EXTI0, boot-time input diagnostics |
| `src/ad8232.c` | SDN (PA8) output, LO+ (PB1) / LO− (PB10) inputs, 2- or 3-electrode setting |
| `src/acq.c` | DRDY interrupt and its state machine (settle → record → stop the ADC on lead-off). Stores valid samples plus segment start/end markers in the ring buffer (8192 × 4 B). |
| `src/sdcard.c` | SD/SDHC SPI-mode driver (SPI2, 375 kHz init → 12 MHz). 512 B blocks move by **DMA1 Stream 4 (TX) + Stream 3 (RX)**, and the CPU sleeps in WFI during transfers and card-busy waits. |
| `src/diskio.c` | FatFs ↔ sdcard glue |
| `src/ecglog.c` | Creates segment files, writes in 512 B sectors, updates the header on close |
| `src/dfu_entry.c` | KEY at reset: trims the HSI with TIM11 against the HSE and jumps to the ROM DFU bootloader |
| `src/main.c` | Session state machine (recording / stopped / error), opens and closes files from the markers, KEY, LED |
| `vendor/` | CMSIS (Arm, ST) and FatFs (elm-chan). FatFs `ffconf.h` has 3 lines changed (marked `ECG_Wrist`). |

## First-test checklist

1. **ADS1220 response:** if the LED blinks 2 times, check the SPI1 wiring (PA4–PA7) and the ADS1220 supply.
2. **SD card:** if the LED blinks 3 times, check that the card is FAT32, that the module runs at 3.3 V, and the SPI2 wiring (PB12–PB15).
3. **Lead-off:** without electrodes, the LED should blink at 2 Hz and no file should appear. With electrodes on, it should change to a flash every second after 1–1.5 s, and a new file should appear. Check 2-electrode operation only after converting the AD8232 circuit to AC lead-off.
4. **Measured sample rate:** the converter's "measured SPS" should be about 988 ± 20. The real rate for the "1000 SPS" setting is 4.096 MHz ÷ 4144 = 988.4 SPS, and the internal oscillator tolerance is ±2 %.

## Not done yet

- **Hardware test (2026-11-23):** ADS1220 communication, SD logging (0 dropped samples), lead-off segmentation and KEY DFU all work. A clean ECG trace has not been obtained yet. Electrode contact is the suspected cause ([`../WORKLOG.md`](../WORKLOG.md)).
- **No RTC timestamps:** file times are the FatFs fixed value (2026-01-01).
- **No digital filtering or R-peak detection in the firmware:** the raw signal is recorded and processed on the PC ([`../algorithm/`](../algorithm/)). The PC tools can export a real-time filter as a C coefficient table (`--export-c`) for later use here.
- **No low-power optimisation (Stop mode) yet:** the CPU uses WFI while recording, and SD transfers use DMA.
