import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json
from RootCauseEvidenceGraph.parsing_agent_output import parsing_by_BUGGY_METHOD

def get_prompt(input_data):
    problem_text = f"""

# YOUR GOAL
You are a Senior Linux Kernel Maintainer and Security Researcher. 
You are given a Linux kernel buggy method (i.e., TOP_1_METHOD) that has already been identified as the most likely fault location.
Your task is to write exactly ONE concise bug description in Linux kernel patch-comment style.


# OUTPUT FORMAT
    ```
    <subsystem>: fix/add ... in <function>

    syzbot reported the following crash:
    <shortened symptom>

    The issue occurs because <why the current logic is wrong?>

    The Propagation Chain to the Crash is <propagation_chain>

    Fix it by <how a patch fixes the bug>
    ```

# INPUT
{input_data}
"""
    return problem_text



def estimate_tokens_word_based(text):
    """
    Estimate tokens based on word count
    - Generally 1.3 tokens per word for English
    """
    # Clean and split words
    words = re.findall(r'\b\w+\b', text)
    word_count = len(words)

    # Average tokens per word (English)
    tokens_per_word = 1.3

    estimated_tokens = int(word_count * tokens_per_word)

    # Add punctuation and special characters
    punctuation = len(re.findall(r'[^\w\s]', text))
    estimated_tokens += punctuation

    return {
        'token_count': estimated_tokens,
        'word_count': word_count,
        'tokens_per_word': tokens_per_word,
        'method': 'word_based'
    }

if __name__ == "__main__":
    case_name = f"naive_diagnosis"
    syscall_case_name, log_case_name, report_case_name = "none", "none", "none"
    file_diagnosis_case_name = "diagnosis-single-FILE"
    method_diagnosis_case_name = "diagnosis-single-METHOD"


    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)
    idx_count = 0
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        bug_id = bug_path.stem
        if bug_id in bug_id_range and bug_path.is_file():
            problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
            problem_combination_dir = problem_dir / "problem_combination"
            problem_combination_file = problem_combination_dir / f"{syscall_case_name}_{log_case_name}_{report_case_name}.txt"
            with open(problem_combination_file, "r") as f:
                combination_problem = f.read()
            file_graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / file_diagnosis_case_name / f"{syscall_case_name}_{log_case_name}_{report_case_name}"
            file_explanation_file = file_graph_dir / "download_dir" / "explanation.txt"
            with open(file_explanation_file, "r") as f:
                file_explanation_res = f.read()
            method_graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / method_diagnosis_case_name / file_diagnosis_case_name / f"{syscall_case_name}_{log_case_name}_{report_case_name}"
            method_explanation_file = method_graph_dir / "download_dir" / "explanation.txt"
            with open(method_explanation_file, "r") as f:
                method_explanation_res = f.read()
            buggy_methods = parsing_by_BUGGY_METHOD(method_explanation_file)
            top_1_method = buggy_methods['1']

            res = f"====================== EVIDENCE======================\n{combination_problem}\n\n\n\n"
            res += f"====================== FILE_LEVEL_DIAGNOSIS ======================\n{file_explanation_res}\n\n\n\n"
            res += f"====================== METHOD_LEVEL_DIAGNOSIS ======================\n{method_explanation_res}\n\n\n\n"
            res += f"====================== TOP_1_METHOD ======================\n{top_1_method}\n\n\n\n"


                
            problem_text = get_prompt(res)  
            with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
                f.write(problem_text)
                idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")


