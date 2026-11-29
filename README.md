# ECG_Wrist

**English** | [한국어](README.ko.md)

![First recording: heartbeat recovered after 60 Hz notch and band-pass filtering](docs/results/ecg_0007_filtered.png)

*First recording from this device (2026-11-23): heartbeat at 76 bpm after removing 60 Hz mains interference. Details and current limitations: [docs/results/](docs/results/README.md).*

A wrist-worn ECG recorder built from low-cost parts, with bare-metal firmware for the STM32F411:

```
electrodes ─► AD8232 ─► ADS1220 ─────► STM32F411 ─────► microSD
              analog    24-bit ADC     "Black Pill"     FAT32 files
              front end 1000 SPS, SPI  CMSIS + FatFs    one file per segment
```

The firmware is written directly against the CMSIS register headers (no HAL, no CubeMX) and is about 13 KB.

## Highlights

- **Interrupt-driven acquisition.** The ADS1220's DRDY line triggers an EXTI interrupt every ~1 ms, the ISR reads 3 bytes over SPI1 and pushes the sample into an 8192-entry ring buffer. SD writes run in the main loop over SPI2 with DMA, so a slow card cannot cause dropped samples. Measured on hardware: 0 dropped samples, peak buffer use 20–57 ms.
- **Lead-off aware recording.** When the AD8232 reports an electrode off, the current file is closed and the ADC is powered down. When the electrodes are back, the firmware discards the 1.5 s filter-settling window and starts a new file. Each file header carries session, segment and start-time fields so the segments line up on one time axis.
- **Rescuing a board whose USB DFU was broken.** On this Black Pill, DFU could connect, read and erase, but every write failed. Measurement showed the chip's **HSI oscillator was +4.5 % fast** (outside the datasheet limits), so the ROM bootloader misread the 25 MHz crystal and produced a bad USB clock. A **504-byte** firmware, small enough to get through the broken link, measures the HSI against the crystal with TIM11, trims it, and jumps into the ROM bootloader, which keeps the trim. The same code now lives in the application: **hold KEY + press NRST** → trimmed HSI → USB DFU. Full write-up: [docs/blog/stm32f411_dfu_hsi_rescue_en.md](docs/blog/stm32f411_dfu_hsi_rescue_en.md).
- **On-board diagnostics.** At boot the firmware measures every ADS1220 input plus its internal supply monitor and shorted-input check, and writes the results to `ADC_DIAG.TXT`, which helps tell wiring problems apart from firmware problems.
- **PC tooling.** [tools/ecg_bin2csv.py](tools/ecg_bin2csv.py) converts the binary recordings to CSV and plots a session on a common time axis.
- **ECG analysis algorithms (Python).** Pan-Tompkins QRS detection, HRV (time and frequency domain), per-window signal quality, an anomaly detector and a rule-based classifier for 12 arrhythmia findings, plus a causal real-time filter that exports C coefficients for the firmware. Validated on synthetic ECG with known ground truth (9 tests). Details: [docs/ALGORITHMS.md](docs/ALGORITHMS.md).

## Repository layout

```
firmware/
  src/                  application (acquisition, ADS1220, AD8232, SD + FatFs glue, DFU entry)
  tools/hsi_trim_dfu/   504-byte HSI-trim rescue firmware
  vendor/               CMSIS (Arm, ST) and FatFs (elm-chan), unmodified except ffconf.h
  CMakeLists.txt        CMake + Ninja build for the Arm GNU Toolchain
tools/
  ecg_bin2csv.py        recording → CSV / plot
algorithm/              ECG analysis (Python, PC)
  ecg_analyze.py        CLI: QRS, HRV, quality, anomalies, arrhythmia → report / JSON / figure
  ecg_algorithms.py     filters, Pan-Tompkins, HRV, signal quality, anomaly detector
  ecg_arrhythmia.py     rule-based arrhythmia classifier (12 findings)
  ecg_synth.py          synthetic ECG with ground truth; test_ecg_algorithms.py runs the tests
docs/
  WIRING.md             pin map, ADS1220 register settings, design notes
  wiring_schematic.svg  module wiring diagram
  ad8232_2electrode_schematic.svg   2-electrode AD8232 front end (datasheet Fig. 62 + 66)
  AD8232_2ELECTRODE_MOD.md          converting the SparkFun-style module to 2 electrodes
  blog/                 write-up of the DFU / HSI investigation (EN + KO)
  results/              analysis plots of the first recording
  ALGORITHMS.md         how the analysis algorithms work, with validation results
WORKLOG.md              dated progress log and next steps
```

