#!/usr/bin/env python3
"""Analyze clean E6 late-flow fairness trials.

Run from the repository root:

    python3 project-cc/e6_scripts/e6_analysis.py

The default input/output directory is project-cc/data/e6.
"""
import argparse
import json
import math
import re
import statistics
from collections import defaultdict
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = ROOT / "data" / "e6"
ALGORITHM_ORDER = ("reno", "cubic", "bbr")
ALGORITHM_COLORS = {"reno": "tab:blue", "cubic": "tab:orange", "bbr": "tab:green"}
JSON_RE = re.compile(r"^e6_join_(reno|cubic|bbr)_t(\d+)_snd([01])\.json$")
SS_RE = re.compile(r"^e6_join_(reno|cubic|bbr)_t(\d+)_snd([01])_ss\.txt$")
WINDOW = 1.0
INTERVAL = 0.5
WINDOW_SAMPLES = int(WINDOW / INTERVAL)
STABLE_WINDOWS = 20


def load_rates(path, offset):
    """Load iperf3 throughput as {experiment time: Mbps}."""
    data = json.loads(path.read_text())
    rates = {}
    for interval in data["intervals"]:
        start = interval["sum"].get("start")
        if start is not None:
            rates[round(float(start) + offset, 1)] = (
                interval["sum"]["bits_per_second"] / 1e6
            )
    return rates


def value(line, field):
    match = re.search(rf"(?<![A-Za-z_]){re.escape(field)}:(\d+(?:\.\d+)?)", line)
    return float(match.group(1)) if match else None


def load_tcp_states(path):
    """Read the iperf data connection from one high-frequency ss log."""
    rows = []
    timestamp = None
    state = None
    port = None
    for line in path.read_text(errors="replace").splitlines():
        text = line.strip()
        if re.fullmatch(r"\d+\.\d+", text):
            timestamp = float(text)
            state = None
            port = None
            continue
        state_match = re.match(
            r"(ESTAB|SYN-SENT)\s+\d+\s+\d+\s+\S+:(\d+)\s+\S+:5201",
            text,
        )
        if state_match:
            state = state_match.group(1)
            port = int(state_match.group(2))
            continue
        if timestamp is None or state != "ESTAB" or port is None or "cwnd:" not in text:
            continue
        rows.append({
            "timestamp": timestamp,
            "port": port,
            "cwnd": value(text, "cwnd"),
            "ssthresh": value(text, "ssthresh"),
            "rtt": value(text, "rtt"),
            "bytes_sent": value(text, "bytes_sent") or 0,
            "bytes_retrans": value(text, "bytes_retrans") or 0,
        })

    if not rows:
        return []
    maximum_sent = defaultdict(float)
    for row in rows:
        maximum_sent[row["port"]] = max(maximum_sent[row["port"]], row["bytes_sent"])
    data_port = max(maximum_sent, key=maximum_sent.get)
    return [row for row in rows if row["port"] == data_port]


def jain(x0, x1):
    denominator = 2 * (x0 * x0 + x1 * x1)
    return (x0 + x1) ** 2 / denominator if denominator else math.nan


def fairness_curve(rates0, rates1, join_time):
    """Calculate one-second Jain windows after snd1 joins."""
    curve = []
    end = round(join_time + WINDOW, 1)
    last_end = min(max(rates0), max(rates1)) + INTERVAL
    while end <= last_end + 1e-9:
        starts = [round(end - WINDOW + i * INTERVAL, 1) for i in range(WINDOW_SAMPLES)]
        if all(t in rates0 and t in rates1 for t in starts):
            x0 = statistics.mean(rates0[t] for t in starts)
            x1 = statistics.mean(rates1[t] for t in starts)
            curve.append((end, jain(x0, x1)))
        end = round(end + INTERVAL, 1)
    return curve


def convergence_time(curve, join_time, fraction):
    """Find the first three windows at a fraction of final stable fairness."""
    if len(curve) < STABLE_WINDOWS:
        return math.nan, math.nan, math.nan, math.nan
    final_fairness = statistics.mean(
        fairness for _, fairness in curve[-STABLE_WINDOWS:]
    )
    target = final_fairness * fraction
    for index in range(len(curve) - 2):
        if all(curve[index + step][1] >= target for step in range(3)):
            absolute = curve[index][0]
            return absolute, absolute - join_time, final_fairness, target
    return math.nan, math.nan, final_fairness, target


def mean_and_std(values):
    values = [number for number in values if not math.isnan(number)]
    if not values:
        return math.nan, math.nan
    return statistics.mean(values), statistics.stdev(values) if len(values) > 1 else 0.0


