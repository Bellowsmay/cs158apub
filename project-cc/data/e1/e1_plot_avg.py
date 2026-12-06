import re
import matplotlib.pyplot as plt
import numpy as np

#Note: only use the values that are greater than 186 (the control bytes_acked)

def parse_file(filename):
    samples = []        #The list of samples (timestamp, cwnd, bytes acked)
    sockets = []        #The list of sockets (cwnd, bytes acked) used to deiscern between data and control sockets
    time_elapsed = 0.0  #Initialize just in case
    def save_sample():
        #Once we have our socket and timestamp, save our sample to graph
        if sockets:
            #Each timestamp can have 2 sockets: data and control. Data has more bytes_acked
            data_socket = max(
                sockets,
                key=lambda s: s["bytes_acked"]
            )
            #create the sample with the timestamp and cwnd (and bytes_acked which we won't use anymore)
            samples.append({
                "timestamp": time_elapsed,
                **data_socket
            })

    with open(filename, "r") as file:
        #read the first line to get the first timestamp
        first_timestamp = float(file.readline().strip())
        #read each line int the file
        for line in file:
            line = line.strip()
            #find the timestamp. Even if the timestamp doesn't have a socket, it will be replaced by the most recent timestamp.
            if re.fullmatch(r"\d{10}\.\d+", line):
                save_sample()
                sockets = []    #clear socket list for the next timestamp so we don't pick old data/control sockets
                time_elapsed = float(line) - first_timestamp
            #find congestion window size
            cwnd = re.search(r"\bcwnd:(\d+)", line)
            #find the number of bytes acked
            acked = re.search(r"\bbytes_acked:(\d+)", line)
            #Once we find a cwnd (and subsequent bytes acked in the same line), group them as a socket. 
            if cwnd:
                sockets.append({
                    #extract the cwnd
                    "cwnd": int(cwnd.group(1)),
                    #extract the bytes acked
                    "bytes_acked": int(acked.group(1)) if acked else 0
                })
    save_sample()   #save the final sample
    timestamps = [s["timestamp"] for s in samples]
    cwnd_values = [s["cwnd"] for s in samples]
    return timestamps, cwnd_values

def calculate_statistics(algorithm):
    #store all the timestamp/cwnd pairs from all the trials
    trials = []

    # Parse all 5 trials
    for trial in range(1, 6):
        filename = f"e1_b1_{algorithm}_t{trial}_ss.txt"
        timestamps, cwnd_values = parse_file(filename)
        trials.append((timestamps, cwnd_values))

    # Find the time range shared by all 5 trials
    start_time = max(t[0][0] for t in trials)
    end_time = min(t[0][-1] for t in trials)

    # Create common timestamps every 0.1 seconds
    common_time = np.arange(start_time, end_time, 0.1)

    aligned_trials = []

    # Align each trial to the common timestamps
    for timestamps, cwnd_values in trials:
        aligned_cwnd = np.interp(
            common_time,
            timestamps,
            cwnd_values
        )

        aligned_trials.append(aligned_cwnd)

    # Calculate mean and standard deviation across trials
    mean_cwnd = np.mean(aligned_trials, axis=0)
    std_cwnd = np.std(aligned_trials, axis=0, ddof=1)

    return common_time, mean_cwnd, std_cwnd


# Calculate statistics for each algorithm
for algorithm in ["reno", "cubic", "bbr"]:
    timestamps, mean_cwnd, std_cwnd = calculate_statistics(algorithm)

    plt.errorbar(
        timestamps,
        mean_cwnd,
        yerr=std_cwnd,
        label=algorithm.upper(),
        errorevery=10,
        capsize=3
    )

plt.xlabel("Time (seconds)")
plt.ylabel("Congestion Window (packets)")
plt.title("E1: TCP Congestion Window Comparison With STD")
plt.legend()
plt.grid(True)
plt.show()
"""
trial = 5
reno_file_name = f"e1_b1_reno_t{trial}_ss.txt"
cubic_file_name = f"e1_b1_cubic_t{trial}_ss.txt"
bbr_file_name = f"e1_b1_bbr_t{trial}_ss.txt"
graph_name = f"E1: TCP Congestion Window Comparison T{trial}"

reno_time, reno_cwnd = parse_file(reno_file_name)
cubic_time, cubic_cwnd = parse_file(cubic_file_name)
bbr_time, bbr_cwnd = parse_file(bbr_file_name)

# Plot all three algorithms
plt.plot(reno_time, reno_cwnd, label="Reno")
plt.plot(cubic_time, cubic_cwnd, label="CUBIC")
plt.plot(bbr_time, bbr_cwnd, label="BBR")

plt.xlabel("Time (seconds)")
plt.ylabel("Congestion Window (packets)")
plt.title(graph_name)
plt.legend()
plt.grid(True)
plt.show()
"""
