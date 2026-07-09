import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
# from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
# from Utils.Instance import load_bug_from_json
from Utils.save_to_json import CompactJSONEncoder
from evaluation.get_metrics import print_metrics, record_rankings
from RootCauseEvidenceGraph.parsing_agent_output import main_parsing_for_file_level, main_parsing_for_method_level

def extract_from_buggy_start(lines):
    buggy_start = -1
    for i in range(len(lines)):
        if "BUGGY_FILE" in lines[i]:
            buggy_start = i
            break
    
    if buggy_start == -1:
        print(f"[ERROR] No `BUGGY_FILE` section found in {explanation_file}")
        return {}
    
    buggy_files = {}
    
    for line in lines[buggy_start + 1:]:
        # 遇到其他部分标记时停止解析
        if line.strip().startswith('['):
            break
        
      
        matches_only_file = re.findall(r'[\+]{0,1}(\d+)\.\s*([^\s-]+)', line.strip())
        for idx, buggy_file in matches_only_file:
            if idx in {'1', '2', '3', '4', '5', '6', '7', '8', '9', '10'}:
                if idx not in buggy_files:
                    if len(buggy_file) > 3:
                        buggy_files[idx] = [buggy_file, []]
    
    for idx in {'1', '2', '3', '4', '5', '6', '7', '8', '9', '10'}:
        if idx not in buggy_files:
            buggy_files[idx] = ["", []]
    
    return buggy_files

def extract_for_method(lines):
    buggy_start = -1
    for i in range(len(lines)):
        if "BUGGY_METHOD" in lines[i]:
            buggy_start = i
            break
    
    if buggy_start == -1:
        print(f"[ERROR] No `BUGGY_METHOD` section found in {explanation_file}")
        return {}
    buggy_files = {}
    
    for line in lines[buggy_start + 1:]:
        # 遇到其他部分标记时停止解析
        if line.strip().startswith('['):
            break
        
      
        matches_only_file = re.findall(r'[\+]{0,1}(\d+)\.\s*([^\s\(-]+)', line.strip())
        for idx, buggy_file in matches_only_file:
            if idx in {'1', '2', '3', '4', '5', '6', '7', '8', '9', '10'}:
                if idx not in buggy_files:
                    if len(buggy_file) > 3:
                        buggy_files[idx] = [buggy_file, []]
    
    for idx in {'1', '2', '3', '4', '5', '6', '7', '8', '9', '10'}:
        if idx not in buggy_files:
            buggy_files[idx] = ["", []]
    
    return buggy_files

def main_parsing_for_file_level_for_no_agent(bug_id_range, case_name, RCA_LEVEL):
    data_loader = BasicDataLoader()
    parsed_result_dir = data_loader.get_parsed_result_dir_for_RCA_level(RCA_LEVEL)

    res_file =  parsed_result_dir / (f"{case_name}.json")

    res = {}
    s = 0

    for bug_id in bug_id_range:
        output_json_file = data_loader.no_agent_output_dir / case_name / f"{bug_id}.json"
        with open(output_json_file, 'r') as f:
            lines = json.load(f)["answer"].splitlines()
            buggy_files = extract_from_buggy_start(lines)
            if len(buggy_files) > 0:
                res[bug_id] = buggy_files
                s += 1
            else:
                print(f"[ERROR] No buggy files found in {output_json_file}")
    

    with open(res_file, 'w') as f:
        f.write(CompactJSONEncoder().encode(res))
    print(f"Successfully extracted buggy methods to JSON {res_file}.")
    print(f"Total {len(res)} logs processed.")
    print(f"Total {s} logs with buggy methods found.")

def main_parsing_for_method_level_for_no_agent(bug_id_range, case_name, RCA_LEVEL):
    data_loader = BasicDataLoader()
    parsed_result_dir = data_loader.get_parsed_result_dir_for_RCA_level(RCA_LEVEL)

    res_file =  parsed_result_dir / (f"{case_name}.json")

    res = {}
    s = 0

    for bug_id in bug_id_range:
        output_json_file = data_loader.no_agent_output_dir / case_name / f"{bug_id}.json"
        with open(output_json_file, 'r') as f:
            lines = json.load(f)["answer"].splitlines()
            buggy_files = extract_for_method(lines)
            if len(buggy_files) > 0:
                res[bug_id] = buggy_files
                s += 1
            else:
                print(f"[ERROR] No buggy files found in {output_json_file}")
    

    with open(res_file, 'w') as f:
        f.write(CompactJSONEncoder().encode(res))
    print(f"Successfully extracted buggy methods to JSON {res_file}.")
    print(f"Total {len(res)} logs processed.")
    print(f"Total {s} logs with buggy methods found.")



if __name__ == "__main__":
    # case_name = "diag-FILE_no_agent"
    case_name = "diag-METHOD_no_agent"
    
    if "FILE" in case_name:
        RCA_LEVEL = "FILE" 
    elif "METHOD" in case_name:
        RCA_LEVEL = "METHOD"
    else:
        print(f"[ERROR] Invalid RCA_LEVEL: {RCA_LEVEL}")
        exit(1)
    
    if RCA_LEVEL == "FILE":
        main_parsing_for_file_level_for_no_agent(bug_id_range, case_name, RCA_LEVEL)
    elif RCA_LEVEL == "METHOD":
        main_parsing_for_method_level_for_no_agent(bug_id_range, case_name, RCA_LEVEL)
    else:
        print(f"[ERROR] Invalid RCA_LEVEL: {RCA_LEVEL}")
        exit(1)

    print_metrics(case_name, RCA_LEVEL, bug_id_range)
    # record_rankings(case_name, RCA_LEVEL, bug_id_range)

    

