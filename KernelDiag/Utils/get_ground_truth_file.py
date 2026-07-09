
import sys
sys.path.extend([".", ".."])
from CONSTANTS import *
from Utils.Instance import load_bug_from_json
from collections import Counter
from preprocess.BasicDataLoader import BasicDataLoader
from Utils.Instance import get_modified_functions_from_diff

def get_ground_truth_file(bug_id_range):
    data_loader = BasicDataLoader()
    res = {}
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir(), desc="Processing bugs", unit="bug"):
        if bug_path.stem in bug_id_range:
            if bug_path.is_file():
                kernel_bug = load_bug_from_json(bug_path)
                res[bug_path.stem] = list(kernel_bug.modified_functions_from_diff.keys())

    with open(data_loader.info_dir / "ground_truth_file.json", "w") as f:
        json.dump(res, f, indent=4)


def get_ground_truth_method():
    data_loader = BasicDataLoader()
    res = {}
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir(), desc="Processing bugs", unit="bug"):

        if bug_path.is_file():
            modified_functions_from_diff = get_modified_functions_from_diff(bug_path.stem)
            ground_truth_methods = set()
            for method_list in modified_functions_from_diff.values():
                ground_truth_methods.update(method_list)
            res[bug_path.stem] = list(ground_truth_methods)

    with open(data_loader.info_dir / "ground_truth_file.json", "w") as f:
        json.dump(res, f, indent=4)

def show_ex_files():
    # data_loader = BasicDataLoader()
    res = {"ex": [], "im": []}
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir(), desc="Processing bugs", unit="bug"):
        if bug_path.is_file():
            kernel_bug = load_bug_from_json(bug_path)
            res[kernel_bug.ex_or_im_file_type].append(kernel_bug.bug_id)
    
    print("file ex", len(res["ex"]))
    print("file im", len(res["im"]))
 

def show_ex_methods():
    # data_loader = BasicDataLoader()
    res = {"ex": [], "im": []}
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir(), desc="Processing bugs", unit="bug"):
        if bug_path.is_file():
            kernel_bug = load_bug_from_json(bug_path)
            res[kernel_bug.ex_or_im_method_type].append(kernel_bug.bug_id)
    
    print("method ex", len(res["ex"]))
    for i in res["ex"]:
        print(i)
    print("method im", len(res["im"]))
    for i in res["im"]:
        print(i)





 
 
 


if __name__ == "__main__":
    # get_ground_truth_method()
    # show_ex_files()
    show_ex_methods()









