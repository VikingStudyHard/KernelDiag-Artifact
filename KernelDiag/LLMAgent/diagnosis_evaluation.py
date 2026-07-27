import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader


def extract_score(lines, explanation_file):
    score = -1
    explanation = ""
    if lines[0].strip() == '```' or lines[0].strip() == '```text':
        lines = lines[1:]
    if lines[-1].strip() == '```' or lines[-1].strip() == '```text':
        lines = lines[:-1]
    raw_explanation = ""
    for i in range(len(lines)):
        if i == 0:
            temp = lines[i].strip()
            if re.match(r".+_score\]\s+\d+", temp):
                score = float(temp.rsplit("_score]", 1)[1].strip().split()[0].strip())
        if i > 0 and lines[i].strip() != "":
            raw_explanation += lines[i].strip()
    explanation = raw_explanation.strip().split(" ", 1)[1].strip()
    if score == -1:
        print(f"[ERROR] No score in {explanation_file}")
    if explanation == "":
        print(f"[ERROR] No explanation in {explanation_file}")
    return score, explanation
    
    
    

def parsing_LLM_results(bug_id_range, case_name):
    res = {}
    data_loader = BasicDataLoader()
    s = 0

    rerun_bug_id = []
    for bug_id in bug_id_range:

        output_json_file = data_loader.no_agent_output_dir / case_name / f"{bug_id}.json"
        with open(output_json_file, 'r') as f:
            lines = json.load(f)["answer"].strip().splitlines()
            score, explanation = extract_score(lines, output_json_file)
            if score != -1 and explanation != "":
                res[bug_id] = {"score": score, "explanation": explanation}
                s += 1
            else:
                print(f"[ERROR] No result found in {output_json_file}")
                rerun_bug_id.append(bug_id)
    print(f"Total: {len(bug_id_range)}, Success: {s}")
    res_save_dir = METRIC_DIR / "diagnosis" / "result_parsing"
    res_save_dir.mkdir(parents=True, exist_ok=True)
    with open(res_save_dir / f"{case_name}.json", 'w') as f:
        json.dump(res, f, ensure_ascii=False, indent=4)
    return rerun_bug_id



def stat_by_top_k(k=[1, 3, 5, 10], ranking_file=""):
    with open(ranking_file, 'r') as f:
        rankings = json.load(f)
    bug_id_range_group = {}
    for bug_id, rank in rankings.items():
        for kk in k:
            if rank != "inf" and int(rank) <= kk:
                bug_id_range_group.setdefault(kk, []).append(bug_id)
    return bug_id_range_group

def cal_mean_by_group(bug_id_range_group, res):
    mean_by_group = {}
    for kk, bug_id_range in bug_id_range_group.items():
        mean_by_group[kk] = []
        # min
        mean_by_group[kk].append(min([res[bug_id]["score"] for bug_id in bug_id_range]))
        # mean
        mean_by_group[kk].append(sum([res[bug_id]["score"] for bug_id in bug_id_range]) / len(bug_id_range))
        # max
        mean_by_group[kk].append(max([res[bug_id]["score"] for bug_id in bug_id_range]))    

    mean_by_group["all"] = []
    # min
    mean_by_group["all"].append(min([res[bug_id]["score"] for bug_id in res.keys()]))
    # mean
    mean_by_group["all"].append(sum([res[bug_id]["score"] for bug_id in res.keys()]) / len(res))
    # max
    mean_by_group["all"].append(max([res[bug_id]["score"] for bug_id in res.keys()]))       
    return mean_by_group

def print_llm_res_by_group(case_name, ranking_file):
    with open(METRIC_DIR / "diagnosis" / "result_parsing" / f"{case_name}.json", 'r') as f:
        res = json.load(f)
    bug_id_range_group = stat_by_top_k(k=[1, 3, 5, 10], ranking_file=ranking_file)
    mean_by_group = cal_mean_by_group(bug_id_range_group, res)
    for i in [1, 3,5,10]:
        print(f"Top-{i}: min={mean_by_group[i][0]:.4f}, mean={mean_by_group[i][1]:.4f}, max={mean_by_group[i][2]:.4f}, len={len(bug_id_range_group[i])}")
    i = "all"
    print(f"Top-{i}: min={mean_by_group[i][0]:.4f}, mean={mean_by_group[i][1]:.4f}, max={mean_by_group[i][2]:.4f}, len={len(bug_id_range)}")


def run_evaluation(case_name, ranking_file):
    print(case_name)
    parsing_LLM_results(bug_id_range, case_name)
    print_llm_res_by_group(case_name, ranking_file)

