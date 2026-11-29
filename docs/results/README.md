# First recording results

Analysis plots from the first hardware test on 2026-11-23. Only these plots are published. The raw recordings stay private because they are personal biometric data.

## Recording conditions

| Item | Value |
|---|---|
| File | `ECG_0007.BIN` (one 90 s segment) |
| Front end | SparkFun-style AD8232 module, 3 electrodes, unmodified |
| ADC | ADS1220, AIN0 single-ended, VREF = AVDD (3.297 V) |
| Sample rate | 980.4 SPS measured (1000 SPS nominal), 0 dropped samples |
| Electrodes | gel electrodes, contact not verified during the test |

## 1. Raw signal

![Raw signal](ecg_0007_raw.png)

The trace centres at about 0.29 V instead of the expected 1.65 V (mid-supply). In the 200 ms zoom, 60 Hz mains interference dominates.

## 2. Spectrum

![Power spectral density](ecg_0007_spectrum.png)

Peaks at 60 Hz and its harmonics (120, 180, 240 Hz). About 21 % of the signal power is mains interference.

## 3. After filtering: heartbeat visible

![Filtered signal with detected beats](ecg_0007_filtered.png)

Processing (offline, Python/SciPy): notch filters at 60/120/180/240 Hz (Q = 30), then a 0.5–40 Hz 3rd-order Butterworth band-pass (zero phase). Peak detection finds a **regular heartbeat at a median of 76 bpm** (62 beats in 49 s).

The QRS complexes point downward. The likely cause is that the electrode polarity (LA/RA) was swapped in this test.

## What this shows, and what it does not

- **Works:** the whole chain from AD8232 through ADS1220, STM32 and the SD card records continuously with no lost samples. A real cardiac rhythm can be recovered from the file.
- **Not yet right:** the QRS amplitude is about 5 mV at the ADC input, roughly 1/200 of what the AD8232's gain (about 1100) should give. The 0.29 V offset matches the module's output with an electrode off (0.5 V or lower measured), so the most likely cause is poor or missing electrode contact during this recording, not the ADC or firmware.
- **Next:** check LO+/LO− behaviour and electrode contact, then convert the module to a 2-electrode wrist + finger setup ([AD8232_2ELECTRODE_MOD.md](../AD8232_2ELECTRODE_MOD.md)).

This is a hobby project and not a medical device. These plots are not suitable for any diagnosis.
