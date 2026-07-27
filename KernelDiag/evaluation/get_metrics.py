from typing import Any
from CONSTANTS import *
import json
from process.BasicDataLoader import BasicDataLoader
from Utils.Instance import get_modified_functions_from_diff



def calculate_top_n(predicted_files, true_files, n):
    """
    计算 Top@n 指标：真实文件是否出现在预测的前 n 个文件中。

    参数:
        predicted_files (list): 模型预测的文件排名列表（从高到低）。
        true_files (set): 真实有问题的文件集合。
        n (int): 要检查的前 n 个排名（如 n=1,3,5,10）。

    返回:
        bool: 如果任一真实文件在前 n 名中，返回 True；否则返回 False。
    """
    # 检查前 n 个预测文件中是否有命中真实文件
    top_n_files = set(predicted_files[:n])
    return len(top_n_files & true_files) > 0  # 集合求交集


def calculate_top_n_ratio(all_predictions, all_true_files, n):
    """
    计算所有测试用例的 Top@n 比例。

    参数:
        all_predictions (list): 每个 bug 的预测文件列表（列表的列表）。
        all_true_files (list): 每个 bug 的真实文件集合（列表的集合）。
        n (int): 要检查的前 n 个排名。

    返回:
        float: Top@n 的比例（命中数 / 总测试用例数）。
    """
    hit_count = 0
    for predicted_files, true_files in zip(all_predictions, all_true_files):
        if calculate_top_n(predicted_files, true_files, n):
            hit_count += 1
    return hit_count / len(all_predictions)


def calculate_mrr(all_predictions, all_true_files):
    reciprocal_ranks = []
    for pred_files, true_files in zip(all_predictions, all_true_files):
        best_rank = float('inf')  # 初始化为无穷大
        for true_file in true_files:
            if true_file in pred_files:
                rank = pred_files.index(true_file) + 1  # 排名从1开始
                if rank < best_rank:
                    best_rank = rank
        # 如果真实文件不在 Top-10 中，贡献为 0
        reciprocal_ranks.append(1.0 / best_rank if best_rank != float('inf') else 0.0)
    return sum(reciprocal_ranks) / len(reciprocal_ranks)


def calculate_mfr(all_predictions, all_true_files):
    first_ranks = []
    for pred_files, true_files in zip(all_predictions, all_true_files):
        best_rank = float('inf')
        for true_file in true_files:
            if true_file in pred_files:
                rank = pred_files.index(true_file) + 1
                if rank < best_rank:
                    best_rank = rank
        # 如果真实文件不在 Top-10 中，赋予惩罚值 11
        first_ranks.append(best_rank if best_rank != float('inf') else 11)
    return sum(first_ranks) / len(first_ranks)





def calculate_metrics(responses, groundtruth, caseid_list, top_n):

    correct_counts = {n: 0 for n in top_n}
    reciprocal_rank_sum = 0.0
    all_groundtruth_ranks = []  # 用于计算MAR（包含未命中的惩罚）
    first_match_ranks = []  # 用于计算MFR
    valid_case_count = 0

    # 有效caseid集合
    valid_caseids = sorted(set(caseid_list) & set(groundtruth.keys()) & set(responses.keys()))
    total_cases = len(valid_caseids)

    # 存储每个case的排名
    case_rankings = {}

    for case_id in valid_caseids:
        predicted_files = responses[case_id]
        groundtruth_files = set(groundtruth[case_id])
        max_rank = 11  # 最大排名（惩罚值）

        # 找到所有匹配文件的排名
        matched_ranks = [i+1 for i, file in enumerate(predicted_files) if file in groundtruth_files]
        missed_count = len(groundtruth_files) - len(matched_ranks)  # 未命中的缺陷数量

        # 计算当前case的MAR贡献（命中的排名 + 未命中的惩罚）
        current_mar_ranks = matched_ranks + [max_rank] * missed_count
        all_groundtruth_ranks.extend(current_mar_ranks)

        if matched_ranks:
            min_rank = min(matched_ranks)
            case_rankings[case_id] = min_rank
            reciprocal_rank_sum += 1.0 / min_rank
            first_match_ranks.append(min_rank)
        else:
            # 未找到任何匹配
            case_rankings[case_id] = max_rank
            first_match_ranks.append(max_rank)

        # Top-N准确率计算
        for n in top_n:
            if matched_ranks and min(matched_ranks) <= n:
                correct_counts[n] += 1

        valid_case_count += 1

    # 计算各项指标
    accuracies = {n: correct_counts[n] / total_cases if total_cases > 0 else 0.0 for n in top_n}
    mrr = reciprocal_rank_sum / total_cases if total_cases > 0 else 0.0
    mar = sum(all_groundtruth_ranks) / len(all_groundtruth_ranks) if all_groundtruth_ranks else 0.0
    mfr = sum(first_match_ranks) / total_cases if total_cases > 0 else 0.0

    # 输出缺失警告信息
    missing_in_responses = set(caseid_list) - set(responses.keys())
    missing_in_groundtruth = set(caseid_list) - set(groundtruth.keys())
    if missing_in_responses:
        print(f"警告：{len(missing_in_responses)} 个 caseid 在结果文件中不存在")
    if missing_in_groundtruth:
        print(f"警告：{len(missing_in_groundtruth)} 个 caseid 在 groundtruth 文件中不存在")

    return accuracies, mrr, mar, mfr, case_rankings



