# TCP Congestion Control Study: Reno vs CUBIC vs BBR
## E1. Single flow, cwnd(t) ----------------------------------------------------------------------------

### Hypothesis

Reno's graph will have a sawtooth pattern using AIMD (Additive Increase Multiplicative Decrease).
Cubic will have a cubic increase that tappers near the top leading into a sharp drop.
BBR will stay rather consistent in 1 range of packets sent with periodic dips.

### Setup and reproduction
The experiment used the shared dumbbell topology with one flow from `snd0` to
`rcv0`:

- bottleneck capacity: 50 Mbps
- sender access delay: 10 ms one way
- BDP: 83 packets
- bottleneck buffer: --buf 1
- algorithms: Reno, CUBIC, and BBR
- trials: 5 per algorithm and buffer size, for 15 trials total
- flow length: 60 seconds

The experiment ran in WSL2 on Windows 11 (Ubuntu 26.04.1 LTS, 6.18.33.
2-microsoft-standard-WSL2 16 CPU cores)
On a 13th Gen Intel(R) Core(TM) i7-13620H

How To Generate The Graphs From Current Data
1. Ensure all 15 json and 15 txt files are in the data\e1 folder
2. Run the script of the graph you want to generate (pre-generated graphs pngs are at in the data\e1 folder)
        ie. python project-cc\e1_scripts\e1_t1_plot.py
   There is a script for each trial and additional script that combines all the trials with standard deviation

How to Re-Generate The Data
1. Initiate your VM
2. Start the network
```bash
cd project-cc
sudo python3 ../../dumbbell.py --bw 50 --delay 10ms --buf 1
```
3. Enter the following lines, replacing the algorithm names and trial numbers accordingly.
  Enter: 
  snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e1_b1_reno_t1_ss.txt &
  Then enter the next line immediately after mininet prompts:
  snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile e1_b1_reno_t1.json

### Results
   ![Trial Average Graph](image.png)
   ![Trial 1](data/e1/T1CwndComparison.png)
   ![Trial 2](data/e1/T2CwndComparison.png)
   ![Trial 3](data/e1/T3CwndComparison.png)
   ![Trial 2](data/e1/T4CwndComparison.png)
   ![Trial 5](data/e1/T5CwndComparison.png)

### Interpretation
The overall graphical shapes of Reno, Cubic, and BBR matches our predictions.
The shapes shown in the Trial Average Graph vary due to it being an avergaing
of all the trial data. Additionally, all flows and sampling algorithms were
initiated manually, causing start and end time discrepencies between each
congestion control algorithm flow. 

All congestion control algorithms have a sharp spike in CWND (0 to 300) as they
first initiate. While this isn't expected in the lecture models, it indicates that 
all the congestion control models start by flooding the link with packets in order
to observe available bandwidth.

BBR does show very steep dips in cwnd which is normal due to it's algorithm probing different
minimum RTT and maximum bandwidth such that it can calculate it's bandwidth delay product
which it uses to adjust the cwnd.

The Reno and Cubic graphs do have noticeable bumps and imperfections which may be explained
as artifacts in the graphing program. However, Reno's bumps could also be caused by inconsistent
packet ACK delivery causing inconsistent cwnd incrementation. Furthermore, both could be caused by
slightly inconsistent round trip time (RTT) between packets.

## E2. Vary B / BDP ------------------------------------------------------------------------------------

### Hypothesis

Reno and CUBIC should fill whatever buffer provided because both keep
increasing cwnd until a packet is dropped. Their queueing delay should
grow with the buffer size and approach B / C, while utilization should stop
improving once the buffer reaches about 1 × BDP. BBR should keep the queueing
delay low at every buffer size because it doesn't wait for a loss unlike the others.

### Setup and reproduction

The experiment used the shared dumbbell topology with one flow from `snd0` to
`rcv0`:

