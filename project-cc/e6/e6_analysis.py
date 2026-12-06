#!/usr/bin/env python3
"""Analyze E6 late-flow fairness trials.

Run from the repository root:

    python3 project-cc/e6/e6_analysis.py

Outputs are written to project-cc/data/e6/:
    e6_fairness.png
    e6_throughput.png
    e6_cwnd.png
    e6_results.csv
"""
import csv
import json
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path

# Use a file-only backend so this works in a VM, SSH session, or headless
# terminal without trying to open a macOS GUI window.
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "e6"
FILENAME_RE = re.compile(r"^e6_join_(reno|cubic|bbr)_t([1-5])_snd([01])\.json$")
SS_FILENAME_RE = re.compile(r"^e6_join_(reno|cubic|bbr)_t([1-5])_snd([01])_ss\.txt$")
JOIN_TIME = 20.0
# Use a 1-second sliding window so the graph shows the fairness transition
# shortly after snd1 joins. The raw iperf3 data is sampled every 0.5 seconds.
WINDOW = 1.0
INTERVAL = 0.5
WINDOW_SAMPLES = int(WINDOW / INTERVAL)


def load_rates(path, wall_clock_offset):
    """Load iperf3 throughput as {wall-clock start time: Mbps}."""
    data = json.loads(path.read_text())
    rates = {}
    for interval in data["intervals"]:
        start = interval["sum"].get("start")
        if start is not None:
            rates[round(float(start) + wall_clock_offset, 1)] = (
                interval["sum"]["bits_per_second"] / 1e6
            )
    return rates


def load_cwnd(path):
    """Load the largest established-connection cwnd at each ss timestamp."""
    candidates = defaultdict(list)
    timestamp = None
    for line in path.read_text(errors="replace").splitlines():
        if re.fullmatch(r"\d+\.\d+", line.strip()):
            timestamp = float(line.strip())
            continue
        if timestamp is None or "cwnd:" not in line or "bytes_sent:" not in line:
            continue
        cwnd_match = re.search(r"cwnd:(\d+)", line)
        sent_match = re.search(r"bytes_sent:(\d+)", line)
        if cwnd_match and sent_match:
            candidates[timestamp].append((int(sent_match.group(1)), int(cwnd_match.group(1))))
    return {time_s: max(values)[1] for time_s, values in candidates.items()}


def binned_series(series_by_trial, bin_seconds=0.5):
    """Average irregular ss samples into bins for a readable graph."""
    bins = defaultdict(list)
    for series in series_by_trial:
        for time_s, value in series:
            bin_time = round(round(time_s / bin_seconds) * bin_seconds, 1)
            bins[bin_time].append(value)
    times = sorted(bins)
    means = [statistics.mean(bins[t]) for t in times]
    errors = [mean_and_std(bins[t])[1] for t in times]
    return times, means, errors


def jain(x0, x1):
    """Jain fairness for two nonnegative throughput values."""
    denominator = 2 * (x0 * x0 + x1 * x1)
    return (x0 + x1) ** 2 / denominator if denominator else math.nan


def fairness_curve(rates0, rates1):
    """Return 1-second Jain windows after the late flow joins."""
    curve = []
    # The first valid window ends at t=21: it covers t=20 through t=20.5.
    for end in [round(JOIN_TIME + WINDOW + i * INTERVAL, 1) for i in range(79)]:
        starts = [round(end - WINDOW + i * INTERVAL, 1) for i in range(WINDOW_SAMPLES)]
        if not all(t in rates0 and t in rates1 for t in starts):
            continue
        x0 = statistics.mean(rates0[t] for t in starts)
        x1 = statistics.mean(rates1[t] for t in starts)
        curve.append((end, jain(x0, x1)))
    return curve


def convergence_time(curve):
    """Find first time within 5% of final fairness for 3 windows in a row."""
    if len(curve) < 3:
        return math.nan, math.nan
    final_fairness = statistics.mean(value for _, value in curve[-10:])
    target = final_fairness * 0.95
    for index in range(len(curve) - 2):
        if all(curve[index + j][1] >= target for j in range(3)):
            absolute_time = curve[index][0]
            return absolute_time, absolute_time - JOIN_TIME
    return math.nan, final_fairness


def mean_and_std(values):
    values = [value for value in values if not math.isnan(value)]
    return (statistics.mean(values), statistics.stdev(values) if len(values) > 1 else 0.0)


