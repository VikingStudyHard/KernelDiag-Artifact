
import shutil
import os
from pathlib import Path
import subprocess
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader

import argparse
import json

if __name__ == "__main__":
    data_loader = BasicDataLoader()
    with open(INFO_DIR / "all_commit_id.json", "r") as f:
        res = json.load(f)

    parser = argparse.ArgumentParser()
    parser.add_argument("--target_path", help="输入名字")
    args = parser.parse_args()
    target_path = Path(args.target_path)
    kernel_dirs = {}
    if not target_path.exists():
        target_path.mkdir(parents=True, exist_ok=True)
    idx = 1
    for bug_id in bug_id_range:


        print(f"===================={idx}/{len(bug_id_range)}====================")
        idx += 1 
        commit_id = res[bug_id]["commit_id"]
        # copy the kernel to the target dir
        kernel_dirs[bug_id] = str(target_path / f"{commit_id}")
        if not (target_path / f"{commit_id}").exists():
            shutil.copytree(REPO_ROOT, target_path / f"{commit_id}")

            print(f"Copy kernel to {target_path / f'{commit_id}'}")
            # git checkout the commit
            os.chdir(target_path / f"{commit_id}")
            os.system("git status")
            os.system("git restore .")
            os.system("git reset --hard")
            os.system(f"git checkout {commit_id}")
            os.system("git clean -fdq")
            print(f"Checkout commit {commit_id} to {target_path / f'{commit_id}'}")
        else:
            repo_path = target_path / f"{commit_id}"
            print(f"Commit {commit_id} already exists in {repo_path}")

    # 生成/data/KernelDiag/data_old/kgym/info/kernel_dirs.json
    with open(INFO_DIR / "kernel_dirs.json", "w") as f:
        json.dump(kernel_dirs, f, indent=4)
    print(f"Save {len(kernel_dirs)} kernel_dirs to {INFO_DIR / 'kernel_dirs.json'}")