Folder READMEs are in English with a Korean version (`README.ko.md`) next to each. The detailed design notes (`docs/WIRING.md`, `docs/AD8232_2ELECTRODE_MOD.md`, `firmware/FLASHING.md`, `WORKLOG.md`) are in Korean; the blog post is available in both.

## Hardware

| Part | Role | Interface |
|---|---|---|
| WeAct-style **STM32F411CEU6** Black Pill (25 MHz HSE) | MCU, 96 MHz | – |
| **ADS1220** (TI) | 24-bit ΔΣ ADC, AIN0 single-ended, VREF = AVDD | SPI1 (PA4–PA7), DRDY on PB0 |
| **AD8232** module (SparkFun-style) | ECG front end, 0.5–40 Hz, gain ≈ 1100 | OUTPUT → ADS1220 AIN0, LO+ PB1, LO− PB10, SDN PA8 |
| microSD (3.3 V) | storage, FAT32 | SPI2 (PB12–PB15) + DMA |

Full pin map: [docs/WIRING.md](docs/WIRING.md). PA10 must be tied to GND on this board for reliable bootloader entry.

## Build

Requirements: Arm GNU Toolchain (arm-none-eabi-gcc 14.x), CMake ≥ 3.20, Ninja.

```sh
cd firmware
cmake -S . -B build -G Ninja
cmake --build build        # → build/ecg_wrist.elf / .bin / .hex
```

## Flash

1. Hold **KEY** and press **NRST**. The HSI is trimmed and the ROM USB DFU bootloader starts.
2. Write `build/ecg_wrist.hex` with STM32CubeProgrammer over USB (or `STM32_Programmer_CLI -c port=usb1 -w build/ecg_wrist.hex -v`).
3. Press NRST to run.

Do not enter DFU through BOOT0 on this board; that path skips the HSI trim. Recovery steps for a broken application are in [firmware/FLASHING.md](firmware/FLASHING.md).

## Recording format

`ECG_nnnn.BIN`: a 512-byte header (sample rate, VREF, sample count, duration, session / segment / start time, ring-buffer peak) followed by one little-endian `uint32` per sample (24-bit two's-complement code + flags). Details: [firmware/src/ecglog.h](firmware/src/ecglog.h).

```sh
python tools/ecg_bin2csv.py "E:/ECG_*.BIN" --plot
python algorithm/ecg_analyze.py E:/ECG_0001.BIN --plot report.png    # full analysis
```

## Status

- Working on hardware: KEY-based USB updates, ADS1220 SPI, SD logging, lead-off segmentation, boot diagnostics.
- First result: a regular heartbeat recovered from the first recording ([docs/results/](docs/results/README.md)).
- In progress: getting a clean ECG trace. Recordings so far show mains (60 Hz) interference and a weak heartbeat, traced to electrode contact during the tests (the AD8232 output reads 1.65 V with electrodes on and 0.5 V with them off).
- Next: convert the AD8232 module to a 2-electrode (wrist + finger) configuration.

See [WORKLOG.md](WORKLOG.md) for the dated log.

## Third-party code and references

- CMSIS Core (Arm, Apache-2.0) and STM32F4 CMSIS device files (ST, Apache-2.0): `firmware/vendor/cmsis/`
- FatFs R0.15 (ChaN, BSD-style): `firmware/vendor/fatfs/`
- AD8232 module modification images are derived from SparkFun's *AD8232 Heart Rate Monitor* schematic (CC BY-SA 3.0).
- Vendor datasheets and reference manuals are not redistributed here; links are in [docs/README.md](docs/README.md).
