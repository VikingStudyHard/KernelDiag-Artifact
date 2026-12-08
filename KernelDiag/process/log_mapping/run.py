
import os
import sys
sys.path.extend([".", ".."])
from CONSTANTS import *
import subprocess
from process.BasicDataLoader import BasicDataLoader



data_loader = BasicDataLoader()

for bug_id in bug_id_range:
    print(f"Processing bug_id: {bug_id}")

    subprocess.run([
        "python",
        "process/log_mapping_simple/find_logging_method.py",
        "--kernel_root",
        f"{data_loader.get_kernel_dir_with_commit_id(bug_id)}",
        "-o",
        f"{data_loader.get_logging_methods_file(bug_id)}"
    ])
    print(f"Finished processing find_logging_method bug_id: {bug_id}")

    subprocess.run([
        "python",
        "process/log_mapping_simple/get_complete_logs.py",
        "--log_set_file",
        f"{data_loader.get_logging_methods_file(bug_id)}",
        "--log_file",
        f"{data_loader.get_logging_structured_file(bug_id)}",
        "--output",
        f"{data_loader.get_logging_structured_file(bug_id)}"
    ])
    print(f"Finished processing get_complete_logs bug_id: {bug_id}")







