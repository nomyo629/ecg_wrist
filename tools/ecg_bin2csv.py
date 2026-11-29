#!/usr/bin/env python3
"""Convert ECG_Wrist recordings (ECG_nnnn.BIN) to CSV, optionally plot them.

Usage:
    python ecg_bin2csv.py ECG_0001.BIN                  # -> ECG_0001.csv
    python ecg_bin2csv.py E:/ECG_*.BIN                  # one CSV per file
    python ecg_bin2csv.py E:/ECG_*.BIN --plot           # plot on the session time axis
    python ecg_bin2csv.py ECG_0001.BIN --drop-settling  # v1/v2 files only: omit flagged samples

Version 3 files hold only valid data: one file per segment with the
electrodes on. time_s is seconds since the session started, so the files of
one session line up on a common time axis (gaps = electrodes off).

File format: see firmware/src/ecglog.h
"""
import argparse
import csv
import glob
import struct
import sys
from pathlib import Path

HEADER_FMT = "<8sHHHBBIIIII16s"     # version 1 fields
HEADER_V2_FMT = "<II"               # version 2: buf_capacity, buf_high_water
HEADER_V3_FMT = "<HHI"              # version 3: session, segment, seg_start_ms
V2_OFFSET = struct.calcsize(HEADER_FMT)                    # 52
V3_OFFSET = V2_OFFSET + struct.calcsize(HEADER_V2_FMT)     # 60

F_LO_PLUS, F_LO_MINUS, F_SETTLING, F_GAP = 0x01, 0x02, 0x04, 0x08

# ADS1220 continuous-mode conversion time in tCLK (4.096 MHz), datasheet Table 8-4
ADS1220_TCLK = {20: 204768, 45: 91120, 90: 46128, 175: 23664, 330: 12464, 600: 6896, 1000: 4144}


def read_recording(path):
    data = Path(path).read_bytes()
    if len(data) < 512:
        sys.exit(f"{path}: file too short")
    (magic, version, header_size, nominal_sps, adc_bits, gain, vref_uv,
     record_size, sample_count, duration_ms, dropped, frontend) = struct.unpack_from(HEADER_FMT, data, 0)
    if magic != b"ECGWRST1":
        sys.exit(f"{path}: not an ECG_Wrist file (magic {magic!r})")

    buf_capacity = buf_high_water = 0
    session = segment = seg_start_ms = 0
    if version >= 2:
        buf_capacity, buf_high_water = struct.unpack_from(HEADER_V2_FMT, data, V2_OFFSET)
    if version >= 3:
        session, segment, seg_start_ms = struct.unpack_from(HEADER_V3_FMT, data, V3_OFFSET)

    body = data[header_size:]
    n = len(body) // record_size
    records = struct.unpack_from(f"<{n}I", body, 0)

    # Sample rate: measured when the file was closed normally, else the
    # ADS1220's actual rate for the setting (e.g. "1000 SPS" = 988.4 SPS).
    if version >= 3 and sample_count > 1 and duration_ms:
        rate, rate_src = (sample_count - 1) / (duration_ms / 1000.0), "measured"
    elif version < 3 and sample_count and duration_ms:
        rate, rate_src = sample_count / (duration_ms / 1000.0), "measured"
    elif nominal_sps in ADS1220_TCLK:
        rate, rate_src = 4.096e6 / ADS1220_TCLK[nominal_sps], "datasheet (file not closed normally)"
    else:
        rate, rate_src = float(nominal_sps), "nominal"

    info = dict(path=str(path), version=version, nominal_sps=nominal_sps, rate=rate, rate_src=rate_src,
                gain=gain, vref=vref_uv / 1e6, samples=n, header_samples=sample_count,
                duration_ms=duration_ms, dropped=dropped,
                buf_capacity=buf_capacity, buf_high_water=buf_high_water,
                session=session, segment=segment, t0=seg_start_ms / 1000.0,
                frontend=frontend.rstrip(b"\0").decode(errors="replace"))
    return info, records


def decode(rec, vref, gain):
    code = rec & 0xFFFFFF
    if code & 0x800000:
        code -= 1 << 24
    return code, code / float(1 << 23) * vref / gain, rec >> 24


def convert(path, out, drop_settling):
    info, records = read_recording(path)
    seg = f", session {info['session']} segment {info['segment']} @ {info['t0']:.3f} s" if info["version"] >= 3 else ""
    print(f"{path}: {info['samples']} samples, {info['rate']:.2f} SPS ({info['rate_src']}){seg}, "
          f"dropped {info['dropped']}")
    if info["buf_capacity"] and info["buf_high_water"]:
        hw, cap = info["buf_high_water"], info["buf_capacity"]
        print(f"  ring buffer peak: {hw} / {cap} ({100.0 * hw / cap:.1f} %, "
              f"{hw / info['rate'] * 1000:.0f} ms of SD write backlog)")

    t_list, v_list = [], []
    with Path(out).open("w", newline="") as f:
        w = csv.writer(f)
        if info["version"] >= 3:
            w.writerow(["time_s", "segment", "code", "volts", "gap"])
        else:
            w.writerow(["time_s", "code", "volts", "lo_plus", "lo_minus", "settling", "gap"])
        for i, rec in enumerate(records):
            code, volts, flags = decode(rec, info["vref"], info["gain"])
            t = info["t0"] + i / info["rate"]
            if info["version"] >= 3:
                w.writerow([f"{t:.6f}", info["segment"], code, f"{volts:.7f}", int(bool(flags & F_GAP))])
            else:
                if drop_settling and flags & (F_SETTLING | F_LO_PLUS | F_LO_MINUS):
                    continue
                w.writerow([f"{t:.6f}", code, f"{volts:.7f}",
                            int(bool(flags & F_LO_PLUS)), int(bool(flags & F_LO_MINUS)),
                            int(bool(flags & F_SETTLING)), int(bool(flags & F_GAP))])
            t_list.append(t)
            v_list.append(volts)
    print(f"  wrote {out}")
    return info, t_list, v_list


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", help="ECG_nnnn.BIN files (wildcards allowed)")
    ap.add_argument("-o", "--out", help="CSV output path (single input file only)")
    ap.add_argument("--plot", action="store_true", help="plot the signal (matplotlib)")
    ap.add_argument("--drop-settling", action="store_true", help="v1/v2 files: omit lead-off / settling samples")
    args = ap.parse_args()

    paths = sorted({p for pat in args.files for p in (glob.glob(pat) or [pat])})
    if args.out and len(paths) > 1:
        sys.exit("--out works with a single input file only")

    results = []
    for p in paths:
        out = args.out or str(Path(p).with_suffix(".csv"))
        results.append(convert(p, out, args.drop_settling))

    if args.plot:
        import matplotlib.pyplot as plt
        plt.figure(figsize=(12, 4))
        for info, t, v in results:
            label = f"{Path(info['path']).name} (seg {info['segment']})" if info["version"] >= 3 else Path(info["path"]).name
            plt.plot(t, v, lw=0.6, label=label)
        plt.xlabel("time since session start [s]")
        plt.ylabel("AD8232 output [V]")
        if len(results) > 1:
            plt.legend(fontsize=8)
        plt.tight_layout()
        plt.show()


if __name__ == "__main__":
    main()
