"""Tests for ecg_algorithms on synthetic ECG with known ground truth.

Run:  python -m pytest algorithm/test_ecg_algorithms.py -q
  or  python algorithm/test_ecg_algorithms.py
"""
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ecg_algorithms as ea          # noqa: E402
from ecg_synth import synthetic_ecg  # noqa: E402

FS = 1000.0
TOL = int(0.05 * FS)   # 50 ms match window


def match(det, truth, tol=TOL):
    """Return (true positives, false positives, false negatives)."""
    det, truth = np.sort(det), np.sort(truth)
    used = np.zeros(det.size, bool)
    tp = 0
    for r in truth:
        k = np.searchsorted(det, r)
        best = None
        for j in (k - 1, k):
            if 0 <= j < det.size and not used[j] and abs(det[j] - r) <= tol:
                if best is None or abs(det[j] - r) < abs(det[best] - r):
                    best = j
        if best is not None:
            used[best] = True
            tp += 1
    return tp, int((~used).sum()), truth.size - tp


def test_filters_remove_mains_and_wander():
    t, x, _ = synthetic_ecg(30, FS, mains_v=0.3, wander_v=0.5, noise_v=0.0, seed=1)
    y = ea.clean_ecg(x, FS)
    f, p = np.fft.rfftfreq(y.size, 1 / FS), np.abs(np.fft.rfft(y)) ** 2
    near60 = p[(f > 59) & (f < 61)].sum() / p.sum()
    assert near60 < 1e-3
    assert abs(np.mean(y)) < 1e-3


def test_streaming_filter_matches_block_and_float32():
    _, x, _ = synthetic_ecg(10, FS, seed=2)
    sos = ea.design_realtime_sos(FS)
    ref = ea.StreamingFilter(sos).process(x)
    blk = ea.StreamingFilter(sos)
    chunks = np.concatenate([blk.process(c) for c in np.array_split(x, 37)])
    assert np.allclose(ref, chunks, atol=1e-12)
    f32 = ea.StreamingFilter(sos, dtype=np.float32)
    y32 = np.array([f32.process_sample(v) for v in x[:3000]])
    assert np.max(np.abs(y32 - ref[:3000])) < 2e-3      # single precision is enough
    c = ea.sos_to_c(sos, "ecg_rt_sos")
    assert "ECG_RT_SOS_STAGES" in c and c.count("{") == len(sos) + 1


def test_qrs_detection_clean_and_noisy():
    for noise, mains in ((0.01, 0.05), (0.08, 0.4)):
        _, x, tr = synthetic_ecg(120, FS, noise_v=noise, mains_v=mains, seed=3)
        res = ea.pan_tompkins(x, FS)
        tp, fp, fn = match(res.r_peaks, tr["r_idx"])
        se, ppv = tp / (tp + fn), tp / (tp + fp)
        assert se > 0.99 and ppv > 0.99, (noise, se, ppv)
        assert res.polarity == 1


def test_inverted_polarity_is_detected():
    _, x, tr = synthetic_ecg(60, FS, seed=4)
    res = ea.pan_tompkins(3.3 - x, FS)       # swapped electrodes
    tp, fp, fn = match(res.r_peaks, tr["r_idx"])
    assert res.polarity == -1 and fn == 0 and fp == 0


def test_hrv_matches_truth():
    _, x, tr = synthetic_ecg(180, FS, hr_bpm=65, seed=5)
    res = ea.pan_tompkins(x, FS)
    rr, t = ea.rr_intervals(res.r_peaks, FS)
    h = ea.hrv_time(rr)
    ht = ea.hrv_time(tr["rr"])
    assert abs(h["mean_hr_bpm"] - ht["mean_hr_bpm"]) < 0.5
    assert abs(h["sdnn_ms"] - ht["sdnn_ms"]) < 3
    assert abs(h["rmssd_ms"] - ht["rmssd_ms"]) < 3
    fd = ea.hrv_frequency(rr, t)
    assert fd["reliable"] and fd["hf_ms2"] > fd["lf_ms2"]    # 0.25 Hz RSA -> HF band


def test_quality_flags_bad_segments():
    _, x, _ = synthetic_ecg(60, FS, noise_v=0.005, seed=6)
    x[20000:30000] = 0.4 + 0.3 * np.sin(2 * np.pi * 60 * np.arange(10000) / FS)  # lead off + hum
    q = ea.signal_quality(x, FS, vref=3.3)
    labels = {round(w.t_start): w.label for w in q}
    assert labels[0] == "good" and labels[50] == "good"
    assert labels[20] == "bad" and labels[25] == "bad"


