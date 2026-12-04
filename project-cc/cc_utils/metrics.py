import numpy as np

SLOW_START = 5.0  #ignore slow start time for steady-state throughput
INTERVAL = 0.5    

# mean and std, use N-1 cause using sample dataset(degree of freedom)
def mean_std(values, axis=None):
    return np.mean(values, axis=axis), np.std(values, axis=axis, ddof=1)

# Average time spent in the queue (ms).
# RTT_min is the delay with an empty queue, so the rest is queueing.
def queueing_delay(rtts, rtt_min):
    valid_rtts = rtts[~np.isnan(rtts)]
    return np.mean(valid_rtts - rtt_min)

# ink utilization U = x / C,  C converted from Mbps to bits/s
def utilization(throughput_bps, bw_mbps):
    return throughput_bps / (bw_mbps * 1000000)

# Delay of a full buffer (ms): B / C = buf x RTT_min
def predicted_peak_delay(buf, rtt_min):
    return buf * rtt_min

# J = (x0 + x1)^2 / (2 (x0^2 + x1^2)) 
def jain_index(rates0, rates1, window=10):
    result = []
    # stop at the last full window 
    for i in range(min(len(rates0), len(rates1)) - window + 1):
        # average throughput in this window
        x0 = np.mean(rates0[i:i + window])
        x1 = np.mean(rates1[i:i + window])
        result.append((x0 + x1) ** 2 / (2 * (x0 ** 2 + x1 ** 2)))
    return np.array(result)
