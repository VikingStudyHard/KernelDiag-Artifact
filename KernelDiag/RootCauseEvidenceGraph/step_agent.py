import sys
sys.path.extend([".", ".."])
import concurrent.futures
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.run_swe_agent import run_agent
from Utils.Instance import load_bug_from_json
from RootCauseEvidenceGraph.utils import parsing_test_case
import ast
from RootCauseEvidenceGraph.parsing_agent_output import parsing_by_BUGGY_FILE

COMMIT_ID_FILE = INFO_DIR / "all_commit_id.json"
with open(COMMIT_ID_FILE, 'r') as f:
    commit_data = json.load(f)


def run_report_agent(data_loader, bug_id, base_commit, report_case_name, per_instance_call_limit=30, extra_files_flag=[1,1],  problem_file_name="problem_report.txt", llm_name=""):
    config_file = SWE_CONFIG_YAML / f"{report_case_name}.yaml"
    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)    
    problem_file = problem_dir / problem_file_name
    extra_files = []
    if extra_files_flag[0] == 1:
        extra_files.append(str(METHOD_INFO_DIR / f"{bug_id}" / "all_methods.json"))
    if extra_files_flag[1] == 1:
        extra_files.append(str(problem_dir / ".config"))
    else:
        problem_file = problem_dir / "problem_report_no_config.txt"
        
    graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / f"{report_case_name}{llm_name}" / "report"
    if not graph_dir.exists():
        graph_dir.mkdir(parents=True, exist_ok=True)
    
    thought_action_log_dir = data_loader.get_thought_action_log_for_multi_agent(bug_id) / f"{report_case_name}{llm_name}"
    if not thought_action_log_dir.exists():
        thought_action_log_dir.mkdir(parents=True, exist_ok=True)
    output_log_file = thought_action_log_dir / "output_report.log"
    execution_time_file = thought_action_log_dir / "execution_time.log"

    run_agent(base_commit, config_file, problem_file, extra_files, graph_dir, output_log_file, execution_time_file, per_instance_call_limit, llm_name)



def run_log_agent(data_loader, bug_id, base_commit, log_case_name, per_instance_call_limit=30, log_with_loc=True, extra_files_flag=[1,1], problem_file_name="problem_log.txt", llm_name=""):
    config_file = SWE_CONFIG_YAML / f"{log_case_name}.yaml"
    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    problem_file = problem_dir / problem_file_name
    extra_files = []
    if extra_files_flag[0] == 1:
        extra_files.append(str(METHOD_INFO_DIR / f"{bug_id}" / "all_methods.json"))
    if extra_files_flag[1] == 1:
        extra_files.append(str(problem_dir / ".config"))
    else:
        problem_file = problem_dir / "problem_log_no_config.txt"
        
    if log_with_loc:
        extra_files.append(str(problem_dir / "log.csv"))
    else:
        problem_dir_no_logging_loc = problem_dir / "log_wo_location"
        extra_files.append(str(problem_dir_no_logging_loc / "log.csv"))

    graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / f"{log_case_name}{llm_name}" / "log"
    if not graph_dir.exists():
        graph_dir.mkdir(parents=True, exist_ok=True)

    thought_action_log_dir = data_loader.get_thought_action_log_for_multi_agent(bug_id) / f"{log_case_name}{llm_name}"
    if not thought_action_log_dir.exists():
        thought_action_log_dir.mkdir(parents=True, exist_ok=True)
    output_log_file = thought_action_log_dir / "output_log.log"
    execution_time_file = thought_action_log_dir / "execution_time.log"

    run_agent(base_commit, config_file, problem_file, extra_files, graph_dir, output_log_file, execution_time_file, per_instance_call_limit, llm_name)


