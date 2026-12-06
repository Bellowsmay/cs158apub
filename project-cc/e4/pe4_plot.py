import sys
from pathlib import Path
PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))

import matplotlib.pyplot as plt
import numpy as np

from cc_utils.files import NUM_TRIALS
from cc_utils.metrics import SLOW_START, jain_index, mean_std
from cc_utils.parsing import parse_throughput

DATA_DIR = PROJECT_DIR / "data" / "e4"
BUFFERS = ["0.1", "1", "4"] 


#calculate the results of one trial
def analyze_trial(buffer, trial_number):
    bbr_file = DATA_DIR / f"e4_b{buffer}_bbr_t{trial_number}_snd0.json"
    cubic_file = DATA_DIR / f"e4_b{buffer}_cubic_t{trial_number}_snd1.json"

    # steady-state throughput of each flow (skips the first 5 s)
    bbr_throughput = np.mean(parse_throughput(bbr_file, SLOW_START))
    cubic_throughput = np.mean(parse_throughput(cubic_file, SLOW_START))

    # each flow's share of the total throughput
    total_throughput = bbr_throughput + cubic_throughput
    bbr_share = bbr_throughput / total_throughput
    cubic_share = cubic_throughput / total_throughput

    # Jain's index of the two averages: one value, so the window is 1
    fairness = jain_index([bbr_throughput], [cubic_throughput], window=1)[0]

    return {
        "bbr_mbps": bbr_throughput / 1000000,
        "cubic_mbps": cubic_throughput / 1000000,
        "bbr_share": bbr_share,
        "cubic_share": cubic_share,
        "fairness": fairness,
    }


#returns the mean and standard deviation of every trial.
def analyze_buffer(buffer):
    trials = []
    for trial_number in range(1, NUM_TRIALS + 1):
        trials.append(analyze_trial(buffer, trial_number))

    summary = {}
    for name in trials[0]:
        values = [trial[name] for trial in trials]
        mean, std = mean_std(values)
        summary[name] = {"mean": mean, "std": std}
    return summary


# Print the results of one buffer size
def print_results(buffer, summary):
    bbr_mbps = summary["bbr_mbps"]
    cubic_mbps = summary["cubic_mbps"]
    bbr_share = summary["bbr_share"]
    cubic_share = summary["cubic_share"]
    fairness = summary["fairness"]

    print(f"E4: BBR vs CUBIC, buffer = {buffer} BDP")
    print(f"BBR throughput: {bbr_mbps['mean']:.2f} ± {bbr_mbps['std']:.2f} Mbps")
    print(f"CUBIC throughput: {cubic_mbps['mean']:.2f} ± {cubic_mbps['std']:.2f} Mbps")
    print(f"BBR share: {bbr_share['mean']:.3f} ± {bbr_share['std']:.3f}")
    print(f"CUBIC share: {cubic_share['mean']:.3f} ± {cubic_share['std']:.3f}")
    print(f"Jain index: {fairness['mean']:.3f} ± {fairness['std']:.3f}")
    print()

#get one result for every buffer size, as a list of means and a list of stds
def get_means_and_stds(summaries, name):
    means = [summary[name]["mean"] for summary in summaries]
    stds = [summary[name]["std"] for summary in summaries]
    return means, stds


#plot the throughput share of both flows for each buffer size
def plot_shares(summaries):
    bbr_means, bbr_stds = get_means_and_stds(summaries, "bbr_share")
    cubic_means, cubic_stds = get_means_and_stds(summaries, "cubic_share")

    # put the two bars of each buffer size side by side
    positions = np.arange(len(BUFFERS))
    bar_width = 0.35

    plt.figure(figsize=(8, 6))
    plt.bar(positions - bar_width / 2, bbr_means, bar_width,yerr=bbr_stds, capsize=5, label="BBR")
    plt.bar(positions + bar_width / 2, cubic_means, bar_width,yerr=cubic_stds, capsize=5, label="CUBIC")

    plt.xticks(positions, BUFFERS)
    plt.xlabel("Buffer size (BDP)")
    plt.ylabel("Throughput share (fraction of total)")
    plt.title("E4: BBR vs CUBIC Throughput Share")
    plt.ylim(0, 1.15)
    plt.grid(True, axis="y", alpha=0.3)
    plt.legend(loc="upper center", ncol=3)
    plt.tight_layout()

    output_file = DATA_DIR / "e4_throughput_share.png"
    plt.savefig(output_file, dpi=150)
    print(f"Saved plot to: {output_file}")


#plot Jain's fairness index for each buffer size
def plot_fairness(summaries):
    means, stds = get_means_and_stds(summaries, "fairness")
    positions = np.arange(len(BUFFERS))

    plt.figure(figsize=(8, 6))
    plt.bar(positions, means, 0.5, yerr=stds, capsize=5, label="Jain index")

    plt.xticks(positions, BUFFERS)
    plt.xlabel("Buffer size (BDP)")
    plt.ylabel("Jain fairness index")
    plt.title("E4: BBR vs CUBIC Fairness")
    plt.ylim(0, 1.15)
    plt.grid(True, axis="y", alpha=0.3)
    plt.legend(loc="upper center", ncol=2)
    plt.tight_layout()

    output_file = DATA_DIR / "e4_jain_fairness.png"
    plt.savefig(output_file, dpi=150)
    print(f"Saved plot to: {output_file}")


def main():
    # one summary per buffer size, in the same order as BUFFERS
    summaries = []
    for buffer in BUFFERS:
        summary = analyze_buffer(buffer)
        print_results(buffer, summary)
        summaries.append(summary)

    plot_shares(summaries)
    plot_fairness(summaries)
    plt.show()


if __name__ == "__main__":
    main()
