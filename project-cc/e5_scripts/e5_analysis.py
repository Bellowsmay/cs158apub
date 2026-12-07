#!/usr/bin/env python3
"""Analyze E5 data and create the required throughput plot.

Run from the repository root:

    python3 project-cc/e5_scripts/e5_analysis.py

Outputs are written to project-cc/data/e5/:
    e5_results.csv
    e5_throughput.png
"""
import csv
import json
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "e5"
FILENAME_RE = re.compile(
    r"^e5_l(?P<loss>[0-9.]+)_(?P<algorithm>reno|cubic|bbr)_t(?P<trial>[1-5])\.json$"
)
TIMESTAMP_RE = re.compile(r"^\d+\.\d+$")
RTT_RE = re.compile(r"\brtt:(?P<rtt>[0-9.]+)/")
MSS_RE = re.compile(r"\bmss:(?P<mss>\d+)")
ACKED_RE = re.compile(r"\bbytes_acked:(?P<acked>\d+)")


def steady_throughput_mbps(path, skip_seconds=5.0):
    """Average iperf3 interval throughput after slow start."""
    data = json.loads(path.read_text())
    values = [
        interval["sum"]["bits_per_second"] / 1e6
        for interval in data["intervals"]
        if interval["sum"].get("start", 0) >= skip_seconds
    ]
    if not values:
        raise ValueError(f"no steady-state intervals in {path}")
    return statistics.mean(values)


def sampler_measurements(path):
    """Return average data-socket RTT in seconds and MSS in bytes.

    ss prints more than one socket per sample. The data socket is selected by
    the largest bytes_acked value, as required by the assignment.
    """
    samples = []
    current = []
    for raw_line in path.read_text(errors="replace").splitlines():
        line = raw_line.strip()
        if TIMESTAMP_RE.fullmatch(line):
            if current:
                samples.append(current)
            current = []
        else:
            current.append(line)
    if current:
        samples.append(current)

    rtts = []
    msses = []
    for sample in samples:
        sockets = []
        for line in sample:
            rtt = RTT_RE.search(line)
            mss = MSS_RE.search(line)
            acked = ACKED_RE.search(line)
            if rtt and mss and acked:
                sockets.append((int(acked.group("acked")), float(rtt.group("rtt")), int(mss.group("mss"))))
        if sockets:
            _, rtt_ms, mss = max(sockets, key=lambda socket: socket[0])
            rtts.append(rtt_ms / 1000)
            msses.append(mss)

    if not rtts:
        raise ValueError(f"could not parse data socket from {path}")
    return statistics.mean(rtts), statistics.mean(msses)


def sample_std(values):
    return statistics.stdev(values) if len(values) > 1 else 0.0


def main():
    records = []
    for json_path in sorted(DATA_DIR.glob("e5_l*_*.json")):
        match = FILENAME_RE.match(json_path.name)
        if not match:
            continue
        ss_path = json_path.with_name(json_path.stem + "_ss.txt")
        if not ss_path.exists():
            raise FileNotFoundError(f"missing sampler file: {ss_path}")

        loss_percent = float(match.group("loss"))
        algorithm = match.group("algorithm")
        throughput = steady_throughput_mbps(json_path)
        rtt, mss = sampler_measurements(ss_path)
        probability = loss_percent / 100
        # Mathis uses bytes/second, while the plot uses Mbps.
        mathis_mbps = min(50.0, (mss * 8 / rtt) * math.sqrt(3 / (2 * probability)) / 1e6)
        records.append({
            "loss_percent": loss_percent,
            "probability": probability,
            "algorithm": algorithm,
            "throughput_mbps": throughput,
            "rtt_ms": rtt * 1000,
            "mss_bytes": mss,
            "mathis_mbps": mathis_mbps,
        })

    if len(records) != 75:
        raise SystemExit(f"expected 75 trials, found {len(records)}")

    grouped = defaultdict(list)
    for record in records:
        grouped[(record["loss_percent"], record["algorithm"])].append(record)

    csv_path = DATA_DIR / "e5_results.csv"
    with csv_path.open("w", newline="") as output:
        fields = [
            "loss_percent", "probability", "algorithm", "trials",
            "throughput_mean_mbps", "throughput_std_mbps", "rtt_mean_ms",
            "mss_mean_bytes", "mathis_mean_mbps",
        ]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for (loss, algorithm), rows in sorted(grouped.items()):
            throughputs = [row["throughput_mbps"] for row in rows]
            writer.writerow({
                "loss_percent": loss,
                "probability": loss / 100,
                "algorithm": algorithm,
                "trials": len(rows),
                "throughput_mean_mbps": statistics.mean(throughputs),
                "throughput_std_mbps": sample_std(throughputs),
                "rtt_mean_ms": statistics.mean(row["rtt_ms"] for row in rows),
                "mss_mean_bytes": statistics.mean(row["mss_bytes"] for row in rows),
                "mathis_mean_mbps": statistics.mean(row["mathis_mbps"] for row in rows),
            })

    plt.figure(figsize=(8, 5))
    for algorithm in ("reno", "cubic", "bbr"):
        points = sorted((loss, rows) for (loss, algo), rows in grouped.items() if algo == algorithm)
        x = [loss / 100 for loss, _ in points]
        means = [statistics.mean(row["throughput_mbps"] for row in rows) for _, rows in points]
        errors = [sample_std([row["throughput_mbps"] for row in rows]) for _, rows in points]
        plt.errorbar(x, means, yerr=errors, marker="o", capsize=3, label=algorithm)

    reno_points = sorted((loss, rows) for (loss, algo), rows in grouped.items() if algo == "reno")
    x = [loss / 100 for loss, _ in reno_points]
    mathis = [statistics.mean(row["mathis_mbps"] for row in rows) for _, rows in reno_points]
    plt.plot(x, mathis, "k--", label="Mathis model")

    plt.xscale("log")
    plt.yscale("log")
    plt.xlabel("Random data-packet loss probability, p")
    plt.ylabel("Steady-state throughput (Mbps)")
    plt.title("E5: TCP throughput under random loss")
    plt.grid(True, which="both", alpha=0.25)
    plt.legend()
    plt.tight_layout()
    plot_path = DATA_DIR / "e5_throughput.png"
    plt.savefig(plot_path, dpi=180)
    print(f"Wrote {csv_path}")
    print(f"Wrote {plot_path}")


if __name__ == "__main__":
    main()