def run_syscall_agent(data_loader, bug_id, base_commit, syscall_num, syscall_case_name, per_instance_call_limit=30, extra_files_flag=[1,1], llm_name=""):
    config_file = SWE_CONFIG_YAML / f"{syscall_case_name}.yaml"
    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    thought_action_log_dir = data_loader.get_thought_action_log_for_multi_agent(bug_id) / f"{syscall_case_name}{llm_name}" 
    if not thought_action_log_dir.exists():
        thought_action_log_dir.mkdir(parents=True, exist_ok=True)

    extra_files = []
    if extra_files_flag[0] == 1:
        extra_files.append(str(METHOD_INFO_DIR / f"{bug_id}" / "all_methods.json"))
    if extra_files_flag[1] == 1:
        extra_files.append(str(problem_dir / ".config"))
    
    if extra_files_flag[1] == 1:
        problem_file = problem_dir / f"problem_syscall_{syscall_num}.txt"
    else:
        problem_file = problem_dir / f"problem_syscall_{syscall_num}_no_config.txt"
        
    graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / f"{syscall_case_name}{llm_name}" / f"syscall_{syscall_num}"
    if not graph_dir.exists():
        graph_dir.mkdir(parents=True, exist_ok=True)
    output_log_file = thought_action_log_dir / f"output_syscall_{syscall_num}.log"
    execution_time_file = thought_action_log_dir / f"execution_time_syscall_{syscall_num}.log"

    run_agent(base_commit, config_file, problem_file, extra_files, graph_dir, output_log_file, execution_time_file, per_instance_call_limit, llm_name)





def get_graph_and_explanation(graphs_dir, input_type):
    download_dir = graphs_dir / input_type / "download_dir"
    if not download_dir.exists():
        print(f"Download dir {download_dir} not exists")
        exit(-1)
    explanation_file = download_dir / "explanation.txt"
    if not explanation_file.exists():
        print(f"Explanation file {explanation_file} not exists")
        # exit(-1)
        explanation_res = ""
    else:
        with open(explanation_file, "r") as f:
            explanation_res = f.read()
    graph_file = download_dir / "graph.txt"
    if not graph_file.exists():
        print(f"Graph file {graph_file} not exists")
        # exit(-1)
        graph_res = ""
    else:
        with open(graph_file, "r") as f:
            graph_res = f.read()
    
    return explanation_res, graph_res


def get_explanation(graphs_dir, input_type):
    download_dir = graphs_dir / input_type / "download_dir"
    if not download_dir.exists():
        print(f"Download dir {download_dir} not exists")
        exit(-1)
    explanation_file = download_dir / "explanation.txt"
    if not explanation_file.exists():
        print(f"Explanation file {explanation_file} not exists")
        exit(-1)
    with open(explanation_file, "r") as f:
        explanation_res = f.read()
    
    return explanation_res



def prepare_problem_for_file_level(data_loader, bug_id, syscall_case_name, log_case_name, report_case_name, llm_name="", has_config=True):
    graphs_dir = data_loader.get_graph_for_multi_agent(bug_id)
    report_explanation_res, report_graph_res = get_graph_and_explanation(graphs_dir / f"{report_case_name}{llm_name}", "report")
    revised_report_graph_res = revise_graph_res(report_graph_res, bug_id, "report")
    log_explanation_res, log_graph_res = get_graph_and_explanation(graphs_dir / f"{log_case_name}{llm_name}", "log")
    revised_log_graph_res = revise_graph_res(log_graph_res, bug_id, "log")

    combination_problem = "\n# Test Case Evidence Graph\n"
    bug_path = KERNEL_BUGS_ROOT / f"{bug_id}"
    kernel_bug = load_bug_from_json(bug_path)
    test_case = kernel_bug.syz_reproducer
    syscall_list = parsing_test_case(test_case)
    syscall_range = range(len(syscall_list))
    if bug_id == "39ab3e5efebf884fd72eef1df306285bffcdaa56":
        syscall_range = [0,1,2,4,5,9,10,17,18,19,20,21]
    elif bug_id == "a1a049fcf154a2c466232111c09a030ac656a833":
        syscall_range = [0,1,3,4,5,6, 13,14,15,16, 17,18,19,20,21]

    for i in syscall_range:
        syscall = syscall_list[i]
        syscall_num = f"syscall_{i}"
        syscall_explanation_res, syscall_graph_res = get_graph_and_explanation(graphs_dir / f"{syscall_case_name}{llm_name}", syscall_num)
        revised_syscall_graph_res = revise_graph_res(syscall_graph_res, bug_id, "testcase")
        combination_problem += f"## SYSCALL_LIST[{i}]: '{syscall}'\n\n### Graph:\n\n```\n{revised_syscall_graph_res}\n```\n\n"
        if syscall_explanation_res:
            combination_problem += f"### Explanation: \n\n```\n{syscall_explanation_res}\n```\n\n\n\n"
    combination_problem += f"# Log Evidence Graph:\n\n## Graph:\n\n```\n{revised_log_graph_res}\n```\n\n"
    if log_explanation_res:
        combination_problem += f"## Explanation:\n\n```\n{log_explanation_res}\n```\n\n\n\n" 
    combination_problem += f"# Crash Report Evidence Graph:\n\n## Graph:\n\n```\n{revised_report_graph_res}\n```\n\n"
    if report_explanation_res:
        combination_problem += f"## Explanation:\n\n```\n{report_explanation_res}\n```\n\n\n\n"
    
    if has_config:
        combination_problem += f"# KERNEL_CONFIG_FILE:\n/root/.config\n\n\n\n"

    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    
    save_dir = problem_dir / "problem_combination"
    if not save_dir.exists():
        save_dir.mkdir(parents=True, exist_ok=True)
    save_to_file = save_dir / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.txt"
    with open(save_to_file, "w") as f:
        f.write(combination_problem)
    print(f"Combination Problem saved to {save_to_file}")




