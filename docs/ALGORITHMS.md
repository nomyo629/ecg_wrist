# ECG analysis algorithms (PC)

Python tools that analyse the `ECG_nnnn.BIN` recordings. They need only numpy, scipy and matplotlib.

> Experimental code for learning. It is **not a medical device**. A single wrist lead with textbook thresholds cannot diagnose anything.

| File | Contents |
|---|---|
| [algorithm/ecg_algorithms.py](../algorithm/ecg_algorithms.py) | filters, Pan-Tompkins QRS detection, HRV, signal quality, anomaly detector |
| [algorithm/ecg_arrhythmia.py](../algorithm/ecg_arrhythmia.py) | rule-based arrhythmia classifier (12 findings + normal sinus rhythm) |
| [algorithm/ecg_analyze.py](../algorithm/ecg_analyze.py) | command-line tool: report, JSON, 4-panel figure, C filter export |
| [algorithm/ecg_synth.py](../algorithm/ecg_synth.py) | synthetic ECG with known ground truth (all rhythm events below) |
| [algorithm/test_ecg_algorithms.py](../algorithm/test_ecg_algorithms.py) | 9 tests on synthetic data |

## Quick start

```sh
python algorithm/ecg_analyze.py log/ECG_0007.BIN --plot out.png --json out.json
python algorithm/ecg_analyze.py --synthetic mixed --plot demo.png     # no recording needed
python algorithm/ecg_analyze.py --export-c                            # real-time filter for the firmware
python algorithm/test_ecg_algorithms.py                               # or: python -m pytest algorithm/
```

Options: `--mains 50` for 50 Hz countries, `--skip N` to drop the first N seconds, `--zoom T0 T1` for the ECG panel.

![Synthetic demo: PVC, PAC, bigeminy, VT run and a sinus pause, all found](algorithms/demo_mixed.png)

*Synthetic demo (`--synthetic mixed`, with mains hum and noise added). One PVC at 15 s, a PAC at 30 s, bigeminy from 45 to 58 s, a VT run from 70 to 73 s and a sinus pause at 90 s. All five events are found and named correctly.*

## 1. Filters

- **Offline (zero phase):** IIR notches at 60/120/180/240 Hz (Q = 30), then a 0.5–40 Hz Butterworth band-pass (`filtfilt`). The QRS shape is not delayed or distorted.
- **Real time (causal):** `design_realtime_sos()` builds a 2nd-order 0.5–40 Hz band-pass plus a 60 Hz notch as 3 biquads.
  - `StreamingFilter` runs them sample by sample in transposed direct form II, the same arithmetic a Cortex-M4 would do in the DRDY interrupt.
  - The tests show that `float32` stays within 2 mV of `float64` on a 1 V signal.
- `--export-c` prints the coefficient table ready to paste into the firmware.

## 2. QRS detection: Pan-Tompkins (1985)

1. 5–15 Hz band-pass, 5-point derivative, squaring, 150 ms moving-window integration.
2. Adaptive signal and noise levels (SPKI / NPKI) with threshold THR1 = NPKI + 0.25 (SPKI − NPKI), learned during the first 2 s.
3. 200 ms refractory period. T-wave rejection: a candidate within 360 ms of a beat whose slope is less than half that beat's slope is treated as a T wave.
4. **Search-back:** if no beat appears for 1.66 × the mean RR, the largest skipped peak above THR1/2 is accepted. The threshold is halved during irregular rhythm.
5. The R peak is placed on the cleaned ECG. **Polarity is detected automatically**, which matters on this device: in ECG_0007 the QRS is inverted, probably because the electrodes were swapped. A beat of opposite polarity, such as a PVC, is marked at its own largest deflection.

Synthetic test, 120 s: sensitivity and positive predictivity are both above 99 %. This holds clean and with heavy noise plus mains hum (8× the noise, 0.4 V of hum).

## 3. Heart rate and HRV

- **NN cleaning:** an RR interval is rejected if it is outside 0.3–2.0 s, or if it differs from the local median by more than 20 %.
- **Time domain:** mean/min/max HR, mean NN, SDNN, RMSSD, SDSD, pNN50. Successive differences are taken only between adjacent NN intervals.
- **Frequency domain:**
  - Method: cubic resampling at 4 Hz, detrending, Welch PSD.
  - Bands: VLF, LF (0.04–0.15 Hz), HF (0.15–0.4 Hz), LF/HF, normalised units.
  - Values are flagged unreliable below 2 minutes.

## 4. Signal quality (5 s windows → good / fair / bad)

