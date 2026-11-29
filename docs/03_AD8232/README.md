# ADI AD8232: single-lead heart-rate / ECG analog front end

**English** | [한국어](README.ko.md)

Source: `datasheet/AD8232_datasheet.pdf` (Rev. A, copy on the SparkFun CDN; not in the GitHub repo). For the latest revision, see the ADI link in [`../README.md`](../README.md).

## Key specifications (VS = 3 V, 25 °C)

| Item | Specification |
|---|---|
| Use | Single-lead ECG / biopotential signal conditioning |
| Supply | Single 2.0 – 3.5 V |
| Current | 170 µA typ, with a shutdown (SDN) pin |
| Electrodes | 2 or 3 |
| Instrumentation amplifier gain | 100 V/V (with DC blocking) |
| Half-cell potential tolerance | ±300 mV (DC differential input range) |
| CMRR | 80 dB min / 86 dB typ (DC – 60 Hz) |
| Input bias current | 50 pA typ, 200 pA max |
| Input impedance | Differential 10 GΩ ‖ 7.5 pF, common mode 5 GΩ ‖ 15 pF |
| Input noise (RTI) | 100 nV/√Hz at 1 kHz; 14 µVp-p in 0.5 – 40 Hz |
| Output | Rail-to-rail (0.1 V to VS − 0.1 V) |
| Filters | 2-pole adjustable high-pass + uncommitted op amp for a 3-pole low-pass |
| Other | Fast restore, lead-off detection (AC/DC), RLD amplifier, REFOUT virtual-ground buffer, RFI filter, 8 kV HBM ESD |
| Package | LFCSP-20, 4 × 4 mm |
| Temperature | Specified 0 – 70 °C, operating −40 to +85 °C |

## Main pins

| Pin | Function |
|---|---|
| OUT | Filtered, amplified ECG output (referenced to REFOUT) |
| REFOUT | Virtual ground (usually VS/2) |
| LOD+, LOD− | Lead-off detection digital outputs |
| SDN | Shutdown when low |
| FR | Enables fast restore |
| AC/DC | Selects the lead-off detection mode |
| RLDFB / RLD | Right-leg drive (3-electrode configuration) |

## Board (SparkFun breakout and compatible modules)

Most AD8232 modules on the market follow the SparkFun design. Schematic: [`board/SparkFun_AD8232_breakout_schematic.pdf`](https://github.com/sparkfun/AD8232_Heart_Rate_Monitor) (AD8232_Heart_Rate_Monitor v10, 2014-07-15).

The table below was checked directly against that schematic. If your module is a clone, part numbers and positions may differ, so compare with the actual board.

### Module circuit (checked against the schematic)

| Item | Module configuration | Meaning |
|---|---|---|
| Header JP3 | 1 GND, 2 3.3V, 3 OUTPUT, 4 LO−, 5 LO+, 6 SDN | |
| Electrodes | LA → R3 180 kΩ → +IN, RA → R4 180 kΩ → −IN, RL → R5 360 kΩ → RLD | 3.5 mm jack (JP2) or pads (JP1) |
| Input bias | R1, R2 10 MΩ → common node → **R17 0 Ω → 3.3 V** | Pull-up for DC lead-off (datasheet Fig. 50) |
| R18 (DNP, not fitted) | Bias node → **SW node** | **Not** an RLD option |
| AC/DC | **R19 0 Ω → GND** (DC mode), with an empty **R20 (DNP) → 3.3 V** position | Remove R19 and fit R20 for AC mode |
| FR | 3.3 V | Fast restore enabled |
| Filters | C4, C6 0.33 µF, R11, R13 10 MΩ, R12 1.4 MΩ, R6, R7 1 MΩ, C1 1.5 nF, C3 10 nF, R8 100 kΩ, R9 1 MΩ | Same as datasheet Fig. 66: 0.5–40 Hz, gain ≈ 1100 |
| REFIN | R10, R14 10 MΩ divider + C7 0.1 µF | 1.65 V |
| **SDN pull-up** | **R15 10 kΩ → 3.3 V (already on the module)** | No external pull-up needed |
| **Output LED** | OUTPUT → R16 1 kΩ → red LED D1 → **SJ4 (LED DISABLE, closed by default)** → GND | When the signal peak exceeds the LED forward voltage, the LED draws current from the output and can distort the waveform |

### Using the module as is (3 electrodes)

This works without modification and is a good way to test the whole signal path first.
- Electrodes: LA (left arm / wrist), RA (right arm / hand), RL (right leg, or a third spot such as lower on the right wrist).
- Firmware: set `AD8232_TWO_ELECTRODE` in `firmware/src/ad8232.h` to **0** (uses both LO+ and LO−).

### Converting to 2 electrodes (wrist + finger)

**→ Step-by-step guide with pictures: [`../AD8232_2ELECTRODE_MOD.md`](../AD8232_2ELECTRODE_MOD.md)** (in Korean)

Summary:
1. Remove R19 and bridge R20 (AC mode).
2. Remove R17 and add a jumper from the bias node to the RL pin (RLD bias).
3. Cut SJ4 (disconnects the LED).
4. LA = left wrist, RA = right-hand finger.
5. Set `AD8232_TWO_ELECTRODE 1` in the firmware.

Full 2-electrode reference schematic, for building your own board: [`../ad8232_2electrode_schematic.svg`](../ad8232_2electrode_schematic.svg)

## Connecting to the Black Pill

| AD8232 module | Black Pill |
|---|---|
| 3.3V / GND | 3.3V / GND |
| OUTPUT | ADS1220 AIN0 (this project's wiring, `../WIRING.md`) |
| LO+ / LO− | PB1 / PB10 (GPIO inputs). Only LO+ is used with 2 electrodes (AC mode). |
| SDN | PA8 (GPIO output). The module's R15 10 kΩ already provides the pull-up. |

Details are in `../WIRING.md`.

- The target configuration is 2 electrodes (wrist + finger). Without an RLD electrode the CMRR is lower. Connect the 10 MΩ bias resistors to RLD to suppress common-mode signals, and also use a 60 Hz notch filter in the MCU or on the PC. The circuit is described under "2전극 구성" (2-electrode configuration) in `../WIRING.md`.