def prepare_problem_for_file_level_only_explanation(data_loader, bug_id, syscall_case_name, log_case_name, report_case_name, llm_name):
    graphs_dir = data_loader.get_graph_for_multi_agent(bug_id)
    report_explanation_res = get_explanation(graphs_dir / f"{report_case_name}{llm_name}", "report")
    log_explanation_res = get_explanation(graphs_dir / f"{log_case_name}{llm_name}", "log")


    combination_problem = "\n# Test Case Evidence\n"
    bug_path = KERNEL_BUGS_ROOT / f"{bug_id}"
    kernel_bug = load_bug_from_json(bug_path)
    test_case = kernel_bug.syz_reproducer
    syscall_list = parsing_test_case(test_case)
    syscall_range = range(len(syscall_list))
    if bug_id == "39ab3e5efebf884fd72eef1df306285bffcdaa56":
        syscall_range = [0,1,2,4,5,9,10,17,18,19,20,21]
    elif bug_id == "a1a049fcf154a2c466232111c09a030ac656a833":
        syscall_range = [0,1,3,4,5,6, 13,14,15,16, 17,18,19,20,21]

    for i in syscall_range:
        syscall = syscall_list[i]
        syscall_num = f"syscall_{i}"
        syscall_explanation_res = get_explanation(graphs_dir / syscall_case_name, syscall_num)
        combination_problem += f"## SYSCALL_LIST[{i}]: '{syscall}' \n\n```\n{syscall_explanation_res}\n```\n\n\n\n"
    combination_problem += f"# Log Evidence:\n\n```\n{log_explanation_res}\n```\n\n\n\n" 
    combination_problem += f"# Crash Report Evidence:\n\n```\n{report_explanation_res}\n```\n\n\n\n"
    combination_problem += f"# KERNEL_CONFIG_FILE:\n/root/.config\n\n\n\n"

    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    
    save_dir = problem_dir / "problem_combination"
    if not save_dir.exists():
        save_dir.mkdir(parents=True, exist_ok=True)
    save_to_file = save_dir / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.txt"
    with open(save_to_file, "w") as f:
        f.write(combination_problem)
    print(f"Combination Problem saved to {save_to_file}")