| Check | Rule | Label |
|---|---|---|
| Clipping | more than 1 % of samples within 1 % of the rails | bad |
| Flat line | cleaned std below 10 µV | bad |
| Lead off | mean more than 0.6 V away from VREF/2. The AD8232 output sits at mid-supply when the electrodes are connected. | bad |
| Mains | 60 Hz plus harmonics above 50 % (fair) or 90 % (bad) of raw AC power | fair / bad |
| HF noise | power from 45 Hz to Nyquist (mains removed) above 0.3 × the 0.5–40 Hz power | fair |
| Kurtosis | below 4 (a clean ECG is peaky) | fair |
| Beat shape | mean correlation with the median beat below 0.8 (fair) or 0.5 (bad); no beats (fair) | fair / bad |

In the report and JSON, arrhythmia findings that fall in windows with noise-type problems are marked **low confidence**.

## 5. Anomaly detector

`detect_anomalies()` looks for events without naming a diagnosis:
- premature beats (RR below 80 % of the local median, with any compensatory pause noted);
- pauses (RR above 2 s or above 1.8 × the median);
- sustained bradycardia below 50 bpm or tachycardia above 100 bpm (at least 10 s);
- irregularly irregular stretches (normalised RMSSD and RR-histogram entropy over 30 beats);
- beat-shape outliers: a robust z-score (median/MAD) of QRS width, amplitude or template correlation.

Probable detector errors (RR ≈ 2× the median, or two short RRs adding up to one) are reported separately as `missed_or_extra_beat`, so they are not mistaken for arrhythmia.

## 6. Arrhythmia classifier: 12 findings

Every beat gets an RR, a QRS width, a template correlation and a **P-wave search**. The search covers 80–400 ms before the R peak, starts after a rate-corrected T-wave margin, and requires a PR that is consistent with the neighbouring beats. Beats are then labelled:
- **V:** wide or misshapen, with no P wave;
- **S:** premature, with a normal QRS;
- **N:** everything else.

A 16-beat sliding window then decides the rhythm.

| Code | Finding | Rule (simplified) |
|---|---|---|
| NSR | Normal sinus rhythm | 60–100 bpm, P waves in at least 60 % of beats, PR ≤ 200 ms |
| SB | Sinus bradycardia | as NSR but below 60 bpm |
| ST | Sinus tachycardia | as NSR but above 100 bpm |
| AF | Atrial fibrillation (AF-like) | irregularly irregular (nRMSSD above 0.10, high RR entropy), consistent P waves below 60 % |
| SVT | Supraventricular tachycardia | above 150 bpm, regular, narrow QRS, P waves below 40 % |
| AVB1 | 1st-degree AV block | P waves present, median PR above 200 ms |
| AVB2 | 2nd-degree AV block (dropped QRS) | long RR with a P wave on schedule (one normal RR after the previous P) and no QRS |
| PAUSE | Sinus pause | RR above 2 s (or above 1.8 × median) with no P wave in the gap |
| PAC | Premature atrial contraction | S beat outside SVT/AF |
| PVC | Premature ventricular contraction | isolated V beat |
| BIGEMINY | Ventricular bigeminy | N V repeated at least 3 times |
| TRIGEMINY | Ventricular trigeminy | N N V repeated at least 3 times |
| VT | Ventricular tachycardia | 3 or more consecutive V beats above 100 bpm |

Synthetic validation covers all 13 classes with 2 random seeds each (`test_arrhythmia_classifier`). Every case finds its expected class, and none of the other sustained or serious findings appear. This is only a self-consistency check on idealised signals. No real annotated database such as MIT-BIH has been tested yet.

**Known limits:**
- One lead only, so there is no axis or bundle-branch information.
- P-wave detection fails easily on a noisy wrist signal. When it fails, rhythms fall back to "Unclassified" rather than guessing.
- Atrial flutter, Mobitz I vs II, junctional rhythm and long QT are not covered.

## Result on the real recording (ECG_0007, 40–90 s)

![ECG_0007 analysis](algorithms/ecg_0007_analysis.png)

- **QRS detection:** 70 beats, inverted polarity, mean HR 78 bpm.
- **Signal quality:** every window is rated *bad*. The baseline sits at 0.27 V instead of 1.65 V (lead-off-like), the same issue described in [results/](results/README.md).
- **Arrhythmia findings:** they come from a noise burst around 38–43 s and are all marked low confidence. The rhythm stays *Unclassified* because P waves cannot be seen at this signal level.
- **What's needed:** a clean recording with good electrode contact before the arrhythmia output means anything.