- bottleneck capacity: 50 Mbps
- sender access delay: 10 ms one way, giving a measured minimum RTT of 20.3 ms
- BDP: 83 packets
- bottleneck buffer: 0.1, 1, and 4 × BDP
- algorithms: Reno, CUBIC, and BBR
- trials: 5 per algorithm and buffer size, for 45 trials total
- flow length: 60 seconds

The experiment ran in WSL2 on Windows 11 (Ubuntu 24.04.1 LTS, Linux kernel
6.6.87.2-microsoft-standard-WSL2) on an Intel Core i9-13900H with 20 logical
CPUs and 15 GiB of memory.

Start the network once for each buffer size (`--buf 0.1`, `1`, and `4`):

```bash
cd data/e2
sudo python3 ../../dumbbell.py --bw 50 --delay 10ms --buf 1
```

Then run each algorithm (`reno`, `cubic`, `bbr`) for trials `t1` to `t5`. For
example, Reno, trial 1, with a 1 × BDP buffer:

```
mininet> snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e2_b1_reno_t1_ss.txt &
mininet> snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile e2_b1_reno_t1.json
```

The analysis and plots were regenerated from the raw files with (run from
`project-cc`):

```bash
python3 e2_scripts/pe2_plot.py
```

### Results

The table reports mean ± sample standard deviation over five trials.
"Queueing delay" is the average of RTT − RTT_min over the whole run. "Largest
measured delay" is the single largest RTT − RTT_min in each run.

| Algorithm | Buffer (BDP) | Queueing delay (ms) | Predicted peak (ms) | Largest measured delay (ms) | Utilization U |
| --------- | ------------ | ------------------- | ------------------- | --------------------------- | ------------- |
| Reno      | 0.1          | 0.19 ± 0.00         | 2.03                | 2.10 ± 0.04                 | 0.760 ± 0.002 |
| CUBIC     | 0.1          | 0.22 ± 0.01         | 2.03                | 2.14 ± 0.27                 | 0.851 ± 0.001 |
| BBR       | 0.1          | 0.36 ± 0.01         | 2.03                | 2.66 ± 0.15                 | 0.926 ± 0.001 |
| Reno      | 1            | 10.50 ± 0.15        | 20.30               | 21.71 ± 1.26                | 0.955 ± 0.002 |
| CUBIC     | 1            | 14.82 ± 0.17        | 20.30               | 22.05 ± 2.60                | 0.956 ± 0.001 |
| BBR       | 1            | 3.46 ± 0.03         | 20.30               | 20.05 ± 0.10                | 0.936 ± 0.003 |
| Reno      | 4            | 56.34 ± 0.02        | 81.20               | 80.99 ± 0.17                | 0.955 ± 0.001 |
| CUBIC     | 4            | 65.19 ± 0.09        | 81.20               | 81.23 ± 0.44                | 0.955 ± 0.001 |
| BBR       | 4            | 3.55 ± 0.07         | 81.20               | 45.67 ± 0.17                | 0.936 ± 0.000 |

![E2 queueing delay](data/e2/e2_queueing_delay.png)

![E2 link utilization](data/e2/e2_utilization.png)

### Interpretation

Reno and CUBIC fill each buffer given, as seen from the fact
that from 1 to 4 × BDP, Reno's queueing delay rises from 10.5 to 56.3 ms
while the utilization doesn't change, and their largest measured delay reaches the
predicted B / C at every buffer size. CUBIC has a larger queueing delay than Reno
because it cuts cwnd to 70% after a loss instead of 50%. At 0.1 × BDP, the buffer is too
small, which means after each loss, the link would be mostly idle,
so Reno reaches only 0.760 utilization and CUBIC 0.851. BBR keeps its average
delay near 3.5 ms at every buffer size and keeps 0.926 utilization even at
0.1 × BDP, because it doesn't cut its rate after a loss.

