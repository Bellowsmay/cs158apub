# Read the two raw file types: ss sampler text and iperf3 JSON
import json
import re

import numpy as np

TIMESTAMP_RE = re.compile(r"^\d{10}\.\d+$")
CWND_RE = re.compile(r"\bcwnd:(\d+)")
RTT_RE = re.compile(r"\brtt:([\d.]+)/")  # the \b skips minrtt:
ACKED_RE = re.compile(r"\bbytes_acked:(\d+)")

# read one line from sampler txt and return (bytes_acked, cwnd, rtt).
def parse_socket(line):
    cwnd = CWND_RE.search(line)
    if not cwnd:
        return None

    rtt = RTT_RE.search(line)
    acked = ACKED_RE.search(line)
    return (int(acked.group(1)) if acked else 0, int(cwnd.group(1)), float(rtt.group(1)) if rtt else np.nan)

# read one sampler file and return times, cwds, and rtts 
def parse_trace(filename, min_acked=0):
    samples = []
    sockets = []       
    first_time = None  
    time = None        

    # store the data socket of the sample that just ended
    def save_sample():
        if sockets:
            # compare bytes_acked, which is the first value
            _, cwnd, rtt = max(sockets, key=lambda s: s[0])
            samples.append((time, cwnd, rtt))

    with open(filename) as file:
        for raw_line in file:
            line = raw_line.strip()

            # a timestamp ends the previous sample and starts a new one
            if TIMESTAMP_RE.fullmatch(line):
                save_sample()
                sockets = []
                timestamp = float(line)
                if first_time is None:
                    first_time = timestamp
                time = timestamp - first_time
                continue

            # any other line may hold socket details
            socket = parse_socket(line)
            if socket and socket[0] >= min_acked:
                sockets.append(socket)

    # the last sample has no timestamp after it
    save_sample()

    # ex use: times, cwnds, rtts = parse_trace("e3_d40_reno_t1_snd0_ss.txt")
    times, cwnds, rtts = zip(*samples)
    return np.array(times), np.array(cwnds), np.array(rtts)


# read iperf3 json and return the throughput of each interval 
def parse_throughput(filename, skip=0):
    with open(filename) as file:
        data = json.load(file)

    rates = [interval["sum"]["bits_per_second"] for interval in data["intervals"]
             if interval["sum"]["start"] >= skip]
    return np.array(rates)
