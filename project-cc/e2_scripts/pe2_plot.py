import argparse
import sys
from pathlib import Path

# this script lives in project-cc/eN, so add project-cc to the path to import cc_utils
PROJECT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_DIR))
import matplotlib.pyplot as plt
import numpy as np
from cc_utils.files import NUM_TRIALS
from cc_utils.metrics import SLOW_START, mean_std, predicted_peak_delay, queueing_delay, utilization
from cc_utils.parsing import parse_throughput, parse_trace

BW = 50  # bottleneck bandwidth in Mbps
DATA_DIR = PROJECT_DIR / "data" / "e2"
ALGORITHMS = ["reno", "cubic", "bbr"]
BUFFERS = ["0.1", "1", "4"]  # buffer sizes in BDP

# read all trials of one algorithm and buffer size and returns the mean and standard deviation of the delay and the utilization.
def analyze(algorithm, buffer, rtt_min):
    delays = []
    peaks = []
    utils = []
    for trial_number in range(1, NUM_TRIALS + 1):
        trace_file = DATA_DIR / f"e2_b{buffer}_{algorithm}_t{trial_number}_ss.txt"
        json_file = DATA_DIR / f"e2_b{buffer}_{algorithm}_t{trial_number}.json"

        # one queueing delay per trial, from the sampler file
        _, _, rtts = parse_trace(trace_file)
        delays.append(queueing_delay(rtts, rtt_min))

        # largest queueing delay in this trial, to compare with the predicted peak
        peaks.append(np.nanmax(rtts) - rtt_min)

        # one utilization per trial, from the iperf3 file (skips the first 5 s)
        throughput = np.mean(parse_throughput(json_file, SLOW_START))
        utils.append(utilization(throughput, BW))

    delay_mean, delay_std = mean_std(delays)
    peak_mean, peak_std = mean_std(peaks)
    util_mean, util_std = mean_std(utils)
    return delay_mean, delay_std, peak_mean, peak_std, util_mean, util_std


def plot(means, stds, ylabel, title, file_name, predicted=None):
    positions = np.arange(len(BUFFERS))
    bar_width = 0.25

    plt.figure(figsize=(8, 6))
    plt.bar(positions - bar_width, means["reno"], bar_width, yerr=stds["reno"], capsize=5, label="RENO")
    plt.bar(positions, means["cubic"], bar_width, yerr=stds["cubic"], capsize=5, label="CUBIC")
    plt.bar(positions + bar_width, means["bbr"], bar_width, yerr=stds["bbr"], capsize=5, label="BBR")

    # mark the predicted with an x
    if predicted is not None:
        plt.plot(positions, predicted, "kx", label="Predicted peak (B / C)")

    plt.xticks(positions, BUFFERS)
    plt.xlabel("Buffer size (BDP)")
    plt.ylabel(ylabel)
    plt.title(title)
    plt.margins(y=0.2) 
    plt.legend(loc="upper left", ncol=2)
    plt.tight_layout()
    plt.savefig(DATA_DIR / file_name, dpi=150)

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--rtt-min", type=float, default=20.3) # taken from my ping
    args = parser.parse_args()

    # one list per algorithm, in the same order as BUFFERS
    delay_means = {"reno": [], "cubic": [], "bbr": []}
    delay_stds = {"reno": [], "cubic": [], "bbr": []}
    util_means = {"reno": [], "cubic": [], "bbr": []}
    util_stds = {"reno": [], "cubic": [], "bbr": []}

    for buffer in BUFFERS:
        for algorithm in ALGORITHMS:
            delay_mean, delay_std, peak_mean, peak_std, util_mean, util_std = analyze(algorithm, buffer, args.rtt_min)

            # save the results for the plots
            delay_means[algorithm].append(delay_mean)
            delay_stds[algorithm].append(delay_std)
            util_means[algorithm].append(util_mean)
            util_stds[algorithm].append(util_std)

            # print the results
            predicted = predicted_peak_delay(float(buffer), args.rtt_min)
            print(f"E2: {algorithm.upper()}, buffer = {float(buffer)} BDP")
            print(f"queueing delay: {delay_mean:.2f} ± {delay_std:.2f} ms")
            print(f"utilization: {util_mean:.3f} ± {util_std:.3f}")
            print(f"predicted peak delay: {predicted:.2f} ms")
            print(f"largest measured delay: {peak_mean:.2f} ± {peak_std:.2f} ms")
            print()

    predicted = [predicted_peak_delay(float(buffer), args.rtt_min) for buffer in BUFFERS]
    plot(delay_means, delay_stds, "Average queueing delay (ms)", "E2: Queueing Delay", "e2_queueing_delay.png", predicted)
    plot(util_means, util_stds, "Utilization (fraction of C)", "E2: Link Utilization", "e2_utilization.png")
    plt.show()


if __name__ == "__main__":
    main()