To explain some deviations, the average delay is below B / C because the buffer is
only full just before a loss, and B / C predicts a peak rather than average. Utilization stops at 0.955
instead of 1 because iperf3 counts only data and not headers. BBR stops lower at 0.936 because it enters ProbeRTT
about every 10 seconds and drops cwnd to 4 packets for 200 ms (from the algorithm), which costs
about 2%. BBR's high largest delays (20 and 46 ms) likely come from its startup phase (it has exponenial growth at first)
as the average delay is much lower than the highest.

## E3. Two flows, same algorithm, different RTTs --------------------------------------------------------

### Hypothesis

When two flows with different RTTs share a bottleneck, the flow with
shorter RTT should get more throughput. With Reno, cwnd grows by about one
packet per RTT, so the throughput ratio x_0 / x_1 should be at least the RTT
ratio RTT_1 / RTT_0. CUBIC should have less of this effect because its cwnd growth
depends more on the time since the last loss.

### Setup and reproduction

The experiment used the shared dumbbell topology with two flows of the same
algorithm, `snd0` to `rcv0` and `snd1` to `rcv1`:

- bottleneck capacity: 50 Mbps
- `snd0` access delay: 10 ms one way (20 ms configured RTT)
- `snd1` access delay: 40 ms one way (80 ms configured RTT)
- bottleneck buffer: 1 × BDP = 83 packets
- algorithms: Reno and CUBIC
- trials: 5 per algorithm, for 10 trials total
- flow length: 60 seconds, with both flows started together

The experiment ran in WSL2 on Windows 11 (Ubuntu 24.04.1 LTS, Linux kernel
6.6.87.2-microsoft-standard-WSL2) on an Intel Core i9-13900H with 20 logical
CPUs and 15 GiB of memory.

Start the network once:

```bash
cd data/e3
sudo python3 ../../dumbbell.py --bw 50 --delay 10ms --delay1 40ms --buf 1
```

Then run `reno` and `cubic` for trials `t1` to `t5`. For example, Reno,
trial 1:

```
mininet> snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e3_d40_reno_t1_snd0_ss.txt &
mininet> snd1 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.102:5201; sleep 0.01; done' > e3_d40_reno_t1_snd1_ss.txt &
mininet> snd1 iperf3 -c 10.0.0.102 -C reno -t 60 -i 0.5 -J --logfile e3_d40_reno_t1_snd1.json &
mininet> snd0 iperf3 -c 10.0.0.101 -C reno -t 60 -i 0.5 -J --logfile e3_d40_reno_t1_snd0.json
```

The analysis and plots were regenerated from the raw files with (run from
`project-cc`):

```bash
python3 e3_scripts/pe3_plot.py data/e3/e3_d40_reno_t1_snd0_ss.txt
python3 e3_scripts/pe3_plot.py data/e3/e3_d40_cubic_t1_snd0_ss.txt
```

### Results

The table reports mean ± sample standard deviation over five trials. The
Jain's index row is read from the plots.

| Result                          | Reno               | CUBIC              |
| ------------------------------- | ------------------ | ------------------ |
| RTT_0 (ms)                      | 30.44 ± 0.16       | 33.77 ± 0.49       |
| RTT_1 (ms)                      | 90.53 ± 0.33       | 92.93 ± 1.86       |
| RTT ratio, RTT_1 / RTT_0        | 2.974 ± 0.006      | 2.752 ± 0.021      |
| **Throughput ratio, x_0 / x_1** | **3.413 ± 0.596**  | **1.795 ± 0.278**  |
| Jain's index (line in the plot) | about 0.72 to 0.85 | about 0.87 to 0.96 |

The per-trial Reno throughput ratios were 2.42, 3.57, 3.56, 3.48, and 4.03.

![E3 Reno fairness](data/e3/e3_d40_reno_jain_fairness.png)

![E3 CUBIC fairness](data/e3/e3_d40_cubic_jain_fairness.png)

### Interpretation

