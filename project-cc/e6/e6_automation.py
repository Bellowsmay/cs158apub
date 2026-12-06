#!/usr/bin/env python3
"""Automate the E6 late-flow fairness experiment.

The experiment is:
    snd0 starts at t=0 and runs for 60 seconds.
    snd1 starts at t=20 and runs for 40 seconds.
    Both flows use the same algorithm and the same RTT.

Run a one-trial pilot with:
    sudo python3 e6_automation.py --algorithms reno --trials 1

Run all three algorithms and five trials with:
    sudo python3 e6_automation.py --skip-existing
"""
import argparse
import os
import shlex
import sys
import time
from pathlib import Path


# This file is in project-cc/e6; dumbbell.py is one directory above it.
PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from dumbbell import Dumbbell, MTU  # noqa: E402
from mininet.link import TCLink  # noqa: E402
from mininet.log import setLogLevel  # noqa: E402
from mininet.net import Mininet  # noqa: E402
from mininet.node import OVSBridge  # noqa: E402


ALGORITHMS = ["reno", "cubic", "bbr"]


def start_network(bw, delay, buf):
    """Start the fixed, no-loss E6 dumbbell network."""
    rtt_seconds = 2 * float(delay.removesuffix("ms")) / 1000
    bdp_packets = bw * 1_000_000 * rtt_seconds / (MTU * 8)
    queue_packets = max(1, int(buf * bdp_packets))
    print(f"\n=== BDP={bdp_packets:.0f} packets, buffer={queue_packets} packets ===", flush=True)

    # No delay1: snd0 and snd1 intentionally have the same RTT.
    topo = Dumbbell(bw=bw, delay=delay, q=queue_packets, loss=0)
    net = Mininet(topo=topo, link=TCLink, switch=OVSBridge, controller=None)
    net.start()

    # Disable offloads so packet queues and ss measurements are meaningful.
    for node in net.hosts + net.switches:
        for intf in node.intfNames():
            if intf != "lo":
                node.cmd(f"ethtool -K {intf} tso off gso off gro off")

    # Prevent cached TCP metrics from leaking between trials; start receivers.
    for host in net.hosts:
        host.cmd("sysctl -w net.ipv4.tcp_no_metrics_save=1")
        if host.name.startswith("rcv"):
            host.cmd("iperf3 -s -D")
    return net


def run_trial(net, data_dir, algorithm, trial, skip_existing):
    """Run one late-join trial and save four raw files."""
    prefix = f"e6_join_{algorithm}_t{trial}"
    paths = {
        "snd0_json": data_dir / f"{prefix}_snd0.json",
        "snd0_ss": data_dir / f"{prefix}_snd0_ss.txt",
        "snd1_json": data_dir / f"{prefix}_snd1.json",
        "snd1_ss": data_dir / f"{prefix}_snd1_ss.txt",
    }
    if any(path.exists() for path in paths.values()):
        if skip_existing and all(path.exists() for path in paths.values()):
            print(f"[{prefix}] existing files found; skipping", flush=True)
            return
        raise FileExistsError(f"refusing to overwrite partial trial files for {prefix}")

    sender0 = net.get("snd0")
    sender1 = net.get("snd1")

    sampler0 = "while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done"
    sampler1 = "while :; do date +%s.%N; ss -tin dst 10.0.0.102:5201; sleep 0.01; done"

    # Start snd0's sampler and flow at experiment time zero.
    print(f"[{prefix}] starting snd0 sampler and flow", flush=True)
    sender0.cmd(
        f"timeout 65 sh -c {shlex.quote(sampler0)} > {shlex.quote(str(paths['snd0_ss'].resolve()))} &"
    )
    time.sleep(1)
    sender0.cmd(
        f"iperf3 -c 10.0.0.101 -C {algorithm} -t 60 -i 0.5 -J "
        f"--logfile {shlex.quote(str(paths['snd0_json'].resolve()))} &"
    )

    # Wait while snd0 runs alone. Its background flow continues during this wait.
    print(f"[{prefix}] waiting 20s before late snd1 joins", flush=True)
    time.sleep(20)

    # Start snd1 at t=20s. Its 40-second flow ends with snd0 at t=60s.
    print(f"[{prefix}] starting late snd1 sampler and flow", flush=True)
    sender1.cmd(
        f"timeout 45 sh -c {shlex.quote(sampler1)} > {shlex.quote(str(paths['snd1_ss'].resolve()))} &"
    )
    time.sleep(1)
    sender1.cmd(
        f"iperf3 -c 10.0.0.102 -C {algorithm} -t 40 -i 0.5 -J "
        f"--logfile {shlex.quote(str(paths['snd1_json'].resolve()))}"
    )

    # Both samplers have a five-second tail after the flows finish.
    time.sleep(5)
    print(f"[{prefix}] complete", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bw", type=float, default=50)
    parser.add_argument("--delay", default="10ms")
    parser.add_argument("--buf", type=float, default=1)
    parser.add_argument("--algorithms", nargs="+", choices=ALGORITHMS, default=ALGORITHMS)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--data-dir", type=Path, default=Path("data/e6"))
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args()

    if args.trials < 1:
        parser.error("--trials must be positive")
    data_dir = args.data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    setLogLevel("info")

    for algorithm in args.algorithms:
        net = start_network(args.bw, args.delay, args.buf)
        try:
            for trial in range(1, args.trials + 1):
                run_trial(net, data_dir, algorithm, trial, args.skip_existing)
        finally:
            os.system("pkill -f 'iperf3 -s' >/dev/null 2>&1")
            net.stop()


if __name__ == "__main__":
    main()
