# Find the files that belong to one experiment configuration.
#
# File names look like <experiment>_<setting>_<algorithm>_t<trial>[_snd<i>]
# followed by _ss.txt (sampler) or .json (iperf3).
import re
from pathlib import Path

NUM_TRIALS = 5


#   e2_b1_reno_t1_ss.txt       -> e2_b1_reno
def get_prefix(input_file):
    return re.sub(r"_t\d+(_snd\d+)?_ss$", "", Path(input_file).stem)


# e2_b1_reno -> E2, b1, RENO
def split_prefix(prefix):
    experiment, setting, algorithm = prefix.split("_")
    return experiment.upper(), setting, algorithm.upper()

# get all trial relating to a configurations
def trial_files(input_file, ending):
    prefix = get_prefix(input_file)
    return [Path(input_file).with_name(f"{prefix}_t{i}{ending}") for i in range(1, NUM_TRIALS + 1)]