The flow with shorter RTT wins in both algorithms, but the gap is much smaller in CUBIC.
Reno's throughput ratio (3.41) is close to its RTT ratio (2.97), because Reno grows cwnd by about one
packet per RTT (congestion avoidance). CUBIC's ratio (1.80) is below its RTT ratio (2.75), because
its cwnd grows with the time since the last loss rather than per RTT.
Neither Jain's index plot has a trend towards 1 because the RTT difference is always there.

For one deviation, you'd expect an RTT ratio of 4 because snd1's delay is 4 times snd0's, but the measured ratio is about 3.
This may be because both flows also wait ~10ms in the shared queue, which adds proportionally more to the short RTT
than to the long one. If both flows see the same loss rate, the model predicts x_0 / x_1 = RTT_1 / RTT_0, and Reno's throughput ratio (3.41) is close to its RTT ratio (2.97).
The drop-tail queue can lead to synchronized loses which means the ratio would approach 2.974² ≈ 8.8. We didn't see this likely because the flows usually lost packets at different times, and
this timing of when packets are lost between flows explains the variability of the throughput ratios in Reno across trials.

## E4. BBR vs CUBIC --------------------------------------------------------------------------------------

### Hypothesis

When a BBR flow and CUBIC flow share the bottleneck, BBR should be come up on top
with small buffers, because CUBIC cuts cwnd after every loss and BBR doesn't.
With larger buffers, CUBIC should be able to win, because it can fill the
queue while BBR limits how much data it keeps in flight.

### Setup and reproduction

The experiment used the shared dumbbell topology with BBR from `snd0` to `rcv0`
and CUBIC from `snd1` to `rcv1`:

- bottleneck capacity: 50 Mbps
- access delay: 10 ms one way for both senders, giving a minimum RTT of about
  20 ms
- bottleneck buffer: 0.1, 1, and 4 × BDP (8, 83, and 333 packets)
- trials: 5 per buffer size, for 15 trials total
- flow length: 60 seconds, with both flows started together

The experiment ran in WSL2 on Windows 11 (Ubuntu 24.04.1 LTS, Linux kernel
6.6.87.2-microsoft-standard-WSL2) on an Intel Core i9-13900H with 20 logical
CPUs and 15 GiB of memory.

Start the network once for each buffer size (`--buf 0.1`, `1`, and `4`):

```bash
cd data/e4
sudo python3 ../../dumbbell.py --bw 50 --delay 10ms --buf 1
```

Then run trials `t1` to `t5`. For example, trial 1 with a 1 × BDP buffer:

```
mininet> snd0 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.101:5201; sleep 0.01; done' > e4_b1_bbr_t1_snd0_ss.txt &
mininet> snd1 timeout 65 sh -c 'while :; do date +%s.%N; ss -tin dst 10.0.0.102:5201; sleep 0.01; done' > e4_b1_cubic_t1_snd1_ss.txt &
mininet> snd1 iperf3 -c 10.0.0.102 -C cubic -t 60 -i 0.5 -J --logfile e4_b1_cubic_t1_snd1.json &
mininet> snd0 iperf3 -c 10.0.0.101 -C bbr -t 60 -i 0.5 -J --logfile e4_b1_bbr_t1_snd0.json
```

The analysis and plots were regenerated from the raw files with (run from
`project-cc`):

```bash
python3 e4_scripts/pe4_plot.py
```

### Results

The table reports mean ± sample standard deviation over five trials.
Throughput is in Mbps.

| Buffer (BDP) | BBR (Mbps)   | CUBIC (Mbps) | BBR share     | CUBIC share   | Jain's index  |
| ------------ | ------------ | ------------ | ------------- | ------------- | ------------- |
| 0.1          | 44.96 ± 0.09 | 1.36 ± 0.04  | 0.971 ± 0.001 | 0.029 ± 0.001 | 0.530 ± 0.001 |
| 1            | 41.78 ± 0.38 | 5.28 ± 0.40  | 0.888 ± 0.008 | 0.112 ± 0.008 | 0.625 ± 0.010 |
| 4            | 19.69 ± 1.14 | 28.61 ± 1.20 | 0.408 ± 0.024 | 0.592 ± 0.024 | 0.966 ± 0.018 |

