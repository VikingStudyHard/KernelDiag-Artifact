import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json
from Utils.Instance import get_modified_functions_from_diff
from Utils.save_to_json import CompactJSONEncoder


if __name__ == "__main__":
    bug_id_range_file = "kgym_repro_all_279.txt"


    with open(BUG_ID_RANGE_DIR / bug_id_range_file, "r") as f:
        lines = f.readlines()
        bug_id_range = [line.strip() for line in lines if line.strip() and not line.startswith("#")]

    data_loader = BasicDataLoader()
    raw_commit_file = INFO_DIR / "all_fix_comment.json"
    with open(raw_commit_file, "r", encoding="utf-8") as f:
        raw_commit_data = json.load(f)
    my_method_file = Path(METRIC_DIR / "METHOD_level_RCA/result_parsing/diagnosis-3-secondly-METHOD_diagnosis-5-directly-FILE_testcase-11_log-15_report-21.json")
    with open(my_method_file, "r", encoding="utf-8") as f:
        my_method_res = json.load(f)
    
    my_rank_file = Path(METRIC_DIR / "METHOD_level_RCA/show_ranking/diagnosis-3-secondly-METHOD_diagnosis-5-directly-FILE_testcase-11_log-15_report-21_rankings.json")
    with open(my_rank_file, "r", encoding="utf-8") as f:
        my_rank_res = json.load(f)

    res = {}
    idx_count = 0
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        bug_id = bug_path.stem
        if bug_id in bug_id_range and bug_path.is_file():

            commit_ground_truth = raw_commit_data[bug_id]
            graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / "diagnosis_top_1_2"
            explanation_file = graph_dir / "download_dir" / "explanation.txt"
            if explanation_file.exists():
                with open(explanation_file, "r", encoding="utf-8") as f:
                    commit_my_text = f.read()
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



            res[bug_id] = {
                "PATCH_GROUND_TRUTH": ', '.join(gtr_list),
                "MY_LOCATION": my_loc,
                "MY_RANK": my_rank_res[bug_id],
                "RC_GROUND_TRUTH": commit_ground_truth,
                "RC_PREDICTION": commit_my_text,
                "PATCH_DIFF": diff,
            }
            idx_count += 1
    res_file = INFO_DIR / f"Diagnosis.json"
    with open(res_file, 'w') as f:
        f.write(CompactJSONEncoder().encode(res))
    print(f"idx_count: {idx_count}")
    
    

        

