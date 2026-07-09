
from CONSTANTS import *



def get_benchmark_file_list(repro_type="logRepro"):
    if repro_type == "logRepro":
        benchmark_path = KBENCH_PATH
    elif repro_type == "c":
        benchmark_path = KBENCH_C_PATH
    else:
        raise ValueError(f"repro_type must be 'logRepro' or 'c'")
    bug_file_list = [item for item in benchmark_path.iterdir() if item.is_file()]
    print(f"Found {len(bug_file_list)} bugs in {repro_type} benchmark directory: {benchmark_path}")
    # Found 279 bugs in logRepro benchmark
    # Found 504 bugs in c benchmark
    return bug_file_list

def get_golden_subset(repro_type="logRepro"):
    if repro_type == "logRepro":
        golden_subset_path = GOLDEN_SUBSET_PATH
    elif repro_type == "c":
        golden_subset_path = GOLDEN_SUBSET_C_PATH
    else:
        raise ValueError(f"repro_type must be 'logRepro' or 'c'")
    golden_subset_data = json.load(open(golden_subset_path, "r", encoding="utf-8"))['bugs']

    print(f"Found golden subset with {len(golden_subset_data)} bugs from in {repro_type} benchmark directory: {golden_subset_path}")
    # Found golden subset with 279 bugs from in logRepro benchmark
    # Found golden subset with 513 bugs from in c benchmark # 504个有用的
    new_dict = {}
    for item in golden_subset_data:
        new_dict[item['id']] = item

    return new_dict