![E4 throughput share](data/e4/e4_throughput_share.png)

![E4 fairness](data/e4/e4_jain_fairness.png)

### Interpretation

BBR has 97% of the throughput at 0.1 × BDP and 89% at 1 × BDP. With a small buffer, CUBIC cuts cwnd after every
loss and stays small, while BBR does not slow down for loss and can keep up to
about 2 × BDP in flight (from the algorithm). At 4 × BDP, the buffer is large enough for CUBIC to fill,
while BBR limits its data in flight, so CUBIC wins with 59%. Jain's index shows the same pattern, as 0.530 at 0.1 × BDP is close to 0.5, which means one flow dominates, and it rises to 0.625 at 1 × BDP and 0.966 at 4 × BDP, where the split is nearly even.

BBR keeps 2 × (link speed × minimum RTT) in flight with lowest RTT it saw in the last 10 seconds. When running BBR by itself E2, BBR used the true minimum RTT of about 20 ms. However in this experiment, CUBIC keeps the queue full, so BBR's minimum RTT may be higher, which leads to more data in flight, which may explain why still BBR gets ~41% of the throughput at 4 × BDP.
Line 2 runs in the foreground, so the prompt returns when the flow ends. When it does, look at what you recorded:

```
mininet> sh head -20 demo_ss.txt
mininet> sh grep -o 'cwnd:[0-9]*' demo_ss.txt | head -40
mininet> sh python3 -c "import json; d = json.load(open('demo.json')); print([round(i['sum']['bits_per_second'] / 1e6, 1) for i in d['intervals']])"
mininet> exit
```

- `demo_ss.txt` holds a timestamp line, then the `ss` output: `cwnd:` (packets), `rtt:` (ms), `bytes_acked:`, and more.
- **Each sample shows two connections.** `iperf3` opens a control connection to port 5201 next to the data connection. The data connection is the one with the much larger `bytes_acked:`. Only its cwnd is interesting.
- `demo.json` holds one throughput value per 0.5 s interval, which the last command prints in Mbps.

## E5. Random (non-congestion) loss -----------------------------------------------------------------------

### Hypothesis

Random packet loss should reduce Reno and CUBIC throughput substantially because
both algorithms interpret loss as a sign of congestion. BBR should degrade less
because it estimates bottleneck bandwidth and round-trip propagation time rather
than using every loss as a congestion signal. Reno should be closest to the
Mathis throughput model.

### Setup and reproduction

The experiment used the shared dumbbell topology with one flow from `snd0` to
`rcv0`:

- bottleneck capacity: 50 Mbps
- sender access delay: 10 ms one way, giving approximately 20 ms minimum RTT
- bottleneck buffer: 1 × BDP = 83 packets
- random loss: applied only to data packets leaving `s1` toward `s2`
- algorithms: Reno, CUBIC, and BBR
- loss settings: `0.01`, `0.1`, `0.5`, `1`, and `2` percent
- trials: 5 per algorithm and loss setting, for 75 trials total

Run E5 inside the Multipass VM. From `project-cc` on the Mac, copy the shared
topology and E5 automation script into the VM:

```bash
multipass exec cc -- mkdir -p /home/ubuntu/e5_scripts
multipass transfer dumbbell.py cc:/home/ubuntu/dumbbell.py
multipass transfer e5_scripts/e5_automation.py cc:/home/ubuntu/e5_scripts/e5_automation.py
```

The VM environment was Multipass on an Apple Silicon Mac: Ubuntu 26.04.1 LTS,
Linux kernel 7.0.0-43-generic, 2 vCPUs, 4 GB RAM, and a 10 GB disk. CPU-awake
loops were left running during Mininet experiments to keep emulated timers
stable.

The automated collection command inside the VM is:

```bash
sudo python3 e5_scripts/e5_automation.py --skip-existing
```

When it finishes, copy the generated E5 data back to the repository from the
Mac:

```bash
multipass transfer --recursive cc:data/e5 project-cc/data/
```

The analysis and plot were regenerated from the raw files with:

```bash
python3 project-cc/e5_scripts/e5_analysis.py
```


Outputs are written to project-cc/data/e5/:
    e5_results.csv
    e5_throughput.png

### Results

The table reports mean ± sample standard deviation over five trials. Throughput
is in Mbps. The loss percentage is converted to probability using
`p = loss_percent / 100`.

| Loss (%) |      p |         Reno |        CUBIC |          BBR | Mathis prediction |
| -------: | -----: | -----------: | -----------: | -----------: | ----------------: |
|     0.01 | 0.0001 | 43.54 ± 1.27 | 46.66 ± 0.56 | 45.84 ± 0.49 |             49.37 |
|      0.1 |  0.001 | 22.72 ± 1.02 | 22.07 ± 0.40 | 46.07 ± 0.31 |             21.73 |
|      0.5 |  0.005 |  9.45 ± 0.48 |  8.90 ± 0.37 | 45.36 ± 0.54 |              9.51 |
|        1 |   0.01 |  6.50 ± 0.33 |  5.97 ± 0.23 | 46.44 ± 0.34 |              6.61 |
|        2 |   0.02 |  4.59 ± 0.12 |  3.91 ± 0.25 | 46.13 ± 0.09 |              4.62 |

![E5 throughput under random loss](data/e5/e5_throughput.png)

### Mathis model

For each trial, the Mathis prediction was calculated as

```text
x = (MSS / RTT) × sqrt(3 / (2p))
```

with MSS and RTT taken from that trial's data-socket sampler measurements. MSS
was 1448 bytes in the collected traces. The prediction was capped at 50 Mbps,
because the bottleneck cannot deliver more than its configured capacity.

### Interpretation

The results support the hypothesis. At the smallest loss probability, all three
algorithms remain close to the 50 Mbps bottleneck limit. As random loss
increases, Reno and CUBIC throughput falls rapidly: at `p = 0.02`, Reno falls
to about 4.6 Mbps and CUBIC to about 3.9 Mbps. BBR remains near 46 Mbps across
all tested loss rates.

Reno is close to the Mathis prediction at the larger loss probabilities. The
match is not exact because Mathis is an idealized Reno model; the measured RTT
includes queueing delay, and the Linux TCP implementation also includes
retransmission timers, duplicate acknowledgments, and other implementation
effects. CUBIC does not need to match Mathis because Mathis models Reno-like
loss response, while BBR is based primarily on bandwidth and propagation-delay
estimation.

## E6. Late flow join and fairness convergence

### Research question

When a second TCP flow using the same congestion-control algorithm joins an
existing flow 20 seconds late, how quickly do the two flows converge to a fair
bandwidth split?

Each trial uses two flows with the same algorithm:

```text
snd0 → rcv0: starts at t = 0 s
snd1 → rcv1: starts at t = 20 s
```

The sender and receiver names identify endpoints. They are not different
congestion-control algorithms. Each trial uses the same algorithm on both
flows: Reno/Reno, CUBIC/CUBIC, or BBR/BBR.

### Hypothesis

The late flow should initially receive less bandwidth because the first flow
already has an established congestion window. Reno, CUBIC, and BBR may
converge at different speeds because they respond differently to queueing,
loss, pacing, and congestion-window changes.

### Setup and reproduction

The clean confirmation experiment used:

- shared dumbbell topology from `dumbbell.py`
- bottleneck capacity: 50 Mbps
- one-way link delay: 10 ms, giving approximately 20 ms base RTT
- buffer: 1 × BDP = 83 packets
- configured random loss: 0%
- flow duration: 60 seconds
- late-flow join time: 20 seconds
- algorithms: Reno, CUBIC, and BBR
- trials: 10 per algorithm, 30 trials total

The automation starts both TCP-state samplers before the experiment, starts
`snd0`, waits for a monotonic 20-second deadline, and then starts `snd1`. Each
trial stores metadata containing the measured `iperf3` start times.

