#!/usr/bin/env python3
"""Analyse ECG_Wrist recordings: filtering, QRS detection, HRV, signal quality,
anomalies and arrhythmia classification, with a text report, JSON and a plot.

Usage:
    python algorithm/ecg_analyze.py log/ECG_0007.BIN                    # report to the console
    python algorithm/ecg_analyze.py log/ECG_0007.BIN --plot out.png     # + 4-panel figure
    python algorithm/ecg_analyze.py log/ECG_0007.BIN --json out.json    # + machine-readable result
    python algorithm/ecg_analyze.py --synthetic pvc --plot demo.png     # demo on synthetic ECG
    python algorithm/ecg_analyze.py --export-c                          # real-time filter as C table

Synthetic demo cases: normal brady tachy af svt avb1 avb2 pause pac pvc bigeminy trigeminy vt mixed

Experimental software. It is not a medical device and its output is not a diagnosis.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))     # ecg_bin2csv (BIN reader)
import ecg_algorithms as ea      # noqa: E402
import ecg_arrhythmia as ar      # noqa: E402

DEMOS = {
    "normal": dict(duration_s=60),
    "brady": dict(duration_s=60, hr_bpm=48),
    "tachy": dict(duration_s=60, hr_bpm=115),
    "af": dict(duration_s=90, af_span=(20, 80)),
    "svt": dict(duration_s=60, svt_span=(20, 45)),
    "avb1": dict(duration_s=60, pr_s=0.28),
    "avb2": dict(duration_s=60, dropped_times=[30]),
    "pause": dict(duration_s=60, pause_times=[30]),
    "pac": dict(duration_s=60, pac_times=[20, 40]),
    "pvc": dict(duration_s=60, pvc_times=[20, 40]),
    "bigeminy": dict(duration_s=60, bigeminy_span=(20, 35)),
    "trigeminy": dict(duration_s=60, trigeminy_span=(20, 40)),
    "vt": dict(duration_s=60, vt_span=(30, 34)),
    "mixed": dict(duration_s=120, pvc_times=[15], pac_times=[30], bigeminy_span=(45, 58),
                  vt_span=(70, 73), pause_times=[90], mains_v=0.2, noise_v=0.03),
}


def load(path: str):
    from ecg_bin2csv import read_recording
    info, records = read_recording(path)
    rec = np.asarray(records, dtype=np.uint32)
    code = (rec & 0xFFFFFF).astype(np.int64)
    code[code & 0x800000 > 0] -= 1 << 24
    v = code / float(1 << 23) * info["vref"] / info["gain"]
    return v, info["rate"], info["vref"], Path(path).name, info


def analyse(x: np.ndarray, fs: float, vref: float, mains: float) -> dict:
    res = ar.classify(x, fs, mains)
    r, cleaned = res["r_peaks"], res["cleaned"]
    rr, t_rr = ea.rr_intervals(r, fs)
    nn = ea.clean_nn(rr) if rr.size else np.array([], bool)
    hrv_t = ea.hrv_time(rr, nn) if rr.size >= 2 else {}
    hrv_f = ea.hrv_frequency(rr, t_rr, nn) if rr.size >= 10 else {"reliable": False}
    quality = ea.signal_quality(x, fs, vref, r, cleaned, mains)
    anomalies, _ = ea.detect_anomalies(cleaned, r, fs)
    return dict(res=res, rr=rr, t_rr=t_rr, nn=nn, hrv_time=hrv_t, hrv_freq=hrv_f,
                quality=quality, anomalies=anomalies)


NOISE_REASONS = ("clipping", "flat", "mains", "HF", "low", "beat")   # baseline offset alone is not noise


def noisy(e, quality) -> bool:
    """True if the finding overlaps a window whose quality problems are noise-type."""
    for w in quality:
        if w.t_start <= e.t_end and e.t_start <= w.t_end and any(r.startswith(NOISE_REASONS) for r in w.reasons):
            return True
    return False


def report(name: str, x, fs, a: dict) -> str:
    res, q = a["res"], a["quality"]
    lines = [f"=== {name} ===",
             f"duration {len(x) / fs:.1f} s, {fs:.1f} SPS, mean {np.mean(x):.3f} V",
             f"beats {len(res['r_peaks'])}, QRS polarity {'upright' if res['polarity'] > 0 else 'inverted (electrodes swapped?)'}"]
    h = a["hrv_time"]
    if "mean_hr_bpm" in h:
        lines += ["", "Heart rate / HRV (time domain)",
                  f"  HR mean {h['mean_hr_bpm']:.1f} bpm (min {h['min_hr_bpm']:.0f}, max {h['max_hr_bpm']:.0f}), "
                  f"NN {h['n_nn']}/{h['n_beats'] - 1} intervals ({h['nn_fraction']:.0%})",
                  f"  SDNN {h['sdnn_ms']:.1f} ms, RMSSD {h['rmssd_ms']:.1f} ms, pNN50 {h['pnn50_pct']:.1f} %"]
    f = a["hrv_freq"]
    if "lf_ms2" in f:
        lines.append(f"  LF {f['lf_ms2']:.0f} ms2, HF {f['hf_ms2']:.0f} ms2, LF/HF {f['lf_hf']:.2f}"
                     + ("" if f["reliable"] else "  (record < 2 min: frequency values unreliable)"))
    counts = {k: sum(w.label == k for w in q) for k in ("good", "fair", "bad")}
    lines += ["", f"Signal quality ({len(q)} windows of 5 s): good {counts['good']}, fair {counts['fair']}, bad {counts['bad']}"]
    reasons = {}
    for w in q:
        for rsn in w.reasons:
            key = rsn.split(" ")[0] if not rsn.startswith("baseline") else "baseline (lead off?)"
            reasons[key] = reasons.get(key, 0) + 1
    if reasons:
        lines.append("  reasons: " + ", ".join(f"{k} x{v}" for k, v in sorted(reasons.items(), key=lambda kv: -kv[1])))
    lines += ["", "Arrhythmia findings (experimental, not a diagnosis)"]
    if res["summary"] and "note" not in res["summary"]:
        for code, s in sorted(res["summary"].items(), key=lambda kv: -kv[1]["seconds"]):
            extent = f"{s['count']} beat(s)" if code in ("PAC", "PVC") else f"{s['seconds']:.1f} s"
            n_noisy = sum(noisy(e, q) for e in res["episodes"] if e.code == code)
            flag = f"  [{n_noisy} in noisy windows: low confidence]" if n_noisy and code != "NSR" else ""
            lines.append(f"  {s['name']:<36s} {s['count']:>3d} event(s), {extent}{flag}")
        bad = sum(w.label == "bad" for w in q)
        if bad > len(q) / 3:
            lines.append("  ! more than a third of the record has bad signal quality: treat findings with caution")
    else:
        lines.append("  " + res["summary"].get("note", "none"))
    lines += ["", f"Anomaly detector: {len(a['anomalies'])} event(s)"]
    for e in a["anomalies"][:15]:
        lines.append(f"  {e.t_start:7.2f} s  {e.kind:<20s} {e.detail}")
    if len(a["anomalies"]) > 15:
        lines.append(f"  ... {len(a['anomalies']) - 15} more")
    return "\n".join(lines)


def to_json(name: str, x, fs, a: dict) -> dict:
    res = a["res"]
    clean = lambda d: {k: v for k, v in d.items() if not isinstance(v, np.ndarray)}   # noqa: E731
    return dict(
        file=name, fs=fs, duration_s=len(x) / fs, polarity=int(res["polarity"]),
        r_peaks_s=(np.asarray(res["r_peaks"]) / fs).round(4).tolist(),
        beat_labels="".join(res["labels"].tolist()) if len(res["labels"]) else "",
        hrv_time=a["hrv_time"], hrv_freq=clean(a["hrv_freq"]),
        quality=[dict(t_start=w.t_start, t_end=w.t_end, label=w.label, reasons=w.reasons) for w in a["quality"]],
        arrhythmia=[dict(code=e.code, name=e.name, t_start=e.t_start, t_end=e.t_end, detail=e.detail,
                         low_confidence=noisy(e, a["quality"]))
                    for e in res["episodes"]],
        anomalies=[dict(kind=e.kind, t_start=e.t_start, t_end=e.t_end, detail=e.detail) for e in a["anomalies"]],
        disclaimer="Experimental single-lead analysis; not a medical device or diagnosis.",
    )


def plot(path: str, name: str, x, fs, a: dict, zoom: tuple[float, float] | None = None) -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    res = a["res"]
    cleaned, r, labels = res["cleaned"], res["r_peaks"], res["labels"]
    t = np.arange(len(x)) / fs
    fig, ax = plt.subplots(4, 1, figsize=(12, 10), gridspec_kw=dict(height_ratios=[3, 1.4, 1.1, 1.1]))
    # 1. cleaned ECG with beats
    lo, hi = zoom if zoom else (0, t[-1])
    m = (t >= lo) & (t <= hi)
    ax[0].plot(t[m], cleaned[m] * 1000, lw=0.6, color="#1f4e79")
    colors = {"N": "#2e7d32", "S": "#ef6c00", "V": "#c62828"}
    for lab, col in colors.items():
        sel = (labels == lab) & (r / fs >= lo) & (r / fs <= hi) if len(labels) else np.array([], bool)
        if sel.any():
            ax[0].plot(r[sel] / fs, cleaned[r[sel]] * 1000, "o", ms=4, color=col, label={"N": "normal", "S": "premature (S)", "V": "ventricular (V)"}[lab])
    ax[0].set_title(f"{name}: filtered ECG (mains notch + 0.5-40 Hz) and classified beats")
    ax[0].set_ylabel("mV")
    ax[0].legend(loc="upper right", fontsize=8)
    # 2. heart rate
    if a["rr"].size:
        hr = 60 / a["rr"]
        ax[1].plot(a["t_rr"], hr, ".", ms=3, color="#9e9e9e", label="all beats")
        ax[1].plot(a["t_rr"][a["nn"]], hr[a["nn"]], "-", lw=1, color="#1f4e79", label="NN")
        ax[1].legend(loc="upper right", fontsize=8)
    ax[1].set_ylabel("HR (bpm)")
    ax[1].set_title("Heart rate per beat")
    # 3. quality
    qcol = {"good": "#66bb6a", "fair": "#ffca28", "bad": "#ef5350"}
    for w in a["quality"]:
        ax[2].axvspan(w.t_start, w.t_end, color=qcol[w.label], alpha=0.8, lw=0)
    ax[2].set_yticks([])
    ax[2].set_title("Signal quality per 5 s window (green good, yellow fair, red bad)")
    # 4. arrhythmia timeline
    codes = [c for c in ar.NAMES if any(e.code == c for e in res["episodes"])]
    for e in res["episodes"]:
        y = codes.index(e.code)
        if e.t_end - e.t_start > 0.5:
            ax[3].plot([e.t_start, e.t_end], [y, y], lw=6, solid_capstyle="butt", color="#5c6bc0")
        else:
            ax[3].plot([e.t_start], [y], "|", ms=12, mew=2, color="#c62828")
    ax[3].set_yticks(range(len(codes)))
    ax[3].set_yticklabels(codes, fontsize=8)
    ax[3].set_ylim(-0.7, max(0.7, len(codes) - 0.3))
    ax[3].set_title("Arrhythmia findings (experimental, not a diagnosis)")
    ax[3].set_xlabel("time (s)")
    for k in (1, 2, 3):
        ax[k].set_xlim(0, t[-1])
    if zoom:
        ax[0].set_xlim(*zoom)
    plt.tight_layout()
    plt.savefig(path, dpi=110)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="*", help="ECG_nnnn.BIN files")
    ap.add_argument("--synthetic", choices=sorted(DEMOS), help="analyse a synthetic demo signal instead")
    ap.add_argument("--mains", type=float, default=60.0, help="mains frequency, 50 or 60 Hz (default 60)")
    ap.add_argument("--skip", type=float, default=0.0, help="ignore the first N seconds")
    ap.add_argument("--plot", help="save a figure (PNG); with several files, file name is suffixed")
    ap.add_argument("--zoom", type=float, nargs=2, metavar=("T0", "T1"), help="time range for the ECG panel")
    ap.add_argument("--json", help="save results as JSON")
    ap.add_argument("--export-c", action="store_true", help="print the causal real-time filter as a C table")
    ap.add_argument("--fs", type=float, default=988.4, help="sample rate for --export-c (default 988.4)")
    args = ap.parse_args()

    if args.export_c:
        sos = ea.design_realtime_sos(args.fs, args.mains)
        print(ea.sos_to_c(sos, "ecg_rt_sos", f"0.5-40 Hz band-pass + {args.mains:.0f} Hz notch, fs = {args.fs} Hz, "
                                             "transposed direct form II, a0 = 1"))
        if not args.files and not args.synthetic:
            return

    jobs = []
    if args.synthetic:
        from ecg_synth import synthetic_ecg
        _, x, _ = synthetic_ecg(fs=1000.0, seed=1, mains_hz=args.mains, **DEMOS[args.synthetic])
        jobs.append((x, 1000.0, 3.3, f"synthetic:{args.synthetic}"))
    for p in args.files:
        v, fs, vref, name, _ = load(p)
        jobs.append((v, fs, vref, name))
    if not jobs:
        ap.error("give BIN files, --synthetic CASE or --export-c")

    out_json = []
    for k, (x, fs, vref, name) in enumerate(jobs):
        x = x[int(args.skip * fs):]
        a = analyse(x, fs, vref, args.mains)
        print(report(name, x, fs, a))
        print()
        out_json.append(to_json(name, x, fs, a))
        if args.plot:
            p = Path(args.plot)
            if len(jobs) > 1:
                p = p.with_name(f"{p.stem}_{Path(name).stem.replace(':', '_')}{p.suffix}")
            plot(str(p), name, x, fs, a, tuple(args.zoom) if args.zoom else None)
            print(f"figure: {p}")
    if args.json:
        Path(args.json).write_text(json.dumps(out_json if len(out_json) > 1 else out_json[0], indent=1))
        print(f"json: {args.json}")


if __name__ == "__main__":
    main()