def binned_series(series_by_trial, bin_seconds=0.5):
    """Bin each trial first, then calculate equal-weight trial statistics."""
    across_trials = defaultdict(list)
    for series in series_by_trial:
        trial_bins = defaultdict(list)
        for time_s, measurement in series:
            bin_time = round(round(time_s / bin_seconds) * bin_seconds, 1)
            trial_bins[bin_time].append(measurement)
        for bin_time, measurements in trial_bins.items():
            across_trials[bin_time].append(statistics.mean(measurements))
    times = sorted(across_trials)
    means = [statistics.mean(across_trials[t]) for t in times]
    errors = [mean_and_std(across_trials[t])[1] for t in times]
    return times, means, errors


def metadata_for(data_dir, algorithm, trial, fallback_join_delay):
    path = data_dir / f"e6_join_{algorithm}_t{trial}_meta.json"
    if path.exists():
        return json.loads(path.read_text())
    return {
        "duration_s": 60.0,
        "requested_join_delay_s": fallback_join_delay,
        "actual_join_delay_s": fallback_join_delay,
        "snd0_start_unix_s": None,
        "snd1_start_unix_s": None,
    }


def ordered_algorithms(records):
    present = {algorithm for algorithm, _ in records}
    return [algorithm for algorithm in ALGORITHM_ORDER if algorithm in present]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument(
        "--fallback-join-delay",
        type=float,
        default=20,
        help="used only for legacy trials that lack metadata",
    )
    args = parser.parse_args()
    data_dir = args.data_dir.resolve()

    raw_paths = defaultdict(dict)
    for path in sorted(data_dir.glob("*.json")):
        match = JSON_RE.match(path.name)
        if match:
            algorithm, trial, sender = match.groups()
            raw_paths[(algorithm, int(trial))][sender] = path
    incomplete = [key for key, pair in raw_paths.items() if set(pair) != {"0", "1"}]
    if not raw_paths:
        raise SystemExit(f"no E6 JSON trials found in {data_dir}")
    if incomplete:
        raise SystemExit(f"incomplete snd0/snd1 JSON pairs: {incomplete}")

    records = {}
    for key, paths in sorted(raw_paths.items()):
        algorithm, trial = key
        metadata = metadata_for(data_dir, algorithm, trial, args.fallback_join_delay)
        actual_join = float(metadata["actual_join_delay_s"])
        # iperf3 emits throughput intervals on a 0.5-second grid. Snap the
        # measured join time to that grid so snd0 and snd1 keys overlap.
        join_for_bins = round(round(actual_join / INTERVAL) * INTERVAL, 1)
        records[key] = {
            "metadata": metadata,
            "join_time": join_for_bins,
            "rates": {
                "0": load_rates(paths["0"], 0.0),
                "1": load_rates(paths["1"], join_for_bins),
            },
        }

    algorithms = ordered_algorithms(records)
    curves = defaultdict(list)
    summary = []
    for (algorithm, trial), record in sorted(records.items()):
        curve = fairness_curve(record["rates"]["0"], record["rates"]["1"], record["join_time"])
        if not curve:
            raise SystemExit(f"no overlapping throughput samples for {algorithm} trial {trial}")
        curves[algorithm].append(curve)
        absolute_95, after_join_95, stable, target_95 = convergence_time(
            curve, record["join_time"], 0.95
        )
        absolute_100, after_join_100, _, target_100 = convergence_time(
            curve, record["join_time"], 1.0
        )
        metadata = record["metadata"]
        summary.append({
            "algorithm": algorithm,
            "trial": trial,
            "requested_join_delay_s": metadata["requested_join_delay_s"],
            "actual_join_delay_s": metadata["actual_join_delay_s"],
            "stable_fairness": stable,
            "convergence_95_target": target_95,
            "convergence_95_time_after_join_s": after_join_95,
            "convergence_100_target": target_100,
            "convergence_100_time_after_join_s": after_join_100,
        })

    mean_join = statistics.mean(record["join_time"] for record in records.values())
    mean_convergence = {0.95: {}, 1.0: {}}
    for fraction, field in (
        (0.95, "convergence_95_time_after_join_s"),
        (1.0, "convergence_100_time_after_join_s"),
    ):
        for algorithm in algorithms:
            times = [
                row[field]
                for row in summary
                if row["algorithm"] == algorithm and not math.isnan(row[field])
            ]
            if times:
                mean_convergence[fraction][algorithm] = mean_join + statistics.mean(times)

    # Figure 1: fairness averaged across all trials for each algorithm.
    plt.figure(figsize=(8, 5))
    for algorithm in algorithms:
        by_time = defaultdict(list)
        for curve in curves[algorithm]:
            for time_s, fairness in curve:
                by_time[time_s].append(fairness)
        times = sorted(by_time)
        means = [statistics.mean(by_time[t]) for t in times]
        errors = [mean_and_std(by_time[t])[1] for t in times]
        plt.errorbar(
            times,
            means,
            yerr=errors,
            capsize=2,
            color=ALGORITHM_COLORS[algorithm],
            label=algorithm,
        )
    plt.axvline(mean_join, color="black", linestyle="--", alpha=0.7, label="snd1 joins")
    for algorithm in algorithms:
        for fraction, linestyle, label in (
            (0.95, ":", "95%"),
            (1.0, "-.", "100%"),
        ):
            if algorithm in mean_convergence[fraction]:
                plt.axvline(
                    mean_convergence[fraction][algorithm],
                    color=ALGORITHM_COLORS[algorithm],
                    linestyle=linestyle,
                    alpha=0.8,
                    label=f"{algorithm} mean convergence ({label})",
                )
    plt.axhline(0.9, color="gray", linestyle=":", alpha=0.8, label="Jain = 0.90")
    plt.xlabel("Time since snd0 started (seconds)")
    plt.ylabel("Jain fairness index")
    plt.title("E6: Fairness after a late flow joins")
    plt.ylim(0.45, 1.05)
    plt.grid(alpha=0.25)
    plt.legend()
    plt.tight_layout()
    fairness_path = data_dir / "e6_fairness.png"
    plt.savefig(fairness_path, dpi=180)
    plt.close()

    # Figure 2: throughput with a shared 0–100 Mbps scale.
    fig, axes_grid = plt.subplots(len(algorithms), 1, figsize=(9, 3.4 * len(algorithms)), squeeze=False)
    axes = axes_grid[:, 0]
    for axis, algorithm in zip(axes, algorithms):
        by_sender_time = {"0": defaultdict(list), "1": defaultdict(list)}
        for (trial_algorithm, _), record in records.items():
            if trial_algorithm != algorithm:
                continue
            for sender in ("0", "1"):
                for time_s, rate in record["rates"][sender].items():
                    by_sender_time[sender][time_s].append(rate)
        for sender, label in (("0", "snd0"), ("1", "snd1")):
            times = sorted(by_sender_time[sender])
            means = [statistics.mean(by_sender_time[sender][t]) for t in times]
            errors = [mean_and_std(by_sender_time[sender][t])[1] for t in times]
            axis.errorbar(times, means, yerr=errors, capsize=2, label=label)
        axis.axvline(mean_join, color="black", linestyle="--", alpha=0.7)
        axis.set_title(algorithm.upper())
        axis.set_ylabel("Mbps")
        axis.set_ylim(0, 100)
        axis.set_yticks(range(0, 101, 20))
        axis.grid(alpha=0.25)
        axis.legend()
    axes[-1].set_xlabel("Time since snd0 started (seconds)")
    fig.suptitle("E6: Throughput dynamics after a late flow joins")
    fig.tight_layout()
    throughput_path = data_dir / "e6_throughput.png"
    fig.savefig(throughput_path, dpi=180)
    plt.close(fig)

    # Read TCP state logs once for the cwnd graph.
    tcp_states = defaultdict(dict)
    for path in sorted(data_dir.glob("*_ss.txt")):
        match = SS_RE.match(path.name)
        if match:
            algorithm, trial, sender = match.groups()
            tcp_states[(algorithm, int(trial))][sender] = load_tcp_states(path)

    fig, axes_grid = plt.subplots(len(algorithms), 1, figsize=(9, 3.4 * len(algorithms)), squeeze=False)
    axes = axes_grid[:, 0]
    for axis, algorithm in zip(axes, algorithms):
        by_sender = {"0": [], "1": []}
        for (trial_algorithm, trial), pair in sorted(tcp_states.items()):
            if trial_algorithm != algorithm or set(pair) != {"0", "1"}:
                continue
            metadata = records[(algorithm, trial)]["metadata"]
            duration = float(metadata["duration_s"])
            base = metadata.get("snd0_start_unix_s")
            if base is None:
                base = pair["0"][0]["timestamp"]
            join_time = records[(algorithm, trial)]["join_time"]
            for sender in ("0", "1"):
                lower = 0 if sender == "0" else join_time
                series = [
                    (row["timestamp"] - base, row["cwnd"])
                    for row in pair[sender]
                    if lower <= row["timestamp"] - base <= duration
                ]
                by_sender[sender].append(series)
        for sender, label in (("0", "snd0"), ("1", "snd1")):
            times, means, errors = binned_series(by_sender[sender])
            axis.errorbar(times, means, yerr=errors, capsize=2, label=label)
        axis.axvline(mean_join, color="black", linestyle="--", alpha=0.7)
        axis.set_title(algorithm.upper())
        axis.set_ylabel("cwnd (packets)")
        axis.grid(alpha=0.25)
        axis.legend()
    axes[-1].set_xlabel("Time since snd0 started (seconds)")
    fig.suptitle("E6: Congestion window after a late flow joins")
    fig.tight_layout()
    cwnd_path = data_dir / "e6_cwnd.png"
    fig.savefig(cwnd_path, dpi=180)
    plt.close(fig)

    print(f"Analyzed {len(records)} complete trials from {data_dir}")
    for path in (fairness_path, throughput_path, cwnd_path):
        print(f"Wrote {path}")


if __name__ == "__main__":
    main()
