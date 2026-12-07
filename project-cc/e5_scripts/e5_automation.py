#!/usr/bin/env python3
"""Automate the E5 random-loss trials.

Run inside the Ubuntu VM:

    sudo python3 e5_scripts/e5_automation.py --losses 0.01 --algorithms reno --trials 1

For the complete E5 collection, use:

    sudo python3 e5_scripts/e5_automation.py --skip-existing

The script starts the sampler before each iperf3 flow, waits for the flow,
then gives the sampler five extra seconds to exit. It starts a fresh Mininet
network for each loss rate and writes the required JSON/SS files to data/e5.
"""
import argparse
import os
import shlex
import sys
import time
from pathlib import Path


# Allow this file to import the shared project-cc/dumbbell.py topology.
PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from dumbbell import Dumbbell, MTU  # noqa: E402
from mininet.link import TCLink  # noqa: E402
from mininet.log import setLogLevel  # noqa: E402
from mininet.net import Mininet  # noqa: E402
from mininet.node import OVSBridge  # noqa: E402


# E5 varies these five loss percentages and tests all three algorithms.
DEFAULT_LOSSES = ["0.01", "0.1", "0.5", "1", "2"]
DEFAULT_ALGORITHMS = ["reno", "cubic", "bbr"]


def buffer_packets(bw_mbps, delay):
    """Calculate the BDP and the --buf 1 queue size in packets."""
    rtt_seconds = 2 * float(delay.removesuffix("ms")) / 1000
    bdp_packets = bw_mbps * 1_000_000 * rtt_seconds / (MTU * 8)
    return max(1, int(bdp_packets)), bdp_packets


def start_network(bw, delay, loss):
    """Start one network; the caller reuses it for all algorithms/trials."""
    q, bdp = buffer_packets(bw, delay)
    print(f"\n=== loss={loss}%: BDP={bdp:.0f} packets, buffer={q} packets ===", flush=True)

    # E5 always uses a one-BDP buffer and applies random loss only s1 -> s2.
    topo = Dumbbell(bw=bw, delay=delay, q=q, loss=float(loss))
    net = Mininet(topo=topo, link=TCLink, switch=OVSBridge, controller=None)
    net.start()

    # Disable offloads so Mininet's queue and ss measurements use real packets.
    for node in net.hosts + net.switches:
        for intf in node.intfNames():
            if intf != "lo":
                node.cmd(f"ethtool -K {intf} tso off gso off gro off")

    # Disable cached TCP metrics between trials and start receiver servers.
    for host in net.hosts:
        host.cmd("sysctl -w net.ipv4.tcp_no_metrics_save=1")
        if host.name.startswith("rcv"):
            host.cmd("iperf3 -s -D")
    return net


def run_trial(net, data_dir, loss, algorithm, trial, duration, sampler_seconds,
              skip_existing=False):
    """Run one sampler + iperf3 pair and save both output files."""
    prefix = f"e5_l{loss}_{algorithm}_t{trial}"
    ss_path = (data_dir / f"{prefix}_ss.txt").resolve()
    json_path = (data_dir / f"{prefix}.json").resolve()

    # Never combine two runs in one file; appended JSON becomes invalid.
    if ss_path.exists() or json_path.exists():
        if skip_existing and ss_path.exists() and json_path.exists():
            print(f"[{prefix}] existing files found; skipping", flush=True)
            return
        raise FileExistsError(f"refusing to overwrite existing trial files for {prefix}")

    sender = net.get("snd0")
    peer = "10.0.0.101"

    # Start the ss monitor in the background before iperf3, so slow start is captured.
    sampler = (
        "while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; "
        "sleep 0.01; done"
    )
    sampler_cmd = (
        f"timeout {sampler_seconds} sh -c {shlex.quote(sampler)} "
        f"> {shlex.quote(str(ss_path))} &"
    )
    print(f"[{prefix}] starting sampler", flush=True)
    sender.cmd(sampler_cmd)
    time.sleep(1)  # Give the sampler time to start before creating the flow.

    # iperf3 creates the measured flow and selects the algorithm explicitly.
    iperf_cmd = (
        f"iperf3 -c {peer} -C {algorithm} -t {duration} -i 0.5 -J "
        f"--logfile {shlex.quote(str(json_path))}"
    )
    print(f"[{prefix}] running iperf3 for {duration}s", flush=True)
    sender.cmd(iperf_cmd)

    # timeout is normally duration + 5 seconds, so let the sampler finish cleanly.
    time.sleep(max(0, sampler_seconds - duration))
    print(f"[{prefix}] complete", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bw", type=float, default=50)
    parser.add_argument("--delay", default="10ms")
    parser.add_argument("--buf", type=float, default=1)
    parser.add_argument("--losses", nargs="+", default=DEFAULT_LOSSES)
    parser.add_argument("--algorithms", nargs="+", choices=DEFAULT_ALGORITHMS,
                        default=DEFAULT_ALGORITHMS)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--duration", type=int, default=60)
    parser.add_argument("--sampler-seconds", type=int, default=65)
    parser.add_argument("--data-dir", type=Path, default=Path("data/e5"))
    parser.add_argument("--skip-existing", action="store_true",
                        help="skip trials whose JSON and sampler files already exist")
    args = parser.parse_args()

    if args.sampler_seconds <= args.duration:
        parser.error("--sampler-seconds must be greater than --duration")
    if args.trials < 1:
        parser.error("--trials must be positive")

    data_dir = args.data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    setLogLevel("info")

    # Outer loop: one fresh network per random-loss percentage.
    try:
        for loss in args.losses:
            net = start_network(args.bw, args.delay, loss)
            try:
                # Inner loops: all algorithms and five independent trials.
                for algorithm in args.algorithms:
                    for trial in range(1, args.trials + 1):
                        run_trial(net, data_dir, loss, algorithm, trial,
                                  args.duration, args.sampler_seconds,
                                  args.skip_existing)
            finally:
                os.system("pkill -f 'iperf3 -s' >/dev/null 2>&1")
                net.stop()
    except KeyboardInterrupt:
        print("\nInterrupted; stopping the current network.", file=sys.stderr)
        raise


if __name__ == "__main__":
    main()
