#!/usr/bin/env python3
"""Automate the E6 late-flow fairness experiment.

The default experiment is:
    snd0 starts at t=0 and runs for 60 seconds.
    snd1 starts at t=20 and runs for 40 seconds.
    Both flows use the same algorithm and the same RTT.

Run a clean E6 experiment with:
    sudo python3 e6_scripts/e6_automation.py --algorithms reno cubic bbr --trials 10

Results are written to data/e6 by default.
"""
import argparse
import json
import os
import random
import shlex
import sys
import time
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_DIR))

from dumbbell import Dumbbell, MTU  # noqa: E402
from mininet.link import TCLink  # noqa: E402
from mininet.log import setLogLevel  # noqa: E402
from mininet.net import Mininet  # noqa: E402
from mininet.node import OVSBridge  # noqa: E402


ALGORITHMS = ["reno", "cubic", "bbr"]


def start_network(bw, delay, buf):
    """Start the fixed, no-random-loss E6 dumbbell network."""
    rtt_seconds = 2 * float(delay.removesuffix("ms")) / 1000
    bdp_packets = bw * 1_000_000 * rtt_seconds / (MTU * 8)
    queue_packets = max(1, int(buf * bdp_packets))
    print(f"\n=== BDP={bdp_packets:.0f} packets, buffer={queue_packets} packets ===", flush=True)

    topo = Dumbbell(bw=bw, delay=delay, q=queue_packets, loss=0)
    net = Mininet(topo=topo, link=TCLink, switch=OVSBridge, controller=None)
    net.start()

    for node in net.hosts + net.switches:
        for intf in node.intfNames():
            if intf != "lo":
                node.cmd(f"ethtool -K {intf} tso off gso off gro off")

    # Do not reuse cached RTT/cwnd metrics from an earlier trial.
    for host in net.hosts:
        host.cmd("sysctl -w net.ipv4.tcp_no_metrics_save=1")
        if host.name.startswith("rcv"):
            host.cmd("iperf3 -s -D")
    return net