def test_anomaly_detector():
    pvc = [20.0, 45.0, 70.0]
    _, x, tr = synthetic_ecg(120, FS, pvc_times=pvc, pause_times=[95.0], seed=7)
    res = ea.pan_tompkins(x, FS)
    cleaned = ea.clean_ecg(x, FS)
    anomalies, feats = ea.detect_anomalies(cleaned, res.r_peaks, FS)
    pv_true = tr["r_idx"][tr["kinds"] == "V"] / FS
    prem = [a for a in anomalies if a.kind == "premature_beat"]
    morph = [a for a in anomalies if a.kind == "morphology_outlier"]
    pauses = [a for a in anomalies if a.kind == "pause"]
    for tv in pv_true:
        assert any(abs(a.t_end - tv) < 0.1 for a in prem), tv
        assert any(abs(a.t_start + 0.2 - tv) < 0.1 for a in morph), tv
    assert len(prem) == len(pv_true)
    assert len(pauses) == 1 and 94 < pauses[0].t_end < 98
    # normal rhythm without events -> nothing flagged
    _, x2, _ = synthetic_ecg(120, FS, seed=8)
    r2 = ea.pan_tompkins(x2, FS).r_peaks
    a2, _ = ea.detect_anomalies(ea.clean_ecg(x2, FS), r2, FS)
    assert a2 == [], a2


def test_af_like_and_tachycardia():
    _, x, _ = synthetic_ecg(150, FS, hr_bpm=70, af_span=(40, 110), seed=9)
    res = ea.pan_tompkins(x, FS)
    a, _ = ea.detect_anomalies(ea.clean_ecg(x, FS), res.r_peaks, FS)
    irr = [e for e in a if e.kind == "irregular_rhythm"]
    assert irr and irr[0].t_start < 60 and irr[-1].t_end > 90
    _, x, _ = synthetic_ecg(60, FS, hr_bpm=125, seed=10)
    res = ea.pan_tompkins(x, FS)
    a, _ = ea.detect_anomalies(ea.clean_ecg(x, FS), res.r_peaks, FS)
    assert any(e.kind == "tachycardia" for e in a)


ARRHYTHMIA_CASES = {
    # case: (synthetic_ecg kwargs, expected code)
    "normal": (dict(duration_s=60), "NSR"),
    "brady": (dict(duration_s=60, hr_bpm=48), "SB"),
    "tachy": (dict(duration_s=60, hr_bpm=115), "ST"),
    "af": (dict(duration_s=90, af_span=(20, 80)), "AF"),
    "svt": (dict(duration_s=60, svt_span=(20, 45)), "SVT"),
    "avb1": (dict(duration_s=60, pr_s=0.28), "AVB1"),
    "avb2": (dict(duration_s=60, dropped_times=[30]), "AVB2"),
    "pause": (dict(duration_s=60, pause_times=[30]), "PAUSE"),
    "pac": (dict(duration_s=60, pac_times=[20, 40]), "PAC"),
    "pvc": (dict(duration_s=60, pvc_times=[20, 40]), "PVC"),
    "bigeminy": (dict(duration_s=60, bigeminy_span=(20, 35)), "BIGEMINY"),
    "trigeminy": (dict(duration_s=60, trigeminy_span=(20, 40)), "TRIGEMINY"),
    "vt": (dict(duration_s=60, vt_span=(30, 34)), "VT"),
}
SERIOUS = {"AF", "SVT", "VT", "AVB1", "AVB2", "PAUSE", "BIGEMINY", "TRIGEMINY", "SB", "ST"}


def test_arrhythmia_classifier():
    import ecg_arrhythmia as ar
    for seed in (11, 12):
        for case, (kw, code) in ARRHYTHMIA_CASES.items():
            _, x, _ = synthetic_ecg(fs=FS, seed=seed, **kw)
            summ = ar.classify(x, FS)["summary"]
            assert code in summ, (case, seed, summ)
            wrong = (SERIOUS - {code}) & set(summ)
            assert not wrong, (case, seed, wrong)


if __name__ == "__main__":
    fails = 0
    for name, fn in list(globals().items()):
        if name.startswith("test_") and callable(fn):
            try:
                fn(); print(f"PASS {name}")
            except AssertionError as e:
                fails += 1; print(f"FAIL {name}: {e!r}")
    sys.exit(1 if fails else 0)