def main():
    trials = defaultdict(dict)
    for path in sorted(DATA_DIR.glob("*.json")):
        match = FILENAME_RE.match(path.name)
        if not match:
            continue
        algorithm, trial, sender = match.groups()
        # snd0 starts at t=0; snd1 starts at t=20 and is shifted to wall time.
        offset = 0.0 if sender == "0" else JOIN_TIME
        trials[(algorithm, int(trial))][sender] = load_rates(path, offset)

    cwnd_trials = defaultdict(dict)
    for path in sorted(DATA_DIR.glob("*_ss.txt")):
        match = SS_FILENAME_RE.match(path.name)
        if not match:
            continue
        algorithm, trial, sender = match.groups()
        cwnd_trials[(algorithm, int(trial))][sender] = load_cwnd(path)

    if len(trials) != 15 or any(set(pair) != {"0", "1"} for pair in trials.values()):
        raise SystemExit("expected 15 complete E6 trials with snd0 and snd1 JSON files")

    curves = defaultdict(list)
    summary = []
    for (algorithm, trial), pair in sorted(trials.items()):
        curve = fairness_curve(pair["0"], pair["1"])
        curves[algorithm].append(curve)
        absolute, time_after_join = convergence_time(curve)
        stable = statistics.mean(value for _, value in curve[-10:])
        summary.append({
            "algorithm": algorithm,
            "trial": trial,
            "stable_fairness": stable,
            "convergence_time_after_join_s": time_after_join,
            "convergence_wall_time_s": absolute,
        })

    summary_path = DATA_DIR / "e6_results.csv"
    with summary_path.open("w", newline="") as output:
        fields = list(summary[0])
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        writer.writerows(summary)

    # Figure 1: one fairness line per algorithm, averaged over five trials.
    plt.figure(figsize=(8, 5))
    for algorithm in ("reno", "cubic", "bbr"):
        by_time = defaultdict(list)
        for curve in curves[algorithm]:
            for time_s, fairness in curve:
                by_time[time_s].append(fairness)
        times = sorted(by_time)
        means = [statistics.mean(by_time[t]) for t in times]
        errors = [mean_and_std(by_time[t])[1] for t in times]
        plt.errorbar(times, means, yerr=errors, capsize=2, label=algorithm)
    plt.axvline(JOIN_TIME, color="black", linestyle="--", alpha=0.7, label="snd1 joins")
    plt.axhline(0.9, color="gray", linestyle=":", alpha=0.8, label="Jain = 0.90")
    plt.xlabel("Time since snd0 started (seconds)")
    plt.ylabel("Jain fairness index")
    plt.title("E6: Fairness after a late flow joins")
    plt.ylim(0.45, 1.05)
    plt.grid(alpha=0.25)
    plt.legend()
    plt.tight_layout()
    fairness_path = DATA_DIR / "e6_fairness.png"
    plt.savefig(fairness_path, dpi=180)
    plt.close()

    # Figure 2: two throughput lines per algorithm, shown in separate panels.
    fig, axes = plt.subplots(3, 1, figsize=(9, 10), sharex=True)
    for axis, algorithm in zip(axes, ("reno", "cubic", "bbr")):
        by_sender_time = {"0": defaultdict(list), "1": defaultdict(list)}
        for (trial_algorithm, trial), pair in sorted(trials.items()):
            if trial_algorithm != algorithm:
                continue
            for sender in ("0", "1"):
                for time_s, rate in pair[sender].items():
                    by_sender_time[sender][time_s].append(rate)
        for sender, label in (("0", "snd0"), ("1", "snd1")):
            times = sorted(by_sender_time[sender])
            means = [statistics.mean(by_sender_time[sender][t]) for t in times]
            errors = [mean_and_std(by_sender_time[sender][t])[1] for t in times]
            axis.errorbar(times, means, yerr=errors, capsize=2, label=label)
        axis.axvline(JOIN_TIME, color="black", linestyle="--", alpha=0.7)
        axis.set_title(algorithm.upper())
        axis.set_ylabel("Mbps")
        axis.set_ylim(0, 100)
        axis.set_yticks(range(0, 101, 20))
        axis.grid(alpha=0.25)
        axis.legend()
    axes[-1].set_xlabel("Time since snd0 started (seconds)")
    fig.suptitle("E6: Throughput dynamics after a late flow joins")
    fig.tight_layout()
    throughput_path = DATA_DIR / "e6_throughput.png"
    fig.savefig(throughput_path, dpi=180)
    plt.close(fig)

    # Figure 3: congestion-window dynamics from the ss sampler logs.
    # Each trial is aligned to the first snd0 sampler timestamp, so snd1's
    # late join appears near t=20 seconds.
    fig, axes = plt.subplots(3, 1, figsize=(9, 10), sharex=True)
    for axis, algorithm in zip(axes, ("reno", "cubic", "bbr")):
        by_sender = {"0": [], "1": []}
        for trial in range(1, 6):
            pair = cwnd_trials[(algorithm, trial)]
            if set(pair) != {"0", "1"} or not pair["0"]:
                continue
            base_time = min(pair["0"])
            for sender in ("0", "1"):
                by_sender[sender].append(
                    [(time_s - base_time, cwnd) for time_s, cwnd in pair[sender].items()]
                )
        for sender, label in (("0", "snd0"), ("1", "snd1")):
            times, means, errors = binned_series(by_sender[sender])
            axis.errorbar(times, means, yerr=errors, capsize=2, label=label)
        axis.axvline(JOIN_TIME, color="black", linestyle="--", alpha=0.7)
        axis.set_title(algorithm.upper())
        axis.set_ylabel("cwnd (packets)")
        axis.grid(alpha=0.25)
        axis.legend()
    axes[-1].set_xlabel("Time since snd0 started (seconds)")
    fig.suptitle("E6: Congestion window after a late flow joins")
    fig.tight_layout()
    cwnd_path = DATA_DIR / "e6_cwnd.png"
    fig.savefig(cwnd_path, dpi=180)
    plt.close(fig)

    print(f"Wrote {summary_path}")
    print(f"Wrote {fairness_path}")
    print(f"Wrote {throughput_path}")
    print(f"Wrote {cwnd_path}")


if __name__ == "__main__":
    main()
