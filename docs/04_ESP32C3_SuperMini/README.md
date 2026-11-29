# ESP32-C3 SuperMini: ⚠️ order cancelled on 2026-11-23 (kept for reference only)

**English** | [한국어](README.ko.md)

RISC-V at 160 MHz, 400 KB SRAM, Wi-Fi + BLE 5, on-chip USB serial/JTAG.

This board was considered as a replacement MCU while the Black Pill's DFU problem was unsolved. After the HSI-trim fix, the project stayed on the **Black Pill**, and this board was not bought.

## Known problems (community reports)

| Problem | Details | Impact on this project |
|---|---|---|
| Antenna (some lots) | Around 2024, some lots placed the crystal too close to the ceramic antenna (0.3 mm instead of the recommended 1.0 mm), giving weak Wi-Fi/BLE | None for SD logging. With BLE, lower the TX power or improve the antenna |
| Power | Up to 500 mA current spikes when transmitting → resets / brown-outs with weak regulators | With radio on, the 3.3 V rail can wobble and add noise to the AD8232/ADS1220 → analog supply filtering matters |
| Windows detection / upload | COM port appears and disappears, or uploads fail | Enter download mode with **BOOT held, press RESET, release BOOT**. Arduino setting "USB CDC On Boot: Enabled" |
| GPIO20/21 | Closest to the antenna; wires there detune it | Avoid these pins or keep wires short if BLE is used |
| Flash-less variants | Some boards reportedly use a chip variant without flash | Check the chip marking **ESP32-C3FH4** (4 MB on chip) |

## Design notes for Wi-Fi use (2026-11-23)

**Draft pin map v2 (GPIO21 left free).** The ADS1220 runs in combined DOUT/DRDY mode (REG3 DRDYM = 1), so no dedicated DRDY pin is needed.

| Signal | GPIO | Notes |
|---|---|---|
| SD SCK / MISO / MOSI / CS | 4 / 5 / 6 / 7 | Hardware SPI |
| ADS1220 SCLK / DIN / DOUT·DRDY / CS | 10 / 3 / 1 / 0 | Software SPI; data-ready from the DOUT falling edge |
| AD8232 LO+ | 2 | Strapping pin (input; check boot effect) |
| AD8232 SDN | 20 | Rarely changes; short wire |
| LED / button | 8 / 9 | On the board (strapping pins) |
| GPIO21 | free | Closest to the antenna |

**Effects of Wi-Fi on the ECG and countermeasures**
- **Supply:** TX current spikes make the 3.3 V rail wobble. The ADS1220 uses AVDD as its reference, so the wobble goes straight into the readings. Use a **separate low-noise LDO for the analog side**, or at least a ferrite bead and capacitors.
- **Electrode leads:** they pick up 2.4 GHz. Route them away from the antenna.
- **CPU load:** the single core shares time between Wi-Fi and the 1 ms ADC reads. Give the ADC read the highest interrupt priority and absorb delays in a ring buffer, then check for dropped samples on real hardware.

**Usage options**
- A. Record to SD during measurement, then send files over Wi-Fi afterwards. This uses little power, and the radio is off while measuring, so it adds no noise. (**Recommended**)
- B. Stream over Wi-Fi in real time. This uses more power and needs noise countermeasures.
- C. Stream live over BLE to a phone, and send files over Wi-Fi.

## Checks on arrival (each board)

1. Check the chip marking (ESP32-C3FH4).
2. Upload an LED-blink firmware and confirm that upload and run work.
3. **Check the Wi-Fi signal strength (RSSI).** If it is weak, try a lower TX power.
4. Use the best board.

## Sources

- [ESP32-C3 Super Mini (DONE.LAND)](https://done.land/components/microcontroller/families/esp/esp32/developmentboards/esp32-c3/c3supermini/)
- [ESP32-C3 supermini and why to avoid them](https://wereallgeeks.wordpress.com/2026/05/07/esp32-c3-supermini-bad/)
- [ESP32 C3 Super Mini WiFi Fix (Hackaday.io)](https://hackaday.io/project/205906-esp32-c3-super-mini-wifi-fix-3-methods-that-work)
- [ESP32 C3 super mini wifi signal booster (Home Assistant Community)](https://community.home-assistant.io/t/esp32-c3-super-mini-wifi-signal-booster/657661)
- [ESP32-C3 Super Mini - Can't upload any sketch (Arduino Forum)](https://forum.arduino.cc/t/esp32-c3-super-mini-cant-upload-any-sketch/1229072)
- [Win10 Can't see esp32 C3 SuperMini (esp32.com)](https://esp32.com/viewtopic.php?p=130067)
- [ESP32 C3 SuperMini / C3-Zero not responding (PlatformIO Community)](https://community.platformio.org/t/esp32-c3-supermini-c3-zero-not-responding/45853)
