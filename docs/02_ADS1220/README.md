# TI ADS1220: 24-bit, 4-channel, 2 kSPS low-power ADC (with PGA and reference)

**English** | [한국어](README.ko.md)

Source: `datasheet/ADS1220_datasheet_SBAS501.pdf` (SBAS501D, revised May 2026; not in the GitHub repo, link in [`../README.md`](../README.md))

## Key specifications

| Item | Specification |
|---|---|
| Resolution | 24-bit (no missing codes), up to 20 bits effective |
| Inputs | 2 differential or 4 single-ended (input MUX) |
| PGA | Gain 1 – 128 (1/2/4 with the PGA bypassed) |
| Data rates | Normal: 20, 45, 90, 175, 330, 600, 1000 SPS / Duty-cycle: 5 – 250 SPS / Turbo: 40 – 2000 SPS |
| Digital filter | Single-cycle settling. Simultaneous 50/60 Hz rejection at 20 SPS (NMRR 105 dB) |
| Internal reference | 2.048 V, 5 ppm/°C drift |
| Internal oscillator | ±2 % accuracy |
| Supply | AVDD 2.3 – 5.5 V |
| Current | As low as 120 µA in duty-cycle mode |
| INL | ±6 ppmFSR typ |
| Offset | ±4 µV typ, 0.08 µV/°C drift |
| CMRR | 105 dB at DC, 115 dB at 50/60 Hz (2000 SPS) |
| Other | 2 IDACs (10 µA – 1.5 mA), temperature sensor (±0.5 °C), low-side switch |
| Packages | VQFN-16 (3.5 × 3.5 mm), TSSOP-16 |
| Temperature | −40 to +125 °C |

### Input-referred noise (normal mode, internal 2.048 V reference, µVRMS)

| SPS | G = 1 | G = 8 | G = 32 | G = 128 |
|---|---|---|---|---|
| 20 | 3.71 | 0.80 | 0.23 | 0.09 |
| 90 | 10.55 | 1.51 | 0.42 | 0.18 |

The full tables (Tables 7-1 to 7-8) are in section 7.1 of the datasheet.

## SPI interface

- **SPI mode 1** (CPOL = 0, CPHA = 1), SCLK period at least 150 ns (≈ 6.6 MHz or less)
- Signals: CS, SCLK, DIN, DOUT/DRDY, DRDY (separate pin)
- 4 configuration registers (addresses 0 – 3)

| Command | Code |
|---|---|
| RESET | `0x06` |
| START/SYNC | `0x08` |
| POWERDOWN | `0x02` |
| RDATA | `0x10` |
| RREG | `0x20 \| (rr<<2) \| nn` |
| WREG | `0x40 \| (rr<<2) \| nn` |

Example sequence from the datasheet (section 8.x):
1. RESET.
2. WREG `0x43` with the 4 registers.
3. Read them back with RREG `0x23` to check.
4. START/SYNC `0x08`.
5. Read 24 bits each time DRDY goes low.

## Notes for this ECG project

- **Role:** the ADS1220 is a precision sensor ADC, not an ECG chip. It has no lead-off detection, no RLD and no input protection, so it fits naturally as the **digitiser for the AD8232 output**.
- **Settings for ECG:**
  - Normal mode at 330 or 600 SPS, or turbo mode, covers the 0.5 – 150 Hz diagnostic band. This project runs at 1000 SPS.
  - The 20 SPS 50/60 Hz rejection filter is then not available, so mains noise must be removed with a notch filter in the MCU or on the PC (see [`../ALGORITHMS.md`](../ALGORITHMS.md)).
- **Wiring in this project:** AD8232 `OUTPUT` → AIN0, single-ended against AVSS. This configuration needs the PGA bypassed (gain 1/2/4) and the reference set to AVDD. Register values are in `../WIRING.md`.
- **Alternative:** on an AD8232 board that brings out REFOUT, measuring `REFOUT` on AIN1 differentially is more robust against supply noise.