def run_trial(
    net,
    data_dir,
    algorithm,
    trial,
    skip_existing,
    duration,
    join_delay,
    sampler_lead,
    sampler_tail,
):
    """Run one late-join trial and save raw files plus timing metadata."""
    prefix = f"e6_join_{algorithm}_t{trial}"
    paths = {
        "snd0_json": data_dir / f"{prefix}_snd0.json",
        "snd0_ss": data_dir / f"{prefix}_snd0_ss.txt",
        "snd1_json": data_dir / f"{prefix}_snd1.json",
        "snd1_ss": data_dir / f"{prefix}_snd1_ss.txt",
        "metadata": data_dir / f"{prefix}_meta.json",
    }
    if any(path.exists() for path in paths.values()):
        if skip_existing and all(path.exists() for path in paths.values()):
            print(f"[{prefix}] existing complete trial found; skipping", flush=True)
            return
        raise FileExistsError(f"refusing to overwrite existing or partial files for {prefix}")

    sender0 = net.get("snd0")
    sender1 = net.get("snd1")
    sampler0 = "while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done"
    sampler1 = "while :; do date +%s.%N; ss -tin dst 10.0.0.102:5201; sleep 0.01; done"
    sampler_timeout = duration + sampler_lead + sampler_tail + 2
    late_duration = duration - join_delay

    # Starting snd1's sampler at the join previously added a hidden one-second delay.
    print(f"[{prefix}] starting both samplers", flush=True)
    sender0.cmd(
        f"timeout {sampler_timeout:.3f} sh -c {shlex.quote(sampler0)} "
        f"> {shlex.quote(str(paths['snd0_ss'].resolve()))} &"
    )
    sender1.cmd(
        f"timeout {sampler_timeout:.3f} sh -c {shlex.quote(sampler1)} "
        f"> {shlex.quote(str(paths['snd1_ss'].resolve()))} &"
    )
    time.sleep(sampler_lead)

    print(f"[{prefix}] starting snd0 for {duration:.3f}s", flush=True)
    snd0_start_wall = time.time()
    snd0_start_mono = time.monotonic()
    sender0.cmd(
        f"iperf3 -c 10.0.0.101 -C {algorithm} -t {duration:.3f} -i 0.5 -J "
        f"--logfile {shlex.quote(str(paths['snd0_json'].resolve()))} &"
    )

    # A monotonic deadline prevents command overhead from changing the join delay.
    join_deadline = snd0_start_mono + join_delay
    print(f"[{prefix}] waiting {join_delay:.3f}s before snd1 joins", flush=True)
    time.sleep(max(0.0, join_deadline - time.monotonic()))

    print(f"[{prefix}] starting snd1 for {late_duration:.3f}s", flush=True)
    snd1_start_wall = time.time()
    snd1_start_mono = time.monotonic()
    sender1.cmd(
        f"iperf3 -c 10.0.0.102 -C {algorithm} -t {late_duration:.3f} -i 0.5 -J "
        f"--logfile {shlex.quote(str(paths['snd1_json'].resolve()))}"
    )

    time.sleep(sampler_tail)
    # iperf3 records its real process start to millisecond precision. Prefer
    # those timestamps over the command-launch estimate in the final metadata.
    snd0_iperf = json.loads(paths["snd0_json"].read_text())
    snd1_iperf = json.loads(paths["snd1_json"].read_text())
    snd0_start_measured = snd0_iperf["start"]["timestamp"]["timemillisecs"] / 1000
    snd1_start_measured = snd1_iperf["start"]["timestamp"]["timemillisecs"] / 1000
    metadata = {
        "experiment": "e6_late_join",
        "algorithm": algorithm,
        "trial": trial,
        "duration_s": duration,
        "requested_join_delay_s": join_delay,
        "actual_join_delay_s": snd1_start_measured - snd0_start_measured,
        "command_join_delay_s": snd1_start_mono - snd0_start_mono,
        "snd0_start_unix_s": snd0_start_measured,
        "snd1_start_unix_s": snd1_start_measured,
        "snd0_command_unix_s": snd0_start_wall,
        "snd1_command_unix_s": snd1_start_wall,
        "sampler_lead_s": sampler_lead,
        "sampler_tail_s": sampler_tail,
    }
    paths["metadata"].write_text(json.dumps(metadata, indent=2) + "\n")
    print(
        f"[{prefix}] complete; actual join={metadata['actual_join_delay_s']:.3f}s",
        flush=True,
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--bw", type=float, default=50)
    parser.add_argument("--delay", default="10ms")
    parser.add_argument("--buf", type=float, default=1)
    parser.add_argument("--algorithms", nargs="+", choices=ALGORITHMS, default=ALGORITHMS)
    parser.add_argument("--trials", type=int, default=5)
    parser.add_argument("--duration", type=float, default=60)
    parser.add_argument("--join-delay", type=float, default=20)
    parser.add_argument(
        "--join-jitter",
        type=float,
        default=0,
        help="uniformly vary each trial's join delay by up to this many seconds",
    )
    parser.add_argument("--seed", type=int, default=158)
    parser.add_argument("--sampler-lead", type=float, default=1)
    parser.add_argument("--sampler-tail", type=float, default=5)
    parser.add_argument("--data-dir", type=Path, default=Path("data/e6"))
    parser.add_argument("--skip-existing", action="store_true")
    args = parser.parse_args()

    if args.trials < 1:
        parser.error("--trials must be positive")
    if args.duration <= 0 or args.join_delay <= 0:
        parser.error("--duration and --join-delay must be positive")
    if args.join_jitter < 0:
        parser.error("--join-jitter cannot be negative")
    if args.join_delay - args.join_jitter <= 0:
        parser.error("--join-jitter makes the minimum join delay non-positive")
    if args.join_delay + args.join_jitter >= args.duration:
        parser.error("every join delay must be less than --duration")
    if args.sampler_lead < 0 or args.sampler_tail < 0:
        parser.error("sampler lead and tail cannot be negative")

    data_dir = args.data_dir.resolve()
    data_dir.mkdir(parents=True, exist_ok=True)
    setLogLevel("info")

    # Trial N uses the same reproducible delay for every algorithm.
    rng = random.Random(args.seed)
    join_delays = {
        trial: args.join_delay + rng.uniform(-args.join_jitter, args.join_jitter)
        for trial in range(1, args.trials + 1)
    }

    for algorithm in args.algorithms:
        net = start_network(args.bw, args.delay, args.buf)
        try:
            for trial in range(1, args.trials + 1):
                run_trial(
                    net,
                    data_dir,
                    algorithm,
                    trial,
                    args.skip_existing,
                    args.duration,
                    join_delays[trial],
                    args.sampler_lead,
                    args.sampler_tail,
                )
        finally:
            os.system("pkill -f 'iperf3 -s' >/dev/null 2>&1")
            net.stop()


if __name__ == "__main__":
    main()
