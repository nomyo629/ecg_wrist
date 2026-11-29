"""Rule-based arrhythmia classifier for single-lead ECG (PC version, experimental).

Built on ecg_algorithms (QRS detection, beat features). Recognises 12 findings
besides normal sinus rhythm:

  Beat level        PAC (premature atrial), PVC (premature ventricular)
  Ventricular       ventricular bigeminy, ventricular trigeminy, ventricular tachycardia (>= 3 PVCs)
  Rate (sinus)      sinus bradycardia (< 60 bpm), sinus tachycardia (> 100 bpm)
  Supraventricular  atrial fibrillation (irregularly irregular, no P waves),
                    supraventricular tachycardia (> 150 bpm, regular, narrow, no P)
  Pauses / AV       sinus pause (> 2 s, no P in the gap),
                    2nd-degree AV block (P wave in the gap but no QRS),
                    1st-degree AV block (PR > 200 ms)

How it works
  1. Every beat gets features: RR before/after, QRS width, shape correlation with
     the median beat, and a P-wave search 80-400 ms before the R peak.
  2. Beat labels: V = wide or misshapen QRS without P; S = premature (< 85 % of local
     RR) with normal QRS; N = everything else.
  3. Patterns of V beats -> PVC / bigeminy / trigeminy / VT.
  4. A 16-beat sliding window over the non-V beats gives a rhythm label from rate,
     regularity, P-wave presence and PR interval; runs of the same label become episodes.
  5. Long RR intervals are split into sinus pause vs dropped QRS by looking for a P wave.

Single wrist lead, thresholds from textbook criteria, no clinical validation:
this is a learning / screening experiment, NOT a diagnostic device.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal

import ecg_algorithms as ea

NAMES = {
    "NSR": "Normal sinus rhythm",
    "SB": "Sinus bradycardia",
    "ST": "Sinus tachycardia",
    "AF": "Atrial fibrillation (AF-like)",
    "SVT": "Supraventricular tachycardia",
    "AVB1": "1st-degree AV block",
    "AVB2": "2nd-degree AV block (dropped QRS)",
    "PAUSE": "Sinus pause",
    "PAC": "Premature atrial contraction",
    "PVC": "Premature ventricular contraction",
    "BIGEMINY": "Ventricular bigeminy",
    "TRIGEMINY": "Ventricular trigeminy",
    "VT": "Ventricular tachycardia",
    "UNCLASSIFIED": "Unclassified rhythm",
}


@dataclass
class Episode:
    code: str
    t_start: float
    t_end: float
    detail: str

    @property
    def name(self) -> str:
        return NAMES[self.code]


def find_p_waves(cleaned: np.ndarray, r_peaks: np.ndarray, fs: float, polarity: int = 1,
                 min_rel_amp: float = 0.06):
    """P wave per beat: (present bool[], pr_s float[] = P peak to R peak, NaN if absent).

    Searches R-400 ms .. R-80 ms, not earlier than the previous R plus a rate-corrected
    QT-ish margin (Bazett-like 0.35*sqrt(RR), at least 250 ms). A P wave is the most
    prominent local maximum there (prominence > min_rel_amp x R amplitude, width >= 20 ms),
    so the descending tail of a T wave does not count.
    """
    x = polarity * np.asarray(cleaned)
    r = np.asarray(r_peaks, dtype=int)
    present = np.zeros(r.size, bool)
    pr = np.full(r.size, np.nan)
    for k, i in enumerate(r):
        a = i - int(0.40 * fs)
        if k > 0:
            rr_prev = (i - r[k - 1]) / fs
            a = max(a, r[k - 1] + int(max(0.25, 0.35 * np.sqrt(rr_prev)) * fs))
        b = i - int(0.08 * fs)
        a = max(a, 0)
        if b - a < int(0.06 * fs):
            continue
        r_amp = x[i] - np.median(x[max(0, i - int(0.2 * fs)): i + int(0.2 * fs)])
        if r_amp <= 0:
            continue
        pk, prop = signal.find_peaks(x[a:b], prominence=min_rel_amp * r_amp, width=0.020 * fs)
        if pk.size:
            j = pk[int(np.argmax(prop["prominences"]))]
            present[k] = True
            pr[k] = (i - (a + j)) / fs
    return present, pr


def consistent_p(present: np.ndarray, pr: np.ndarray, tol_s: float = 0.03) -> np.ndarray:
    """P waves whose PR is within tol of the median PR of their 16-beat neighbourhood.

    Sinus P waves sit at a constant PR; f-waves or noise picked up in AF land at random
    positions, so this separates real P waves from chance bumps.
    """
    out = np.zeros(present.size, bool)
    for k in range(present.size):
        lo, hi = max(0, k - 8), min(present.size, k + 8)
        ref = pr[lo:hi][present[lo:hi]]
        if present[k] and ref.size >= 3 and abs(pr[k] - np.median(ref)) <= tol_s:
            out[k] = True
    return out


def _gap_has_p(x: np.ndarray, i0: int, i1: int, fs: float, r_amp: float,
               rr_ref: float, pr_ref: float) -> tuple[bool, bool]:
    """Inside a long RR gap: (P wave present, QRS-sized peak present = missed detection).

    A blocked sinus P wave arrives on schedule: about one normal RR after the previous
    beat's P wave, i.e. near i0 + rr_ref (minus PR). Only +-100 ms around that point is
    searched, so random noise elsewhere in the gap is ignored.
    """
    a, b = i0 + int(0.45 * fs), i1 - int(0.28 * fs)
    if b - a < int(0.1 * fs):
        return False, False
    seg = x[a:b] - np.median(x[a:b])
    if np.max(np.abs(seg)) > 0.5 * r_amp:
        return False, True
    expect = i0 + int((rr_ref - pr_ref) * fs) - a
    lo, hi = max(0, expect - int(0.10 * fs)), min(len(seg), expect + int(0.10 * fs))
    if hi - lo < int(0.05 * fs):
        return False, False
    pk, prop = signal.find_peaks(seg, prominence=0.08 * r_amp, width=0.025 * fs)
    sel = (pk >= lo) & (pk < hi)
    return bool(sel.any()), False


def classify_beats(feats: dict, p_present: np.ndarray, rr_med: np.ndarray) -> np.ndarray:
    """Beat labels N / S / V."""
    width = feats["qrs_width_ms"]
    corr = feats["template_corr"]
    w_ref = np.nanmedian(width)
    labels = np.full(width.size, "N", dtype="<U1")
    rr_prev = feats["rr_prev"]
    for k in range(width.size):
        wide = np.isfinite(width[k]) and width[k] > max(1.5 * w_ref, 100.0)
        odd = np.isfinite(corr[k]) and corr[k] < 0.5
        if (wide or odd) and not p_present[k]:
            labels[k] = "V"
        elif k > 0 and np.isfinite(rr_prev[k]) and rr_prev[k] < 0.85 * rr_med[k - 1]:
            labels[k] = "S"
    return labels


def _runs(mask):
    edges = np.flatnonzero(np.diff(np.concatenate(([0], np.asarray(mask, int), [0]))))
    return list(zip(edges[::2], edges[1::2]))


def classify(x: np.ndarray, fs: float, mains: float = 60.0, min_episode_s: float = 6.0,
             window_beats: int = 16) -> dict:
    """Run the full pipeline on raw volts. Returns beats, labels, episodes and a summary."""
    cleaned = ea.clean_ecg(x, fs, mains)
    qrs = ea.pan_tompkins(x, fs, mains, cleaned)
    r = qrs.r_peaks
    out = dict(r_peaks=r, polarity=qrs.polarity, cleaned=cleaned, episodes=[], labels=np.array([]),
               summary={})
    if r.size < 8:
        out["summary"] = {"note": "too few beats"}
        return out
    t = r / fs
    feats = ea.beat_features(cleaned, r, fs)
    rr = np.diff(r) / fs
    k = min(9, rr.size if rr.size % 2 else rr.size - 1)
    rr_med = signal.medfilt(rr, kernel_size=max(3, k))
    p_raw, pr = find_p_waves(cleaned, r, fs, qrs.polarity)
    p_present = consistent_p(p_raw, pr)
    pr = np.where(p_present, pr, np.nan)
    labels = classify_beats(feats, p_present, rr_med)
    episodes: list[Episode] = []

    # --- ventricular patterns ---------------------------------------------------
    used = np.zeros(r.size, bool)
    for a, b in _runs(labels == "V"):
        if b - a >= 3:
            rate = 60.0 / np.median(np.diff(r[a:b]) / fs)
            if rate > 100:
                episodes.append(Episode("VT", t[a], t[b - 1], f"{b - a} consecutive PVCs at {rate:.0f} bpm"))
                used[a:b] = True
    seq = "".join(labels)
    for code, unit in (("BIGEMINY", "NV"), ("TRIGEMINY", "NNV")):
        i = 0
        while i < len(seq):
            j = i
            while seq.startswith(unit, j):
                j += len(unit)
            if (j - i) // len(unit) >= 3 and not used[i:j].any():
                episodes.append(Episode(code, t[i], t[j - 1], f"{(j - i) // len(unit)} cycles of {unit}"))
                used[i:j] = True
                i = j
            else:
                i += 1
    for kk in np.flatnonzero((labels == "V") & ~used):
        episodes.append(Episode("PVC", t[kk], t[kk], f"QRS {feats['qrs_width_ms'][kk]:.0f} ms, "
                                f"shape r={feats['template_corr'][kk]:.2f}"))

    # --- long RR: pause vs dropped QRS --------------------------------------------
    x_pol = qrs.polarity * cleaned
    r_amp = float(np.nanmedian(feats["amplitude"]))
    for j in range(rr.size):
        if rr[j] > 2.0 or rr[j] > 1.8 * rr_med[j]:
            pr_ref = np.nanmedian(pr) if np.isfinite(pr).any() else 0.16
            has_p, missed = _gap_has_p(x_pol, r[j], r[j + 1], fs, r_amp, rr_med[j], pr_ref)
            if missed:
                continue
            code = "AVB2" if has_p else "PAUSE"
            episodes.append(Episode(code, t[j], t[j + 1], f"RR {rr[j] * 1000:.0f} ms"
                                    + (", P wave without QRS" if has_p else "")))

    # --- rhythm windows over supraventricular beats ------------------------------
    sv = labels != "V"
    rhythm = np.full(r.size, "", dtype="<U12")
    half = window_beats // 2
    for c in range(r.size):
        lo, hi = max(0, c - half), min(r.size, c + half)
        idx = np.arange(lo, hi)
        ok = sv[idx[:-1]] & sv[idx[1:]] & (labels[idx[1:]] != "S")
        w_rr = (np.diff(r[idx]) / fs)[ok]
        w_rr = w_rr[(w_rr > 0.25) & (w_rr < 1.8 * np.median(rr))]     # skip pauses
        if w_rr.size < 6 or not sv[c]:
            continue
        hr = 60.0 / np.median(w_rr)
        nrmssd = np.sqrt(np.mean(np.diff(w_rr) ** 2)) / np.mean(w_rr)
        hist, _ = np.histogram(w_rr, bins=8, range=(w_rr.min(), w_rr.max() + 1e-9))
        p_ = hist[hist > 0] / hist.sum()
        ent = -np.sum(p_ * np.log2(p_)) / 3.0
        p_frac = p_present[idx][sv[idx]].mean()
        pr_med = np.nanmedian(pr[idx]) if np.isfinite(pr[idx]).any() else np.nan
        if nrmssd > 0.10 and ent > 0.6 and p_frac < 0.6:
            rhythm[c] = "AF"
        elif hr > 150 and nrmssd < 0.08 and p_frac < 0.4:
            rhythm[c] = "SVT"
        elif p_frac >= 0.6:
            if hr > 100:
                rhythm[c] = "ST"
            elif hr < 60:
                rhythm[c] = "SB"
            elif np.isfinite(pr_med) and pr_med > 0.20:
                rhythm[c] = "AVB1"
            else:
                rhythm[c] = "NSR"
        else:
            rhythm[c] = "UNCLASSIFIED"
    # PR prolongation can coexist with brady/tachy: report AVB1 as its own episode too
    for code in ("NSR", "SB", "ST", "AF", "SVT", "AVB1", "UNCLASSIFIED"):
        for a, b in _runs(rhythm == code):
            if t[b - 1] - t[a] >= min_episode_s:
                sel = np.arange(a, b)
                hr = 60.0 / np.median(np.diff(r[sel]) / fs) if b - a > 1 else float("nan")
                detail = f"HR {hr:.0f} bpm, P waves {p_present[sel].mean():.0%}"
                if np.isfinite(pr[sel]).any():
                    detail += f", PR {np.nanmedian(pr[sel]) * 1000:.0f} ms"
                episodes.append(Episode(code, t[a], t[b - 1], detail))

    # PACs: premature narrow beats outside SVT / AF episodes
    fast = np.isin(rhythm, ["SVT", "AF"])
    for kk in np.flatnonzero((labels == "S") & ~fast):
        episodes.append(Episode("PAC", t[kk], t[kk], f"RR {rr[kk - 1] * 1000:.0f} ms = "
                                f"{rr[kk - 1] / rr_med[kk - 1]:.0%} of local median"))

    episodes.sort(key=lambda e: (e.t_start, e.code))
    summary = {}
    for e in episodes:
        s = summary.setdefault(e.code, dict(name=e.name, count=0, seconds=0.0))
        s["count"] += 1
        s["seconds"] += e.t_end - e.t_start
    out.update(labels=labels, episodes=episodes, summary=summary, p_present=p_present, pr_s=pr,
               rhythm=rhythm, features=feats)
    return out
