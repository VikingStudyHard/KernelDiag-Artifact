
import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader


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




def run_diag_no_agent(case_name):



    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)
    idx_count = 0


    result_parsing_file = METRIC_DIR / "METHOD_level_RCA/result_parsing/diag-METHOD_no_agent.json"
    # read from json
    result_parsing = json.load(open(result_parsing_file, "r", encoding="utf-8"))


    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        bug_id = bug_path.stem
        if bug_id in bug_id_range and bug_path.is_file():
            res_file_level_file = data_loader.no_agent_output_dir / "diag-FILE_no_agent" / f"{bug_id}.json" 

            if res_file_level_file.exists():
                with open(res_file_level_file, "r", encoding="utf-8") as f:
                    res_file_level = json.load(f)["answer"]
            else:
                res_file_level = ""
            
            res_method_level_file = data_loader.no_agent_output_dir / "diag-METHOD_no_agent" / f"{bug_id}.json" 

            if res_method_level_file.exists():
                with open(res_method_level_file, "r", encoding="utf-8") as f:
                    res_method_level = json.load(f)["answer"]
            else:
                res_method_level = ""
            

            res_report_file = data_loader.no_agent_output_dir / "report_no_agent" / f"{bug_id}.json" 
            if res_report_file.exists():
                with open(res_report_file, "r", encoding="utf-8") as f:
                    report_text = json.load(f)["answer"]
            else:
                report_text = ""

            res_syscall_file = data_loader.no_agent_output_dir / "syscall_no_agent" / f"{bug_id}.json" 
            if res_syscall_file.exists():
                with open(res_syscall_file, "r", encoding="utf-8") as f:
                    syscall_text = json.load(f)["answer"]
            else:
                syscall_text = ""


            res_log_file = data_loader.no_agent_output_dir / "log_no_agent" / f"{bug_id}.json" 
            if res_log_file.exists():
                with open(res_log_file, "r", encoding="utf-8") as f:
                    log_text = json.load(f)["answer"]
            else:
                log_text = ""

            
            input_text = f"Report:\n{report_text}\nSyscall:\n{syscall_text}\nLog:\n{log_text}\n"


            # buggy_methods = parsing_by_BUGGY_METHOD(method_explanation_file)

            buggy_methods = result_parsing[bug_id]
            top_1_method = buggy_methods['1']
            if top_1_method[1]:
                top_1_res = f"{top_1_method[0]}({top_1_method[1]})\n"
            else:
                top_1_res = f"{top_1_method[0]}\n"
            
            

            res = f"====================== EVIDENCE ======================\n{input_text}\n\n\n\n"
            res += f"====================== FILE_LEVEL_DIAGNOSIS ======================\n{res_file_level}\n\n\n\n"
            res += f"====================== METHOD_LEVEL_DIAGNOSIS ======================\n{res_method_level}\n\n\n\n"
            res += f"====================== TOP_1_METHOD ======================\n\n{top_1_res}\n\n\n\n"

        
            problem_text = get_prompt(res)  
            with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
                f.write(problem_text)
                idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")

