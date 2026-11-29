"""ECG signal-processing algorithms for ECG_Wrist recordings (PC version).

Five building blocks, all working on a 1-D numpy array of volts and the
sample rate fs:

1. Filters        notch_mains(), bandpass(), clean_ecg()           (offline, zero phase)
                  StreamingFilter, design_realtime_sos(), sos_to_c()  (causal, sample-by-sample,
                  the same maths the firmware would run; exports C coefficient tables)
2. QRS detection  pan_tompkins()   Pan & Tompkins (1985) with adaptive thresholds,
                  search-back for missed beats and T-wave rejection
3. Heart rate/HRV rr_intervals(), clean_nn(), hrv_time(), hrv_frequency(), heart_rate_series()
4. Signal quality signal_quality()  per-window flags (lead-off baseline, clipping, flat line,
                  mains share, high-frequency noise, kurtosis, beat template match)
5. Anomalies      detect_anomalies()  premature beats, pauses, brady/tachycardia, irregular
                  rhythm (AF-like), beat-shape outliers (robust z-score)

Only numpy and scipy are needed. Not a medical device; for experimentation only.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy import signal, stats

# ---------------------------------------------------------------------------
# 1. Filters
# ---------------------------------------------------------------------------


def mains_harmonics(fs: float, mains: float = 60.0, max_harmonic: int = 4) -> list[float]:
    """Mains frequency and harmonics below Nyquist (60, 120, 180, 240 Hz at 1 kSPS)."""
    return [mains * k for k in range(1, max_harmonic + 1) if mains * k < 0.45 * fs]


def notch_mains(x: np.ndarray, fs: float, mains: float = 60.0, q: float = 30.0,
                max_harmonic: int = 4) -> np.ndarray:
    """Zero-phase IIR notch at the mains frequency and its harmonics."""
    y = np.asarray(x, dtype=float)
    for f0 in mains_harmonics(fs, mains, max_harmonic):
        b, a = signal.iirnotch(f0, q, fs)
        y = signal.filtfilt(b, a, y)
    return y


def bandpass(x: np.ndarray, fs: float, lo: float = 0.5, hi: float = 40.0, order: int = 3) -> np.ndarray:
    """Zero-phase Butterworth band-pass (default 0.5-40 Hz, the AD8232 module's band)."""
    sos = signal.butter(order, [lo, hi], btype="band", fs=fs, output="sos")
    return signal.sosfiltfilt(sos, np.asarray(x, dtype=float))


def clean_ecg(x: np.ndarray, fs: float, mains: float = 60.0, lo: float = 0.5, hi: float = 40.0) -> np.ndarray:
    """Standard offline cleaning: mains notches, then band-pass. Output has zero mean."""
    return bandpass(notch_mains(x, fs, mains), fs, lo, hi)


def design_realtime_sos(fs: float, mains: float = 60.0, lo: float = 0.5, hi: float = 40.0,
                        order: int = 2, q: float = 30.0) -> np.ndarray:
    """Causal filter chain for on-line use: band-pass + mains notches, as second-order sections.

    A 40 Hz low-pass already attenuates 120 Hz and above strongly, so only the
    fundamental gets a notch; a 2nd-order band-pass keeps the phase distortion small.
    """
    sos = [signal.butter(order, [lo, hi], btype="band", fs=fs, output="sos")]
    for f0 in mains_harmonics(fs, mains, 1):
        b, a = signal.iirnotch(f0, q, fs)
        sos.append(signal.tf2sos(b, a))
    return np.vstack(sos)


class StreamingFilter:
    """Sample-by-sample (or block-by-block) causal SOS filter with persistent state.

    Uses the transposed direct form II biquad, exactly what a Cortex-M4 would
    run per DRDY interrupt. `dtype=np.float32` mimics single-precision firmware.
    """

    def __init__(self, sos: np.ndarray, dtype=np.float64):
        self.sos = np.asarray(sos, dtype=dtype)
        self.dtype = dtype
        self.z = np.zeros((len(self.sos), 2), dtype=dtype)
        self._primed = False

    def reset(self, first_value: float | None = None) -> None:
        """Clear the state; with first_value, start in steady state for that DC level."""
        if first_value is None:
            self.z[:] = 0
            self._primed = False
        else:
            zi = signal.sosfilt_zi(self.sos.astype(np.float64)) * first_value
            self.z = zi.astype(self.dtype)
            self._primed = True

    def process_sample(self, x: float) -> float:
        if not self._primed:
            self.reset(x)
        v = self.dtype(x)
        for k, (b0, b1, b2, _a0, a1, a2) in enumerate(self.sos):
            z0, z1 = self.z[k]
            y = b0 * v + z0
            self.z[k, 0] = b1 * v - a1 * y + z1
            self.z[k, 1] = b2 * v - a2 * y
            v = y
        return float(v)

    def process(self, block: np.ndarray) -> np.ndarray:
        """Filter a block; state carries over to the next call (fast path via scipy)."""
        block = np.asarray(block, dtype=np.float64)
        if block.size == 0:
            return block
        if not self._primed:
            self.reset(block[0])
        if self.dtype == np.float64:
            y, self.z = signal.sosfilt(self.sos, block, zi=self.z)
            return y
        return np.array([self.process_sample(v) for v in block])


def sos_to_c(sos: np.ndarray, name: str = "ecg_sos", comment: str = "") -> str:
    """Render SOS coefficients as a C table: {b0, b1, b2, a1, a2} per stage (a0 = 1)."""
    lines = []
    if comment:
        lines.append(f"/* {comment} */")
    lines.append(f"#define {name.upper()}_STAGES {len(sos)}")
    lines.append(f"static const float {name}[{name.upper()}_STAGES][5] = {{")
    for b0, b1, b2, _a0, a1, a2 in sos:
        lines.append("    {" + ", ".join(f"{c: .9e}f" for c in (b0, b1, b2, a1, a2)) + "},")
    lines.append("};")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 2. QRS detection (Pan-Tompkins)
# ---------------------------------------------------------------------------


@dataclass
class QRSResult:
    r_peaks: np.ndarray            # sample indices of R peaks (on the cleaned ECG)
    polarity: int                  # +1 upright QRS, -1 inverted (e.g. swapped electrodes)
    mwi: np.ndarray                # moving-window-integrated signal
    searchback: np.ndarray         # indices (into r_peaks) found by search-back
    t_wave_rejected: int           # candidates rejected as T waves
    thresholds: list = field(default_factory=list)   # (sample, THR1) history for plotting


def _pt_stages(x: np.ndarray, fs: float):
    """Pan-Tompkins front end: 5-15 Hz band-pass, derivative, square, 150 ms integration."""
    sos = signal.butter(2, [5.0, 15.0], btype="band", fs=fs, output="sos")
    bp = signal.sosfiltfilt(sos, x)
    # centred 5-point derivative: (x[n+2] + 2x[n+1] - 2x[n-1] - x[n-2]) / 8 * fs
    der = np.convolve(bp, np.array([1, 2, 0, -2, -1]) * fs / 8.0, mode="same")
    sq = der * der
    win = max(1, int(round(0.150 * fs)))
    mwi = np.convolve(sq, np.ones(win) / win, mode="same")
    return bp, der, mwi


def pan_tompkins(x: np.ndarray, fs: float, mains: float = 60.0, cleaned: np.ndarray | None = None) -> QRSResult:
    """Detect R peaks.

    x        raw signal in volts (any DC offset)
    cleaned  optional output of clean_ecg(); computed if omitted. R peaks are
             placed on this signal, choosing the dominant QRS polarity.
    """
    x = np.asarray(x, dtype=float)
    if cleaned is None:
        cleaned = clean_ecg(x, fs, mains)
    bp, der, mwi = _pt_stages(notch_mains(x - np.mean(x), fs, mains), fs)

    refractory = int(0.200 * fs)
    t_wave_win = int(0.360 * fs)
    half_qrs = int(0.075 * fs)
    cand, _ = signal.find_peaks(mwi, distance=refractory)
    if cand.size == 0:
        return QRSResult(np.array([], int), 1, mwi, np.array([], int), 0)

    # learning phase: first 2 s
    learn = mwi[: int(2 * fs)]
    spki = 0.25 * np.max(learn)
    npki = 0.5 * np.mean(learn)
    thr1 = npki + 0.25 * (spki - npki)

    qrs: list[int] = []
    qrs_slope: list[float] = []
    sb_flags: list[bool] = []
    rr_all: list[float] = []
    rr_regular: list[float] = []
    since_last: list[int] = []      # candidates below threshold since last QRS (for search-back)
    t_rej = 0
    thr_hist = []

    def slope_at(i: int) -> float:
        lo, hi = max(0, i - half_qrs), min(len(der), i + half_qrs)
        return float(np.max(np.abs(der[lo:hi])))

    def accept(i: int, value: float, searchback: bool) -> None:
        nonlocal spki
        if searchback:
            spki = 0.25 * value + 0.75 * spki
        else:
            spki = 0.125 * value + 0.875 * spki
        if qrs:
            rr = (i - qrs[-1]) / fs
            rr_all.append(rr)
            avg2 = np.mean(rr_regular[-8:]) if rr_regular else rr
            if 0.92 * avg2 <= rr <= 1.16 * avg2 or not rr_regular:
                rr_regular.append(rr)
        qrs.append(i)
        qrs_slope.append(slope_at(i))
        sb_flags.append(searchback)
        since_last.clear()

    for p in cand:
        v = mwi[p]
        # search-back: a beat was probably missed
        if qrs and len(rr_all) >= 1:
            avg2 = np.mean(rr_regular[-8:]) if rr_regular else np.mean(rr_all[-8:])
            if (p - qrs[-1]) / fs > 1.66 * avg2 and since_last:
                thr2 = 0.5 * thr1
                best = max(since_last, key=lambda j: mwi[j])
                if mwi[best] > thr2 and best - qrs[-1] > refractory:
                    accept(best, mwi[best], True)
        if v > thr1:
            if qrs and p - qrs[-1] < t_wave_win and slope_at(p) < 0.5 * qrs_slope[-1]:
                t_rej += 1                       # T wave, treat as noise
                npki = 0.125 * v + 0.875 * npki
                since_last.append(p)
            else:
                accept(p, v, False)
        else:
            npki = 0.125 * v + 0.875 * npki
            since_last.append(p)
        thr1 = npki + 0.25 * (spki - npki)
        # irregular rhythm: lower the threshold (Pan-Tompkins, section III)
        if rr_all and rr_regular and not (0.92 * np.mean(rr_regular[-8:]) <= rr_all[-1] <= 1.16 * np.mean(rr_regular[-8:])):
            thr1 *= 0.5
        thr_hist.append((int(p), float(thr1)))

    qrs_arr = np.array(qrs, dtype=int)
    order = np.argsort(qrs_arr)
    qrs_arr = qrs_arr[order]
    sb_idx = np.flatnonzero(np.array(sb_flags, dtype=bool)[order])

    # place R peaks on the cleaned ECG, using the dominant polarity
    win = int(0.100 * fs)
    pos_amp, neg_amp = [], []
    for i in qrs_arr:
        seg = cleaned[max(0, i - win): i + win]
        pos_amp.append(seg.max())
        neg_amp.append(-seg.min())
    polarity = 1 if np.median(pos_amp) >= np.median(neg_amp) else -1
    r = []
    for i in qrs_arr:
        lo = max(0, i - win)
        seg = cleaned[lo: i + win]
        jp = int(np.argmax(polarity * seg))
        ja = int(np.argmax(np.abs(seg)))
        # an opposite-polarity beat (e.g. PVC) is marked at its own dominant deflection
        r.append(lo + (ja if abs(seg[ja]) > 1.5 * abs(seg[jp]) else jp))
    r = np.array(r, dtype=int)
    # merge duplicates that collapsed onto the same peak
    keep = np.concatenate(([True], np.diff(r) > refractory)) if r.size else np.array([], bool)
    sb_keep = np.isin(np.arange(r.size), sb_idx) & keep
    r = r[keep]
    sb_idx = np.flatnonzero(sb_keep[keep])
    return QRSResult(r, polarity, mwi, sb_idx, t_rej, thr_hist)


# ---------------------------------------------------------------------------
# 3. Heart rate and HRV
# ---------------------------------------------------------------------------


def rr_intervals(r_peaks: np.ndarray, fs: float) -> tuple[np.ndarray, np.ndarray]:
    """RR intervals in seconds and the time (s) of the beat that ends each interval."""
    r = np.asarray(r_peaks)
    return np.diff(r) / fs, r[1:] / fs


def clean_nn(rr: np.ndarray, lo: float = 0.3, hi: float = 2.0, max_dev: float = 0.2,
             window: int = 5) -> np.ndarray:
    """Boolean mask of normal-to-normal intervals.

    Rejects physiologically impossible intervals (outside lo..hi s, i.e. 30-200 bpm)
    and intervals differing more than max_dev (20 %) from the local median
    (missed / extra beats, ectopics).
    """
    rr = np.asarray(rr, dtype=float)
    ok = (rr >= lo) & (rr <= hi)
    if rr.size >= 3:
        med = signal.medfilt(np.where(ok, rr, np.median(rr[ok]) if ok.any() else 1.0),
                             kernel_size=min(window, rr.size - (1 - rr.size % 2)) | 1)
        ok &= np.abs(rr - med) <= max_dev * med
    return ok


def hrv_time(rr: np.ndarray, nn_mask: np.ndarray | None = None) -> dict:
    """Time-domain HRV (Task Force 1996). Successive differences only between adjacent NN intervals."""
    rr = np.asarray(rr, dtype=float)
    if nn_mask is None:
        nn_mask = clean_nn(rr)
    nn = rr[nn_mask]
    out = dict(n_beats=int(rr.size + 1), n_nn=int(nn.size), nn_fraction=float(nn.size / rr.size) if rr.size else 0.0)
    if nn.size < 2:
        return out
    pair = nn_mask[1:] & nn_mask[:-1]
    sd = np.diff(rr)[pair]
    out.update(
        mean_hr_bpm=float(60.0 / nn.mean()),
        median_hr_bpm=float(60.0 / np.median(nn)),
        min_hr_bpm=float(60.0 / nn.max()),
        max_hr_bpm=float(60.0 / nn.min()),
        mean_nn_ms=float(nn.mean() * 1000),
        sdnn_ms=float(nn.std(ddof=1) * 1000),
        rmssd_ms=float(np.sqrt(np.mean(sd ** 2)) * 1000) if sd.size else float("nan"),
        sdsd_ms=float(sd.std(ddof=1) * 1000) if sd.size > 1 else float("nan"),
        pnn50_pct=float(np.mean(np.abs(sd) > 0.050) * 100) if sd.size else float("nan"),
    )
    return out


def hrv_frequency(rr: np.ndarray, t_rr: np.ndarray, nn_mask: np.ndarray | None = None,
                  resample_hz: float = 4.0) -> dict:
    """Frequency-domain HRV: NN series resampled at 4 Hz (cubic), detrended, Welch PSD.

    VLF < 0.04 Hz, LF 0.04-0.15 Hz, HF 0.15-0.4 Hz, powers in ms^2.
    Needs about 2 minutes for a meaningful LF value; `reliable` says so.
    """
    from scipy.interpolate import CubicSpline

    rr = np.asarray(rr, dtype=float)
    if nn_mask is None:
        nn_mask = clean_nn(rr)
    t, nn = np.asarray(t_rr)[nn_mask], rr[nn_mask] * 1000.0
    if nn.size < 10:
        return dict(reliable=False, note="too few NN intervals")
    duration = t[-1] - t[0]
    tg = np.arange(t[0], t[-1], 1.0 / resample_hz)
    y = signal.detrend(CubicSpline(t, nn)(tg))
    nper = min(len(y), int(resample_hz * 256))
    f, p = signal.welch(y, fs=resample_hz, nperseg=nper, detrend="linear")

    def band(a, b):
        m = (f >= a) & (f < b)
        return float(np.trapezoid(p[m], f[m])) if m.any() else 0.0

    vlf, lf, hf = band(0.003, 0.04), band(0.04, 0.15), band(0.15, 0.40)
    return dict(
        reliable=bool(duration >= 120.0),
        duration_s=float(duration),
        vlf_ms2=vlf, lf_ms2=lf, hf_ms2=hf,
        lf_hf=float(lf / hf) if hf > 0 else float("nan"),
        lf_nu=float(100 * lf / (lf + hf)) if lf + hf > 0 else float("nan"),
        hf_nu=float(100 * hf / (lf + hf)) if lf + hf > 0 else float("nan"),
        psd_f=f, psd=p,
    )


def heart_rate_series(r_peaks: np.ndarray, fs: float, nn_mask: np.ndarray | None = None):
    """Instantaneous heart rate (bpm) per NN interval: (time_s, bpm)."""
    rr, t = rr_intervals(r_peaks, fs)
    if nn_mask is None:
        nn_mask = clean_nn(rr)
    return t[nn_mask], 60.0 / rr[nn_mask]


# ---------------------------------------------------------------------------
# 4. Signal quality
# ---------------------------------------------------------------------------


@dataclass
class QualityWindow:
    t_start: float
    t_end: float
    label: str                     # "good" | "fair" | "bad"
    reasons: list
    metrics: dict


def beat_template(cleaned: np.ndarray, r_peaks: np.ndarray, fs: float,
                  pre: float = 0.25, post: float = 0.40) -> tuple[np.ndarray, np.ndarray]:
    """Median beat template and the Pearson correlation of every beat with it (NaN at edges)."""
    a, b = int(pre * fs), int(post * fs)
    idx = [i for i in r_peaks if i - a >= 0 and i + b <= len(cleaned)]
    corr = np.full(len(r_peaks), np.nan)
    if len(idx) < 3:
        return np.array([]), corr
    beats = np.array([cleaned[i - a: i + b] for i in idx])
    tmpl = np.median(beats, axis=0)
    pos = {int(i): k for k, i in enumerate(r_peaks)}
    for beat, i in zip(beats, idx):
        corr[pos[int(i)]] = np.corrcoef(beat, tmpl)[0, 1]
    return tmpl, corr


def signal_quality(x: np.ndarray, fs: float, vref: float = 3.3, r_peaks: np.ndarray | None = None,
                   cleaned: np.ndarray | None = None, mains: float = 60.0, window_s: float = 5.0,
                   mid_tolerance_v: float = 0.6) -> list[QualityWindow]:
    """Rate each window as good / fair / bad and say why.

    Checks per window (raw signal x in volts, ADC full scale 0..vref):
      clipping     samples within 1 % of the rails        -> bad
      flat         cleaned signal std < 10 uV             -> bad (no signal / disconnected)
      lead_off     mean far from vref/2 (AD8232 sits at mid-supply when connected;
                   with DC lead-off an open input drives it towards a rail)  -> bad
      mains        share of 60 Hz (+harmonics) in raw AC power > 50 % -> fair, > 90 % -> bad
      hf_noise     power 45 Hz..Nyquist (mains removed) / 0.5-40 Hz power > 0.3 -> fair
      kurtosis     cleaned ECG is peaky (QRS); < 4 suggests noise dominated  -> fair
      beats        no beat, or mean template correlation < 0.8 -> fair (< 0.5 -> bad)
    """
    x = np.asarray(x, dtype=float)
    if cleaned is None:
        cleaned = clean_ecg(x, fs, mains)
    if r_peaks is None:
        r_peaks = pan_tompkins(x, fs, mains, cleaned).r_peaks
    _, corr = beat_template(cleaned, r_peaks, fs)
    notched = notch_mains(x - x.mean(), fs, mains)
    n = int(window_s * fs)
    harmonics = mains_harmonics(fs, mains, 8)
    out = []
    for s in range(0, len(x) - n // 2, n):
        e = min(len(x), s + n)
        w, c = x[s:e], cleaned[s:e]
        reasons, label = [], "good"

        def worse(new):
            nonlocal label
            order = {"good": 0, "fair": 1, "bad": 2}
            if order[new] > order[label]:
                label = new

        m = {}
        m["mean_v"] = float(w.mean())
        m["clip_frac"] = float(np.mean((w < 0.01 * vref) | (w > 0.99 * vref)))
        m["ac_std_mv"] = float(c.std() * 1000)
        f, p = signal.periodogram(w - w.mean(), fs)
        total = p[f > 0.5].sum() or 1e-30
        mains_p = sum(p[(f > h - 1.0) & (f < h + 1.0)].sum() for h in harmonics)
        m["mains_frac"] = float(mains_p / total)
        fn, pn = signal.periodogram(notched[s:e], fs)
        sig = pn[(fn >= 0.5) & (fn <= 40)].sum() or 1e-30
        m["hf_ratio"] = float(pn[fn >= 45].sum() / sig)
        m["kurtosis"] = float(stats.kurtosis(c, fisher=False))
        in_w = (r_peaks >= s) & (r_peaks < e)
        m["beats"] = int(in_w.sum())
        cw = corr[in_w]
        m["template_corr"] = float(np.nanmean(cw)) if np.isfinite(cw).any() else float("nan")

        if m["clip_frac"] > 0.01:
            reasons.append(f"clipping {m['clip_frac']:.0%}"); worse("bad")
        if m["ac_std_mv"] < 0.01:
            reasons.append("flat signal"); worse("bad")
        if abs(m["mean_v"] - vref / 2) > mid_tolerance_v:
            reasons.append(f"baseline {m['mean_v']:.2f} V, expected ~{vref / 2:.2f} V (lead off?)"); worse("bad")
        if m["mains_frac"] > 0.9:
            reasons.append(f"mains {m['mains_frac']:.0%}"); worse("bad")
        elif m["mains_frac"] > 0.5:
            reasons.append(f"mains {m['mains_frac']:.0%}"); worse("fair")
        if m["hf_ratio"] > 0.3:
            reasons.append(f"HF noise ratio {m['hf_ratio']:.2f}"); worse("fair")
        if m["kurtosis"] < 4:
            reasons.append(f"low kurtosis {m['kurtosis']:.1f}"); worse("fair")
        if m["beats"] == 0:
            reasons.append("no beats"); worse("fair")
        elif np.isfinite(m["template_corr"]):
            if m["template_corr"] < 0.5:
                reasons.append(f"beat shape r={m['template_corr']:.2f}"); worse("bad")
            elif m["template_corr"] < 0.8:
                reasons.append(f"beat shape r={m['template_corr']:.2f}"); worse("fair")
        out.append(QualityWindow(s / fs, e / fs, label, reasons, m))
    return out


# ---------------------------------------------------------------------------
# 5. Anomaly detection
# ---------------------------------------------------------------------------


@dataclass
class Anomaly:
    kind: str          # premature_beat | pause | bradycardia | tachycardia | irregular_rhythm |
                       # morphology_outlier | missed_or_extra_beat
    t_start: float     # seconds
    t_end: float
    beat_index: int    # index into r_peaks (-1 for episodes)
    detail: str


def beat_features(cleaned: np.ndarray, r_peaks: np.ndarray, fs: float) -> dict:
    """Per-beat features: RR before/after (s), R amplitude, QRS width (ms), template correlation."""
    r = np.asarray(r_peaks, dtype=int)
    n = r.size
    rr = np.diff(r) / fs
    rr_prev = np.concatenate(([np.nan], rr))
    rr_next = np.concatenate((rr, [np.nan]))
    _, corr = beat_template(cleaned, r, fs)
    amp = np.full(n, np.nan)
    width = np.full(n, np.nan)
    w = int(0.12 * fs)
    base_w = int(0.20 * fs)
    for k, i in enumerate(r):
        lo, hi = max(0, i - w), min(len(cleaned), i + w)
        base = np.median(cleaned[max(0, i - base_w): min(len(cleaned), i + base_w)])
        seg = cleaned[lo:hi] - base
        amp[k] = abs(seg[i - lo])
        if amp[k] == 0:
            continue
        above = np.abs(seg) > 0.3 * amp[k]
        a = b = i - lo
        # walk out from the R peak while the signal stays large (R plus adjacent Q/S lobes,
        # tolerating short zero crossings of up to 10 ms)
        gap = int(0.010 * fs)
        while a > 0 and above[max(0, a - gap): a].any():
            a -= 1
        while b < len(seg) - 1 and above[b + 1: b + 1 + gap].any():
            b += 1
        width[k] = (b - a + 1) / fs * 1000
    return dict(rr_prev=rr_prev, rr_next=rr_next, amplitude=amp, qrs_width_ms=width, template_corr=corr)


def _robust_z(v: np.ndarray) -> np.ndarray:
    med = np.nanmedian(v)
    mad = np.nanmedian(np.abs(v - med)) * 1.4826
    if not np.isfinite(mad) or mad == 0:
        mad = np.nanstd(v) or 1.0
    return (v - med) / mad


def _runs(mask: np.ndarray):
    edges = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(int), [0]))))
    return zip(edges[::2], edges[1::2])


