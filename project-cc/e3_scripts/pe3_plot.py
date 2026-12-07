import argparse
import sys
from pathlib import Path
PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
import matplotlib.pyplot as plt
import numpy as np
from cc_utils.files import get_prefix, split_prefix, trial_files
from cc_utils.metrics import INTERVAL, SLOW_START, jain_index, mean_std
from cc_utils.parsing import parse_throughput, parse_trace

def analyze_trial(traces, jsons):
    # average RTT of each flow, measured from the sampler files
    average_rtts = []
    for file in traces:
        _, _, rtts = parse_trace(file)
        average_rtts.append(np.nanmean(rtts))
    rtt0, rtt1 = average_rtts

    # throughput of each flow after slow start
    rates0, rates1 = (parse_throughput(f, SLOW_START) for f in jsons)
    return {
        "rtt0": rtt0,
        "rtt1": rtt1,
        "throughput_ratio": rates0.mean() / rates1.mean(),
        "rtt_ratio": rtt1 / rtt0,
        "fairness": jain_index(rates0, rates1),
    }


#print each trial, then the mean and standard deviation over all trials
def print_results(prefix, trials):
    for i, t in enumerate(trials, start=1):
        print(f"  trial {i}: RTT0={t['rtt0']:.2f} ms, RTT1={t['rtt1']:.2f} ms, "f"x0/x1={t['throughput_ratio']:.3f}, RTT1/RTT0={t['rtt_ratio']:.3f}")
    print(f"\nE3: {prefix.upper()}")
    # collect each result from all the trials
    rtt0_values = [t["rtt0"] for t in trials]
    rtt1_values = [t["rtt1"] for t in trials]
    throughput_ratios = [t["throughput_ratio"] for t in trials]
    rtt_ratios = [t["rtt_ratio"] for t in trials]

    # mean and standard deviation over the trials
    rtt0_mean, rtt0_std = mean_std(rtt0_values)
    rtt1_mean, rtt1_std = mean_std(rtt1_values)
    throughput_ratio_mean, throughput_ratio_std = mean_std(throughput_ratios)
    rtt_ratio_mean, rtt_ratio_std = mean_std(rtt_ratios)

    print(f"RTT0: {rtt0_mean:.2f} ± {rtt0_std:.2f} ms")
    print(f"RTT1: {rtt1_mean:.2f} ± {rtt1_std:.2f} ms")
    print(f"x0/x1: {throughput_ratio_mean:.3f} ± {throughput_ratio_std:.3f}")
    print(f"RTT1/RTT0: {rtt_ratio_mean:.3f} ± {rtt_ratio_std:.3f}")


#plot Jain's index over time 
def plot_fairness(trials, algorithm, output_file):
    # cut every trial to the length of the shortest one
    length = min(len(t["fairness"]) for t in trials)
    mean, std = mean_std([t["fairness"][:length] for t in trials], axis=0)
    time = SLOW_START + np.arange(length) * INTERVAL  # start of each window

    plt.figure(figsize=(10, 6))
    plt.plot(time, mean, label="Mean Jain fairness")
    
    # error bars on every 5th point to avoid clutter
    shown = slice(None, None, 5)
    plt.errorbar(time[shown], mean[shown], yerr=std[shown], fmt="none",ecolor="red", alpha=0.6, capsize=3, label="± 1 standard deviation")
    plt.xlabel("Time (seconds)")
    plt.ylabel("Jain fairness index")
    plt.title(f"E3: {algorithm} Jain Fairness")
    plt.ylim(0.45, 1.05)
    plt.grid(True, alpha=0.3)
    plt.legend()
    plt.tight_layout()
    plt.savefig(output_file, dpi=150)
    plt.show()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("file", type=Path, help="one snd0 sampler file")
    args = parser.parse_args()

    prefix = get_prefix(args.file)
    trace_files = [trial_files(args.file, f"_{flow}_ss.txt") for flow in ("snd0", "snd1")]
    json_files = [trial_files(args.file, f"_{flow}.json") for flow in ("snd0", "snd1")]

    # zip(*files) regroups the files from per flow to per trial
    trials = [analyze_trial(traces, jsons) for traces, jsons in zip(zip(*trace_files), zip(*json_files))]
    print_results(prefix, trials)
    plot_fairness(trials, split_prefix(prefix)[2], args.file.with_name(f"{prefix}_jain_fairness.png"))


if __name__ == "__main__":
    main()
