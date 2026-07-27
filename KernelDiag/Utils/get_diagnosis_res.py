import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json
from Utils.Instance import get_modified_functions_from_diff
from Utils.save_to_json import CompactJSONEncoder





def get_diagnosis_json(output_diagnosis_json_name, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, method_diagnosis_case_name, diagnosis_case_name, llm_name):
    res_file = INFO_DIR / f"Diagnosis_for_{output_diagnosis_json_name}.json"
    if output_diagnosis_json_name != "direct-query":
        my_rank_file = Path(f"{METRIC_DIR}/METHOD_level_RCA/show_ranking/{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}_rankings.json")
        my_method_file = Path(f"{METRIC_DIR}/METHOD_level_RCA/result_parsing/{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.json")

    else:
        my_rank_file = Path(f"{METRIC_DIR}/METHOD_level_RCA/show_ranking/diag-METHOD_no_agent_rankings.json")
        my_method_file = Path(f"{METRIC_DIR}/METHOD_level_RCA/result_parsing/diag-METHOD_no_agent.json")
        
    if not my_rank_file.exists():
        print(f"Error! {my_rank_file} not found")
        exit(-1)
    if res_file.exists():
        return my_rank_file

    data_loader = BasicDataLoader()
    raw_commit_file = INFO_DIR / "all_fix_comment.json"
    with open(raw_commit_file, "r", encoding="utf-8") as f:
        raw_commit_data = json.load(f)
    
    with open(my_method_file, "r", encoding="utf-8") as f:
        my_method_res = json.load(f)

    res = {}
    idx_count = 0
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        bug_id = bug_path.stem

        if bug_id in bug_id_range and bug_path.is_file():

            commit_ground_truth = raw_commit_data[bug_id]

            if output_diagnosis_json_name != "direct-query":
                graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / f"{diagnosis_case_name}_{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}"
                explanation_file = graph_dir / "download_dir" / "explanation.txt"

                if explanation_file.exists():
                    with open(explanation_file, "r", encoding="utf-8") as f:
                        commit_my_text = f.read()
                else:
                    commit_my_text = ""
            else:
                res_file_level_file = data_loader.no_agent_output_dir / "diag_no_agent" / f"{bug_id}.json" 

                if res_file_level_file.exists():
                    with open(res_file_level_file, "r", encoding="utf-8") as f:
                        commit_my_text = json.load(f)["answer"]
                else:
                    commit_my_text = ""

            fix_method_ground_truth = get_modified_functions_from_diff(bug_id)
            gtr_list = []
            for f, m_list in fix_method_ground_truth.items():
                for m in m_list:
                    gtr_list.append(f"{m}({f})")
            my_method, my_file = my_method_res[bug_id]["1"]
            my_loc = f"{my_method}({my_file})"
            if my_loc in gtr_list:
                # move my_loc to 1st in gtr_list
                gtr_list.remove(my_loc)
                gtr_list.insert(0, my_loc)
            

            kernel_bug = load_bug_from_json(bug_path)
            diff = kernel_bug.patch_diff
            

            with open(METHOD_INFO_DIR / f"{bug_id}" / "all_methods.json", "r") as f:
                all_methods = json.load(f)
            include_flag = False
            query_list = []
            for patch_file in fix_method_ground_truth.keys():
                for patch_method in fix_method_ground_truth[patch_file]:
                    if my_method == patch_method and my_file == patch_file:
                        include_flag = True
                    if patch_file in all_methods.keys():
                        if patch_method in all_methods[patch_file]:
                            method_body_line_num = all_methods[patch_file][patch_method][:2]
                            query_list.append((patch_file, patch_method, method_body_line_num[0], method_body_line_num[1]))

            if not include_flag:

                if my_file and my_file in all_methods.keys() and my_method in all_methods[my_file].keys():
                    query_list.append((my_file, my_method, all_methods[my_file][my_method][0], all_methods[my_file][my_method][1]))
            

            kernel_dir = data_loader.get_kernel_dir_with_commit_id(bug_id)
            
            content_res = []
            for my_file, my_method, start_line, end_line in query_list:
                abs_file_path = kernel_dir / my_file
                with open(abs_file_path, 'r') as f:
                    lines = f.readlines()
                    # print(f"start_line: {start_line}, end_line: {end_line}")
                    content = lines[max(0, start_line - 1 ) : min(len(lines), end_line)]
                    content_res.append((my_method, my_file, content))
            

            content_text = "========================\n\n"
            for my_method, my_file, content in content_res:
                content_text += f"Method: {my_method}, File: {my_file}\n"
                content_text += ''.join(content)
                content_text += "========================\n\n"

            res[bug_id] = {
                "RC_GROUND_TRUTH": commit_ground_truth,
                "RC_PREDICTION": commit_my_text,
                "RC_PATCH": diff,
                "RC_CONTENT": content_text
            }
            idx_count += 1
    
    with open(res_file, 'w') as f:
        f.write(CompactJSONEncoder().encode(res))
    print(f"idx_count: {idx_count}")
    return my_rank_file
    
    

        