def print_metrics(case_name, RCA_LEVEL, bug_id_range):
    data_loader = BasicDataLoader()
    parsed_result_dir = data_loader.get_parsed_result_dir_for_RCA_level(RCA_LEVEL)
    if not parsed_result_dir.exists():
        parsed_result_dir.mkdir(exist_ok=True)
    res_file = f"{case_name}.json"
    with open(parsed_result_dir / res_file, "r") as f:
        predicted_data = json.load(f)
    
    # responses = {}
    all_prediction = []
    all_true = [] # list of set
    # all_true_methods = []
    # exact_match_methods_with_right_files = [] # 当文件判断正确时，方法是否也判断正确

    for bug_id in bug_id_range:
        if bug_id in predicted_data.keys():
            # print(f"Bug ID {bug_id}:")

            predicted_res = predicted_data[bug_id]
            # if len(predicted_res) == 0:
            #     continue
            if type(predicted_res["1"]) == str:
                predicted = [predicted_res["1"], predicted_res["2"], predicted_res["3"], predicted_res["4"], predicted_res["5"],
                         predicted_res["6"], predicted_res["7"], predicted_res["8"], predicted_res["9"], predicted_res["10"]]
            else:
                predicted = [predicted_res["1"][0], predicted_res["2"][0], predicted_res["3"][0], predicted_res["4"][0], predicted_res["5"][0],
                               predicted_res["6"][0], predicted_res["7"][0], predicted_res["8"][0], predicted_res["9"][0], predicted_res["10"][0]]
            
            modified_functions_from_diff = get_modified_functions_from_diff(bug_id)
            if RCA_LEVEL == "FILE":
                if modified_functions_from_diff == "":
                    with open(INFO_DIR / "ground_truth_files.json", 'r') as f:
                        ground_truth_files_list = json.load(f)[bug_id]
                    ground_truth_files = set(ground_truth_files_list)
                else:
                    ground_truth_files = set[Any](list(modified_functions_from_diff.keys()))
                all_prediction.append(predicted)
                all_true.append(ground_truth_files)
                # responses[bug_id] = predicted_files
                # print(f" Predicted Files: {predicted}\n True Files: {ground_truth_files}\n -------\n")
            else:
                if modified_functions_from_diff == "":
                    with open(INFO_DIR / "ground_truth_methods.json", 'r') as f:
                        ground_truth_methods_list = json.load(f)[bug_id]
                    ground_truth_methods = set(ground_truth_methods_list)
                    
                else:
                    ground_truth_methods = set()
                    for method_list in modified_functions_from_diff.values():
                        ground_truth_methods.update(method_list)
                all_prediction.append(predicted)
                all_true.append(ground_truth_methods)
                # responses[bug_id] = predicted_files
                # print(f" Predicted Methods: {predicted}\n True Methods: {ground_truth_methods}\n -------\n")

        else:
            print(f"Warning: Bug ID {bug_id} not found in my_data")

    metrics = {
        "Top@1": calculate_top_n_ratio(all_prediction, all_true, 1),
        "Top@3": calculate_top_n_ratio(all_prediction, all_true, 3),
        "Top@5": calculate_top_n_ratio(all_prediction, all_true, 5),
        "Top@10": calculate_top_n_ratio(all_prediction, all_true, 10),
        "MRR": calculate_mrr(all_prediction, all_true),
        "MFR": calculate_mfr(all_prediction, all_true)
    }
    print(f"RCA_LEVEL: {RCA_LEVEL}")
    print("len bug_id_range:", len(bug_id_range))
    print("len available bug_id_range:", len(all_prediction))
    print(case_name)
    # print(metrics)
    title_text = ""
    metric_value_text = ""
    for key, value in metrics.items():
        title_text += f"{key}\t"
        if "Top@" in key:
            metric_value_text += f"{value*100:.4f}\t"
        else:
            metric_value_text += f"{value:.4f}\t"
    print(title_text)
    print(metric_value_text)
    print("\n")


def record_rankings(case_name, RCA_LEVEL, bug_id_range):
    data_loader = BasicDataLoader()
    parsed_result_dir = data_loader.get_parsed_result_dir_for_RCA_level(RCA_LEVEL)
    res_file = f"{case_name}.json"

    with open(parsed_result_dir / res_file, "r") as f:
        predicted_data = json.load(f)

    ranking_res = {}

    for bug_id in bug_id_range:
        if bug_id in predicted_data.keys():
            # print(bug_id)
            modified_functions_from_diff = get_modified_functions_from_diff(bug_id)

            if RCA_LEVEL == "FILE":
                ground_truths = set[Any](list(modified_functions_from_diff.keys()))
            else:
                ground_truths = set()
                for method_list in modified_functions_from_diff.values():
                    ground_truths.update(method_list)
            predicted_res = predicted_data[bug_id]
            # if len(predicted_res) == 0:
            #     continue
            predicted_item = [predicted_res["1"][0], predicted_res["2"][0], predicted_res["3"][0], predicted_res["4"][0],
                               predicted_res["5"][0],
                               predicted_res["6"][0], predicted_res["7"][0], predicted_res["8"][0], predicted_res["9"][0],
                               predicted_res["10"][0]]
            best_rank = float('inf')  # 初始化为无穷大
            for true_data in ground_truths:
                if true_data in predicted_item:
                    rank = predicted_item.index(true_data) + 1  # 排名从1开始
                    if rank < best_rank:
                        best_rank = rank
            if best_rank != float('inf'):
                ranking_res[bug_id] = best_rank
            else:
                ranking_res[bug_id] = 'inf'  # 未命中
    ranking_dir = data_loader.get_ranking_dir_for_RCA_level(RCA_LEVEL)
    with open(ranking_dir / f"{case_name}_rankings.json", "w") as f:
        json.dump(ranking_res, f, indent=4)
    print(f"Ranking results saved to {ranking_dir / f'{case_name}_rankings.json'}")


# if __name__ == "__main__":



    # print_metrics(case_name, RCA_LEVEL)
    # record_rankings(case_name, RCA_LEVEL)