def detect_anomalies(cleaned: np.ndarray, r_peaks: np.ndarray, fs: float,
                     brady_bpm: float = 50.0, tachy_bpm: float = 100.0, episode_s: float = 10.0,
                     premature_ratio: float = 0.80, pause_s: float = 2.0, z_thresh: float = 4.0,
                     irregular_window: int = 30) -> tuple[list[Anomaly], dict]:
    """Find rhythm and beat-shape anomalies.

    Rule-based rhythm checks (thresholds follow common Holter conventions):
      premature_beat     RR < 80 % of the local median RR (compensatory pause noted)
                         -> PAC/PVC candidate
      pause              RR > 2 s, or > 1.8x local median
      missed_or_extra    RR ~ 2x median (likely missed detection) or two short RRs summing
                         to ~1 median (likely extra detection); reported separately so
                         detector errors are not mistaken for arrhythmia
      bradycardia / tachycardia   median HR < 50 / > 100 bpm sustained for >= 10 s
      irregular_rhythm   sliding window of 30 RR: normalised RMSSD > 0.10 and normalised
                         Shannon entropy of the RR histogram > 0.7 -> AF-like candidate
    Statistical shape check:
      morphology_outlier robust z-score (median / MAD) of QRS width, amplitude or template
                         correlation beyond z_thresh -> beat differs from the rest
                         (wide QRS = PVC candidate, or artefact)

    Returns the anomaly list and the per-beat feature table. Screening aid only, not a diagnosis.
    """
    r = np.asarray(r_peaks, dtype=int)
    feats = beat_features(cleaned, r, fs)
    out: list[Anomaly] = []
    if r.size < 5:
        return out, feats
    t = r / fs
    rr = np.diff(r) / fs
    k = min(9, rr.size if rr.size % 2 else rr.size - 1)
    med = signal.medfilt(rr, kernel_size=max(3, k))

    j = 0
    while j < rr.size:                       # interval j lies between beats j and j+1
        m = med[j]
        if rr[j] > pause_s or rr[j] > 1.8 * m:
            if rr[j] <= 2.2 * m and rr[j] <= pause_s:
                out.append(Anomaly("missed_or_extra_beat", t[j], t[j + 1], j + 1,
                                   f"RR {rr[j]*1000:.0f} ms ~ 2x median {m*1000:.0f} ms (missed detection?)"))
            else:
                out.append(Anomaly("pause", t[j], t[j + 1], j + 1,
                                   f"RR {rr[j]*1000:.0f} ms (median {m*1000:.0f} ms)"))
        elif rr[j] < premature_ratio * m:
            if j + 1 < rr.size and abs(rr[j] + rr[j + 1] - m) < 0.15 * m:
                out.append(Anomaly("missed_or_extra_beat", t[j], t[j + 2], j + 1,
                                   f"RR {rr[j]*1000:.0f}+{rr[j+1]*1000:.0f} ms ~ 1 median (extra detection?)"))
                j += 2
                continue
            comp = j + 1 < rr.size and rr[j + 1] > 1.05 * m
            out.append(Anomaly("premature_beat", t[j], t[j + 1], j + 1,
                               f"RR {rr[j]*1000:.0f} ms = {rr[j]/m:.0%} of median"
                               + (", compensatory pause" if comp else "")))
        j += 1

    hr = 60.0 / rr
    hr_med = signal.medfilt(hr, kernel_size=max(3, k))
    for kind, cond in (("bradycardia", hr_med < brady_bpm), ("tachycardia", hr_med > tachy_bpm)):
        for a, b in _runs(cond):
            t0, t1 = t[a], t[b]
            if t1 - t0 >= episode_s:
                out.append(Anomaly(kind, t0, t1, -1, f"median HR {np.median(hr[a:b]):.0f} bpm for {t1 - t0:.0f} s"))

    if rr.size >= irregular_window:
        flags = np.zeros(rr.size, bool)
        for s in range(rr.size - irregular_window + 1):
            w = rr[s: s + irregular_window]
            nrmssd = np.sqrt(np.mean(np.diff(w) ** 2)) / np.mean(w)
            hist, _ = np.histogram(w, bins=16, range=(w.min(), w.max() + 1e-9))
            pr = hist[hist > 0] / hist.sum()
            ent = -np.sum(pr * np.log2(pr)) / 4.0          # 0..1 (log2 16 = 4)
            if nrmssd > 0.10 and ent > 0.7:
                flags[s: s + irregular_window] = True
        for a, b in _runs(flags):
            out.append(Anomaly("irregular_rhythm", t[a], t[b], -1,
                               f"{b - a} RR intervals irregularly irregular (AF-like candidate)"))

    zw = _robust_z(feats["qrs_width_ms"])
    za = _robust_z(feats["amplitude"])
    zc = _robust_z(feats["template_corr"])
    for i in range(r.size):
        why = []
        if np.isfinite(zw[i]) and zw[i] > z_thresh:
            why.append(f"QRS {feats['qrs_width_ms'][i]:.0f} ms wide")
        if np.isfinite(za[i]) and abs(za[i]) > z_thresh:
            why.append(f"amplitude z={za[i]:+.1f}")
        if np.isfinite(zc[i]) and zc[i] < -z_thresh and feats["template_corr"][i] < 0.9:
            why.append(f"shape r={feats['template_corr'][i]:.2f}")
        if why:
            out.append(Anomaly("morphology_outlier", t[i] - 0.2, t[i] + 0.4, i, ", ".join(why)))

    out.sort(key=lambda a: a.t_start)
    return out, feats
