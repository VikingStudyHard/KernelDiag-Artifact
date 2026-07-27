import sys
sys.path.extend([".", ".."])
import shutil
import concurrent.futures
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader
from Utils.save_to_json import CompactJSONEncoder







def parsing_by_BUGGY_FILE(explanation_file):
    if not explanation_file.exists():
        print(f"[ERROR] File {explanation_file} does not exist")
        return {}

    with open(explanation_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()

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
        
        # 提取文件路径和函数名
        # 处理两种情况：
        # 1. 2. drivers/tty/vt/vt_ioctl.c (vt_ioctl, vt_k_ioctl) - Secondary Propagation
        # 2. 5. include/linux/vt_kern.h - Secondary Contributor
        
        # 先尝试匹配带函数名的情况
        matches_with_func = re.findall(r'[\+]{0,1}(\d+)\.\s*([^\s(]+)\s*\(([^\)]+)\)', line.strip())
        if matches_with_func:
            for idx, buggy_file, func_names in matches_with_func:
                if idx in {'1', '2', '3', '4', '5', '6', '7', '8', '9', '10'}:
                    if idx not in buggy_files:
                        if len(buggy_file) > 3:
                            func_name_list = [func_name.strip() for func_name in func_names.split(',')]
                            buggy_files[idx] = [buggy_file, func_name_list]
        else:
            # 再尝试匹配只有文件路径的情况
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




def parsing_by_BUGGY_METHOD(explanation_file):
    with open(explanation_file, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    buggy_start = -1
    for i in range(len(lines)):
        if "BUGGY_METHOD" in lines[i]:
            buggy_start = i
            break
    
    if buggy_start == -1:
        print(f"[ERROR] No `BUGGY_METHOD` section found in {explanation_file}")
        return {}
    
    res_buggy_method = {}

    for line in lines[buggy_start + 1:]:
        # 遇到其他部分标记时停止解析
        if line.strip().startswith('['):
            break

        # 先尝试匹配带文件名的情况
        matches_with_func = re.findall(r'[\+]{0,1}(\d+)\.\s*([^\s(]+)\s*\(([^\)]+)\)', line.strip())
        if matches_with_func:
            for idx, buggy_method, buggy_file in matches_with_func:
                if idx in {'1', '2', '3', '4', '5', '6', '7', '8', '9', '10'}:
                    if idx not in res_buggy_method:
                        res_buggy_method[idx] = [buggy_method, buggy_file]
        else:
            # 再尝试匹配只有函数名的情况
            matches_only_method = re.findall(r'[\+]{0,1}(\d+)\.\s*([^\s-]+)', line.strip())
            for idx, buggy_method in matches_only_method:
                if idx in {'1', '2', '3', '4', '5', '6', '7', '8', '9', '10'}:
                    if idx not in res_buggy_method:
                        res_buggy_method[idx] = [buggy_method, ""]


    return res_buggy_method


def main_parsing_for_file_level(diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, bug_id_range, llm_name=""):
    invalid_files = []
    data_loader = BasicDataLoader()
    parsed_result_dir = data_loader.get_parsed_result_dir_for_RCA_level("FILE")

    res = {}
    s = 0

    for bug_id in bug_id_range:
        download_dir = data_loader.get_graph_for_multi_agent(bug_id) / diagnosis_case_name / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}" / "download_dir"
        explanation_file = download_dir / "explanation.txt"
        
        buggy_files = parsing_by_BUGGY_FILE(explanation_file)
        if len(buggy_files) > 0:
            res[bug_id] = buggy_files
            s += 1
        else:
            invalid_files.append(explanation_file)
            print(f"[ERROR] No buggy files found in {explanation_file}")
    
    # delete invalid files
    # if len(invalid_files) > 0:
    #     print(f"Deleting {len(invalid_files)} invalid files...")
    #     for invalid_file in invalid_files:
    #         print(f"Deleting invalid file: {invalid_file}")
            # invalid_file.unlink()

    # output to json
    res_file =  parsed_result_dir / (f"{diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.json")
    # with open(res_file, 'w', encoding='utf-8') as f:
    #     json.dump(res, f, indent=4, ensure_ascii=False)
    with open(res_file, 'w') as f:
        f.write(CompactJSONEncoder().encode(res))
    print(f"Successfully extracted buggy files to JSON {res_file}.")
    print(f"Total {len(res)} logs processed.")
    print(f"Total {s} logs with buggy files found.")

def main_parsing_for_method_level(method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, bug_id_range, llm_name=""):

    data_loader = BasicDataLoader()
    parsed_result_dir = data_loader.get_parsed_result_dir_for_RCA_level("METHOD")

    res = {}
    s = 0

    for bug_id in bug_id_range:
        download_dir = data_loader.get_graph_for_multi_agent(bug_id) / method_diagnosis_case_name / file_diagnosis_case_name / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}" / "download_dir"
        explanation_file = download_dir / "explanation.txt"
        if not explanation_file.exists():
            print(f"[ERROR] Explanation file not found: {explanation_file}")
            continue
        buggy_methods = parsing_by_BUGGY_METHOD(explanation_file)
        if len(buggy_methods) > 0:
            res[bug_id] = buggy_methods
            s += 1
            if len(buggy_methods) != 10:
                temp = len(buggy_methods)
                for idx in {'1', '2', '3', '4', '5', '6', '7', '8', '9', '10'}:
                    if idx not in buggy_methods:
                        buggy_methods[idx] = ["", ""]
                print(f"[WARNING] Found {temp} buggy methods in {explanation_file}")
        else:
            print(f"[ERROR] No buggy method found in {explanation_file}")
    

    # output to json
    res_file =  parsed_result_dir / (f"{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.json")
    with open(res_file, 'w') as f:
        f.write(CompactJSONEncoder().encode(res))
    print(f"Successfully extracted buggy methods to JSON {res_file}.")
    print(f"Total {len(res)} logs processed.")
    print(f"Total {s} logs with buggy methods found.")