From `project-cc` on the Mac, create the VM folder and copy the E6 automation
script into the VM:

```bash
multipass exec cc -- mkdir -p /home/ubuntu/e6_scripts
multipass transfer e6_scripts/e6_automation.py cc:/home/ubuntu/e6_scripts/e6_automation.py
```

Then run the collection inside the Multipass VM with:

```bash
sudo python3 e6_scripts/e6_automation.py \
  --algorithms reno cubic bbr \
  --trials 10 \
  --duration 60 \
  --join-delay 20
```

When it finishes, copy the generated E6 data to the repository from the Mac:

```bash
multipass transfer --recursive cc:data/e6 project-cc/data/
```

Then analyze the copied data on the Mac:

```bash
python3 project-cc/e6_scripts/e6_analysis.py --data-dir project-cc/data/e6
```
The default input/output directory is project-cc/data/e6.


### Results

| Algorithm | Trials | 95% convergence | 100% convergence | Mean stable Jain fairness |
|---|---:|---:|---:|---:|
| Reno | 10 | 3.00 s | 6.30 s | 0.972 |
| CUBIC | 10 | 3.80 s | 8.45 s | 0.972 |
| BBR | 10 | 3.40 s | 6.45 s | 0.965 |

Convergence is measured two ways: the first time the one-second Jain fairness
value reaches 95% of the trial's final stable fairness, and the first time it
reaches 100%, with either condition required to hold for three consecutive
windows.
The stable fairness values are close for all three algorithms, so the main
difference is how quickly the late flow catches up.

Stable fairness is the average Jain fairness over the final 20 one-second
windows of each trial.

The first-second averages for the late `snd1` flow were:

| Metric | Reno | CUBIC | BBR |
|---|---:|---:|---:|
| Throughput | 19.1 Mbps | 12.5 Mbps | 38.3 Mbps |
| `cwnd` | 47.9 packets | 34.0 packets | 144.4 packets |
| RTT | 31.9 ms | 33.4 ms | 39.0 ms |

Before the join, the established flows had similar congestion windows:

| Metric for `snd0`, 15–20 s | Reno | CUBIC | BBR |
|---|---:|---:|---:|
| `cwnd` | 126.1 packets | 132.4 packets | 199.5 packets |
| RTT | 32.1 ms | 32.6 ms | 30.2 ms |
| Throughput | 46.7 Mbps | 46.8 Mbps | 47.0 Mbps |

![E6 fairness after a late flow joins](data/e6/e6_fairness.png)

![E6 throughput after a late flow joins](data/e6/e6_throughput.png)

![E6 congestion window after a late flow joins](data/e6/e6_cwnd.png)

### Interpretation

The new 30-trial run shows a modest and variable difference between the
algorithms. CUBIC had the slowest convergence under both definitions. At the
95% threshold, CUBIC took 3.80 seconds on average; at the 100% threshold, it
took 8.45 seconds. All three algorithms ended with
high stable fairness, approximately 0.97–0.98.

During the first second after joining, the CUBIC late flow had the lowest
throughput and congestion window, while BBR had the highest. This is consistent
with the established flow's state at the join affecting how much room the new
flow initially has. CUBIC's less aggressive multiplicative reduction may also
allow an established flow to retain more of its window after congestion, which
is a plausible contributor to slower catch-up. However, the pre-join
measurements do not show CUBIC's established flow dramatically overloading the
link: its throughput, RTT, and `cwnd` were close to Reno's. Therefore, the data
does not prove that one mechanism alone caused the difference.

BBR was reasonably close to Reno in convergence time and had the highest stable
fairness in this run, although its first-second late-flow throughput and `cwnd`
were much higher. This is consistent with BBR using a model-based, paced
sending strategy rather than relying primarily on loss-driven window growth.
The experiment supports modest differences in convergence speed, not a claim
that one algorithm always dominates.
