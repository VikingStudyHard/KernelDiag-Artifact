import sys
import random
import time
import hashlib
import pandas as pd
import json
import numpy as np
import logging
import re
import os, gc, math, abc, pickle, argparse, re
from pathlib import Path
from typing import List, Dict, Any, Union, Tuple, Optional
# import torch
from tqdm import tqdm
from collections import OrderedDict, defaultdict
sys.path.extend([".", ".."])
import numpy as np



# import torch
import datetime
# import torch.nn as nn
# import torch.nn.functional as F
# from torch.utils.data import TensorDataset, DataLoader
from collections import Counter

# from torch.nn.parameter import Parameter
from multiprocessing import Manager, Pool
from copy import deepcopy
from datetime import datetime


seed = 6
def default_seeding():
    print('Seeding everything...')
    random.seed(seed)  # Python random module.
    np.random.seed(seed)  # Numpy module.
    os.environ['CUDA_VISIBLE_DEVICES'] = '0'
    os.environ['PYTHONHASHSEED'] = str(seed)

    print('Seeding Finished')

default_seeding()



def GET_PROJECT_ROOT():
    # goto the root folder
    project_root = Path(__file__)
    while True:
        if project_root.name == 'KernelDiag':
            break
        else:
            project_root = project_root.parent
    return project_root


def GET_LOGS_ROOT():
    log_file_root = Path(GET_PROJECT_ROOT(), 'logs')
    if not log_file_root.exists():
        log_file_root.mkdir()
    return log_file_root


LOG_ROOT = GET_LOGS_ROOT()
PROJECT_ROOT = GET_PROJECT_ROOT()
REPO_ROOT = PROJECT_ROOT.parent / "linux-mainline-latest-1"


# ------------------------------------------------------------
# data files
# ------------------------------------------------------------

DATA_ROOT = PROJECT_ROOT / "data"
if not DATA_ROOT.exists():
    DATA_ROOT.mkdir()

reproducer_type = "logRepro"

REPRODUCER_ROOT = DATA_ROOT / reproducer_type
if not REPRODUCER_ROOT.exists():
    REPRODUCER_ROOT.mkdir()

KERNEL_BUGS_ROOT = REPRODUCER_ROOT / "kernel_bugs"
if not KERNEL_BUGS_ROOT.exists():
    KERNEL_BUGS_ROOT.mkdir()

CONFIG_DIR = REPRODUCER_ROOT / "configs_by_bug_id"


INFO_DIR = REPRODUCER_ROOT / "info"
if not INFO_DIR.exists():
    INFO_DIR.mkdir()


METHOD_INFO_DIR = REPRODUCER_ROOT / "method_info"
if not METHOD_INFO_DIR.exists():
    METHOD_INFO_DIR.mkdir()

# ------------------------------------------------------------
# SWE-AGENT
# ------------------------------------------------------------

SWE_CONFIG_YAML = PROJECT_ROOT / "RootCauseEvidenceGraph/config_yaml/"



# ------------------------------------------------------------
# bug_id_range
# ------------------------------------------------------------
BUG_ID_RANGE_DIR = REPRODUCER_ROOT / "bug_id_range"


# 所有kgym：
bug_id_range_file = "kgym_repro_all_279.txt"


with open(BUG_ID_RANGE_DIR / bug_id_range_file, "r") as f:
    lines = f.readlines()
    bug_id_range = [line.strip() for line in lines if line.strip() and not line.startswith("#")]


# ------------------------------------------------------------
# result data
# ------------------------------------------------------------

METRIC_DIR = REPRODUCER_ROOT / "metric_results"
if not METRIC_DIR.exists():
    METRIC_DIR.mkdir()


