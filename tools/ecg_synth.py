"""Synthetic ECG generator with known ground truth, for testing ecg_algorithms / ecg_arrhythmia.

Each beat is a sum of Gaussian P, Q, R, S, T waves (McSharry-style shapes).
Options add mains hum, baseline wander and noise, and rhythm events:
PVCs, PACs, ventricular bigeminy / trigeminy, a VT run, an SVT run, a sinus
pause, a dropped beat (2nd-degree AV block: P wave without QRS), a long PR
(1st-degree AV block) and an AF stretch (irregular RR, no P waves, f-waves).
Output is in volts at the AD8232 output, centred at mid-supply like the module.
"""
from __future__ import annotations

import numpy as np

# (offset s from R, width s, amplitude relative to R); the P wave is added separately
QRST = [(-0.035, 0.010, -0.10), (0.0, 0.012, 1.0), (0.035, 0.010, -0.25), (0.28, 0.045, 0.30)]
P_WAVE = (0.025, 0.12)                                                   # width, amplitude
PVC = [(-0.01, 0.040, -1.2), (0.07, 0.045, 0.45), (0.32, 0.060, 0.35)]   # wide, inverted, no P


def _in(span, tb):
    return span is not None and span[0] <= tb < span[1]


def synthetic_ecg(duration_s: float = 120.0, fs: float = 1000.0, hr_bpm: float = 70.0,
                  r_amp_v: float = 1.0, offset_v: float = 1.65, mains_v: float = 0.05,
                  mains_hz: float = 60.0, wander_v: float = 0.15, noise_v: float = 0.01,
                  rsa: float = 0.04, pr_s: float = 0.16,
                  pvc_times=(), pac_times=(), pause_times=(), dropped_times=(),
                  af_span=None, vt_span=None, vt_bpm: float = 170.0, svt_span=None,
                  svt_bpm: float = 180.0, bigeminy_span=None, trigeminy_span=None,
                  seed: int = 0):
    """Return (t, x, truth). truth = dict(r_idx, kinds, rr); kinds 'N' sinus, 'S' PAC/SVT, 'V' ventricular."""
    rng = np.random.default_rng(seed)
    n = int(duration_s * fs)
    t = np.arange(n) / fs
    rr0 = 60.0 / hr_bpm
    beats = []             # (time, kind, has_p, pr)
    p_only = []            # times of P waves without QRS
    ev = {k: sorted(v) for k, v in dict(pvc=pvc_times, pac=pac_times, pause=pause_times,
                                         drop=dropped_times).items()}
    tb, tri = 0.6, 0

    def due(key, until):
        if ev[key] and ev[key][0] <= until:
            ev[key].pop(0)
            return True
        return False

    while tb < duration_s - 0.6:
        rr = rr0 * (1 + rsa * np.sin(2 * np.pi * 0.25 * tb)) + rng.normal(0, 0.01)
        if _in(vt_span, tb):
            while tb < min(vt_span[1], duration_s - 0.6):
                beats.append((tb, "V", False, 0)); tb += 60.0 / vt_bpm
            tb += rr0 * 0.5
            continue
        if _in(svt_span, tb):
            while tb < min(svt_span[1], duration_s - 0.6):
                beats.append((tb, "S", False, 0)); tb += 60.0 / svt_bpm + rng.normal(0, 0.003)
            tb += rr0 * 0.5
            continue
        if _in(af_span, tb):
            beats.append((tb, "N", False, 0)); tb += rng.uniform(0.45, 1.05)
            continue
        if due("drop", tb + rr):
            beats.append((tb, "N", True, pr_s))
            p_only.append(tb + rr)                 # P on time, QRS dropped
            tb += 2 * rr
            continue
        beats.append((tb, "N", True, pr_s))
        if _in(bigeminy_span, tb) or (_in(trigeminy_span, tb) and tri % 2 == 1):
            beats.append((tb + 0.6 * rr, "V", False, 0)); tb += 2 * rr; tri += 1
            continue
        if _in(trigeminy_span, tb):
            tri += 1
        if due("pvc", tb + 0.6 * rr):
            beats.append((tb + 0.6 * rr, "V", False, 0)); tb += 2 * rr
            continue
        if due("pac", tb + 0.65 * rr):
            tp = tb + 0.65 * rr
            beats.append((tp, "S", True, pr_s)); tb = tp + rr
            continue
        if due("pause", tb + rr):
            rr = 2.6 * rr0
        tb += rr

    x = np.zeros(n)

    def add(c, wid, amp):
        lo, hi = int(max(0, (c - 5 * wid) * fs)), int(min(n, (c + 5 * wid) * fs))
        x[lo:hi] += r_amp_v * amp * np.exp(-0.5 * ((t[lo:hi] - c) / wid) ** 2)

    prev = None
    for tb, kd, has_p, pr in beats:
        qt = np.sqrt(min(1.2, (tb - prev) / 0.857)) if prev is not None else 1.0
        prev = tb
        for off, wid, amp in (PVC if kd == "V" else QRST):
            add(tb + (off * qt if off > 0.1 else off), wid, amp)
        if has_p:
            add(tb - pr, *P_WAVE)
    for tp in p_only:
        add(tp - pr_s, *P_WAVE)
    if af_span:                                    # fibrillatory waves, 4-8 Hz
        m = (t >= af_span[0]) & (t < af_span[1])
        f = 0.04 * r_amp_v * np.sin(2 * np.pi * np.cumsum(rng.uniform(4, 8, n)) / fs)
        x[m] += f[m]
    x += offset_v
    x += mains_v * np.sin(2 * np.pi * mains_hz * t)
    x += wander_v * np.sin(2 * np.pi * 0.3 * t) + 0.5 * wander_v * np.sin(2 * np.pi * 0.07 * t + 1)
    x += rng.normal(0, noise_v, n)
    kinds = np.array([b[1] for b in beats])
    r_idx = np.array([int(round(b[0] * fs)) for b in beats])
    r_idx[kinds == "V"] -= int(0.01 * fs)          # PVC peak is the negative lobe at -10 ms
    return t, x, dict(r_idx=r_idx, kinds=kinds, rr=np.diff(r_idx) / fs)
