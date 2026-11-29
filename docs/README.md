# ECG_Wrist documentation

**English** | [한국어](README.ko.md)

Datasheets, reference material and board documents for the three main parts of the wrist ECG project.
- Each part's folder has a `README.md` with a summary of the key specifications.
- Wiring and the ADS1220 register settings are in [`WIRING.md`](WIRING.md).

**AD8232 module 2-electrode conversion guide: [`AD8232_2ELECTRODE_MOD.md`](AD8232_2ELECTRODE_MOD.md)**
**ECG analysis algorithms: [`ALGORITHMS.md`](ALGORITHMS.md)** · **First recording results: [`results/`](results/README.md)**

> The vendor PDFs and 3D models listed below are **not included in the GitHub repository**, because they are copyrighted by ST, TI, ADI, WeAct and SparkFun. Download them from the source links at the bottom and place them at the paths shown.

```
docs/
├── AD8232_2ELECTRODE_MOD.md  steps to convert the AD8232 module to 2 electrodes (with pictures)
├── WIRING.md                 module-to-module wiring, settings and review notes
├── ALGORITHMS.md             PC analysis: filters, QRS, HRV, quality, anomalies, arrhythmia
├── results/                  analysis plots of the first recording
├── algorithms/               figures for ALGORITHMS.md
├── blog/                     DFU / HSI rescue write-up (EN + KO)
├── wiring_schematic.svg      wiring diagram (rev. 2: includes AD8232 LO+/LO−/SDN)
├── ad8232_2electrode_schematic.svg  AD8232 2-electrode circuit (Fig. 62 input + Fig. 66 filter)
├── 01_STM32F411_BlackPill/   MCU board (WeAct Black Pill V3.1, STM32F411CEU6)
│   ├── datasheet/            chip datasheet (electrical characteristics, pin functions, package)
│   ├── reference/            reference manual (peripherals at register level)
│   └── board/                board schematic, pinout, outline, 3D (STEP)
│       └── components/       datasheets for the on-board LDO and optional SPI flash
├── 02_ADS1220/               24-bit delta-sigma ADC (TI)
│   └── datasheet/
├── 03_AD8232/                single-lead ECG analog front end (ADI)
│   ├── datasheet/
│   └── board/                SparkFun module schematic, modification step images (mod_step*.png)
└── 04_ESP32C3_SuperMini/     (order cancelled, kept for reference) ESP32-C3 research notes
```

## File list

| Part | File | Document | Revision | Source |
|---|---|---|---|---|
| STM32F411 | `datasheet/STM32F411xC_xE_datasheet_DS10314.pdf` | Datasheet (149 p) | Rev 7 | ST (copy in the WeAct GitHub repo) |
| STM32F411 | `reference/RM0383_STM32F411_reference_manual.pdf` | Reference manual (844 p) | Rev 3 | ST (copy in the WeAct GitHub repo) |
| Black Pill | `board/BlackPill_V3.1_schematic.pdf` | Schematic | V3.1 | WeAct Studio |
| Black Pill | `board/BlackPill_V3.0_schematic.pdf` | Schematic (**the version printed on the board in use**) | V3.0 | WeAct Studio |
| Black Pill | `board/BlackPill_V2.0+_pinout.pdf` | Pinout | V2.0+ | WeAct Studio |
| Black Pill | `board/BlackPill_V3.1_board_outline.pdf` | Outline and dimensions | V3.1 | WeAct Studio |
| Black Pill | `board/BlackPill_V3.1_3D.step` | 3D model (for case design) | V3.1 | WeAct Studio |
| Black Pill | `board/components/*.pdf` | 3.3 V LDO (ME6231 / AP7343D), W25Q64 flash | – | WeAct Studio |
| ADS1220 | `datasheet/ADS1220_datasheet_SBAS501.pdf` | Datasheet (78 p) | SBAS501D (2026-05) | TI |
| AD8232 | `datasheet/AD8232_datasheet.pdf` | Datasheet (28 p) | Rev. A | ADI (copy on the SparkFun CDN) |
| AD8232 module | `board/SparkFun_AD8232_breakout_schematic.pdf` | Module schematic (2-electrode notes in `03_AD8232/README.md`) | v10 (2014-07) | SparkFun |

## Documents not downloaded (fetch manually)

st.com and analog.com did not respond to automated downloads. Get these in a browser if needed.

- **ES0287** STM32F411 errata: https://www.st.com/resource/en/errata_sheet/es0287-stm32f411xc-and-stm32f411xe-device-errata-stmicroelectronics.pdf
- **PM0214** Cortex-M4 programming manual (FPU/DSP instructions): https://www.st.com/resource/en/programming_manual/pm0214-stm32-cortexm4-mcus-and-mpus-programming-manual-stmicroelectronics.pdf
- **Latest AD8232** datasheet (ADI official): https://www.analog.com/media/en/technical-documentation/data-sheets/ad8232.pdf

## Source links

- WeAct Black Pill repository: https://github.com/WeActStudio/WeActStudio.MiniSTM32F4x1
- ST STM32F411CE product page: https://www.st.com/en/microcontrollers-microprocessors/stm32f411ce.html
- TI ADS1220 product page: https://www.ti.com/product/ADS1220
- ADI AD8232 product page: https://www.analog.com/en/products/ad8232.html
- SparkFun AD8232 repository: https://github.com/sparkfun/AD8232_Heart_Rate_Monitor

_Collected: 2026-11-21_