def prepare_problem_for_method_level(data_loader, bug_id, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, llm_name):
    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    problem_combination_dir = problem_dir / "problem_combination"
    problem_combination_file = problem_combination_dir / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.txt"
    with open(problem_combination_file, "r") as f:
        combination_problem = f.read()
    graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / file_diagnosis_case_name / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}"
    explanation_file = graph_dir / "download_dir" / "explanation.txt"
    buggy_files = parsing_by_BUGGY_FILE(explanation_file)
    res_buggy_files = []
    for i in range(1, 11):
        temp = buggy_files[str(i)][0]
        if temp not in res_buggy_files:
            res_buggy_files.append(temp)
    with open(explanation_file, "r") as f:
        explanation_res = f.read()
    buggy_files_structure = ""
    res_dict = get_method_list_for_file(res_buggy_files, bug_id)
    for v in res_buggy_files:
        buggy_files_structure += f"- Method/Struct in {v}: \n  {res_dict[v]}\n\n"
    

    res = f"====================== EVIDENCE_SUBGRAPHS ======================\n{combination_problem}\n\n\n\n"
    res += f"====================== FILE_LEVEL_DIAGNOSIS ======================\n{explanation_res}\n\n\n\n"
    res += f"====================== FILE_STRUCTURE ======================\n{buggy_files_structure}\n\n\n\n"



    save_dir = problem_dir / "problem_combination_for_method_level"
    if not save_dir.exists():
        save_dir.mkdir(parents=True, exist_ok=True)
    save_to_file = save_dir / f"{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.txt"
    with open(save_to_file, "w") as f:
        f.write(res)
    print(f"Combination Problem for Method Level saved to {save_to_file}")




def run_diagnosis_agent_for_file_level(data_loader, bug_id, base_commit, diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, per_instance_call_limit=30, extra_files_flag=[1,1], llm_name=""):
    config_file = SWE_CONFIG_YAML / f"{diagnosis_case_name}.yaml"
    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    thought_action_log_dir = data_loader.get_thought_action_log_for_multi_agent(bug_id) / diagnosis_case_name 
    if not thought_action_log_dir.exists():
        thought_action_log_dir.mkdir(parents=True, exist_ok=True)

    extra_files = []
    if extra_files_flag[0] == 1:
        extra_files.append(str(METHOD_INFO_DIR / f"{bug_id}" / "all_methods.json"))
    if extra_files_flag[1] == 1:
        extra_files.append(str(problem_dir / ".config"))


    problem_file = problem_dir / f"problem_combination" / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.txt"
    graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / diagnosis_case_name / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}"
    if not graph_dir.exists():
        graph_dir.mkdir(parents=True, exist_ok=True)
    output_log_file = thought_action_log_dir / f"output_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.log"
    execution_time_file = thought_action_log_dir / f"execution_time_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.log"

    run_agent(base_commit, config_file, problem_file, extra_files, graph_dir, output_log_file, execution_time_file, per_instance_call_limit, llm_name)

def run_diagnosis_agent_for_method_level(data_loader, bug_id, base_commit, method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, per_instance_call_limit=30, extra_files_flag=[1,1], llm_name=""):
    config_file = SWE_CONFIG_YAML / f"{method_diagnosis_case_name}.yaml"
    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    thought_action_log_dir = data_loader.get_thought_action_log_for_multi_agent(bug_id) / method_diagnosis_case_name / file_diagnosis_case_name
    if not thought_action_log_dir.exists():
        thought_action_log_dir.mkdir(parents=True, exist_ok=True)

    extra_files = []
    if extra_files_flag[0] == 1:
        extra_files.append(str(METHOD_INFO_DIR / f"{bug_id}" / "all_methods.json"))
    if extra_files_flag[1] == 1:
        extra_files.append(str(problem_dir / ".config"))

    problem_file = problem_dir / f"problem_combination_for_method_level" / f"{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.txt"
    graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / method_diagnosis_case_name / file_diagnosis_case_name / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}"
    if not graph_dir.exists():
        graph_dir.mkdir(parents=True, exist_ok=True)
    output_log_file = thought_action_log_dir / f"output_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.log"
    execution_time_file = thought_action_log_dir / f"execution_time_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.log"

    run_agent(base_commit, config_file, problem_file, extra_files, graph_dir, output_log_file, execution_time_file, per_instance_call_limit, llm_name)



def get_method_content(method_name, bug_id):
    with open(METHOD_INFO_DIR / f"{bug_id}" / "all_methods.json", "r") as f:
        all_methods = json.load(f)
    res = []
    for file_path, methods in all_methods.items():
        if method_name in methods:
            info = methods[method_name]
            res.append((file_path, info[0]))
    return res

def get_method_list_for_file(file_path_list, bug_id):
    with open(METHOD_INFO_DIR / f"{bug_id}" / "all_methods.json", "r") as f:
        all_methods = json.load(f)
    res = {}
    for file_path in file_path_list:
        if file_path in all_methods:
            methods = all_methods[file_path].keys()
            res[file_path] = ", ".join(methods)
        else:
            res[file_path] = ""
    return res


def parsing_node_or_edge(input_line):
    args_str = input_line[input_line.find('(')+1 : input_line.rfind(')')]
    parsed_data = {}
    
    # 正则表达式匹配 key=value 对，处理引号内的逗号
    pattern = r'(\w+)=((?:\'[^\']*\'|"[^"]*"|[^,\']+))'
    
    for match in re.finditer(pattern, args_str):
        key = match.group(1)
        value = match.group(2).strip()
        
        try:
            # 尝试用 ast.literal_eval 解析
            parsed_data[key] = ast.literal_eval(value)
        except:
            # 如果解析失败，去除可能的引号
            if (value.startswith("'") and value.endswith("'")) or \
               (value.startswith('"') and value.endswith('"')):
                parsed_data[key] = value[1:-1]
            else:
                parsed_data[key] = value
    
    return parsed_data

def bool_check_by(node_data, input_type):
    if input_type == "report" or input_type == "log":
        return node_data["type"] == 'Operation' and node_data["loc_file"].endswith(".c") and node_data["loc_line"] < 2
    elif input_type == "testcase":
        return node_data["type"] == 'Method_Under_Test' and node_data["loc_file"].endswith(".c") and node_data["loc_line"] < 2
    else:
        raise ValueError(f"Unknown input_type: {input_type}")

def revise_graph_res(graph_res, bug_id, input_type="report"):
    graph_res_list = graph_res.split("\n")
    for i in range(len(graph_res_list)):
        line = graph_res_list[i]
        if line.startswith("add_node"):
            node_data = parsing_node_or_edge(line)
            if bool_check_by(node_data, input_type) and node_data["loc_method"] != "none":
                method_content = get_method_content(node_data["loc_method"], bug_id)
                new_loc_file = None
                new_loc_line = None

                if method_content:
                    if len(method_content) > 1:
                        for file_path, line_num in method_content:
                            if file_path == node_data["loc_file"]:
                                new_loc_file = file_path
                                new_loc_line = line_num
                                break
                        if not new_loc_file:
                            print(f"Warning: {bug_id} {input_type} {node_data['loc_method']} has multiple locations: {method_content}")
                            new_loc_file = 'unknown'
                            new_loc_line = -1
                    else:
                        new_loc_file = method_content[0][0]
                        new_loc_line = method_content[0][1]
                else:
                    print(f"Warning: {bug_id} {input_type} {node_data['loc_method']} has no location")
                    method_content = get_method_content(node_data["id"], bug_id)
                    if method_content:
                        if len(method_content) > 1:
                            for file_path, line_num in method_content:
                                if file_path == node_data["loc_file"]:
                                    new_loc_file = file_path
                                    new_loc_line = line_num
                                    break

                            if not new_loc_file:
                                print(f"Warning: {bug_id} {input_type} {node_data['id']} has no locations either: {method_content}")
                                new_loc_file = 'unknown'
                                new_loc_line = -1

                        else:
                            new_loc_file = method_content[0][0]
                            new_loc_line = method_content[0][1]
                    else:
                        print(f"Warning: {bug_id} {input_type} {node_data['id']} has no location either")
                        new_loc_file = 'unknown'
                        new_loc_line = -1

                node_data["loc_file"] = new_loc_file
                node_data["loc_line"] = new_loc_line
                graph_res_list[i] = f"add_node({', '.join([f'{k}={v!r}' for k, v in node_data.items()])})"
                # print(f"Replace: {line} -> {graph_res_list[i]}")    
    if input_type == "log":
        return "\n".join(reversed(graph_res_list))
    return "\n".join(graph_res_list)

                    
