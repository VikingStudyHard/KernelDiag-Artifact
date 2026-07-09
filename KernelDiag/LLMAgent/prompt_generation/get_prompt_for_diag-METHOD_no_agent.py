import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json

def get_prompt(input_data):
    problem_text = f"""
# YOUR GOAL
Identify the TOP 10 most likely buggy or suspicious methods, ordered by likelihood of being responsible for the root cause or enabling its propagation.

# INPUT DATA
{input_data}

# BUGGY_METHOD Definition
- The BUGGY_METHOD is not the victim, they are the EARLIER methods that have architectural logic flaws to produce the illegal state/resource/value/condition/logic/etc. and finally trigger the crash.

# TASK
Use the file-level hypothesis(FILE_LEVEL_RESULTS) as a PRIOR, then verify it by reading code:
- Iterate each candidate file and candidate methods.
- Extract invariants/predicates, entity flows, and error/async boundaries.
- Produce a ranked list of buggy methods with evidence-backed mechanisms.


# PROCEDURE (MANDATORY)
Step 1: Crash Overview (Global)
    (1) detector site
    (2) failing predicate -> convert to Invariant form
    (3) implicated object/state/resource/lifecycle (name it)

Step 2: Candidate-Method Scan:
    FILE_LEVEL_RESULTS is a PRIOR, not a conclusion.
    For each file in FILE_LEVEL_RESULTS, iterate the listed candidate methods for this file, and MUST read it via method_content.

Step 3: Structure Completion Scan:
    - Iterate FILE_STRUCTURE[file] (all methods in the file).
    - If a method is not in candidate list:
        - role guess:
        - Producer candidates (create/copy/parse/assign/etc. functionalities)
        - Mutator candidates (update/transform/sanitize/recover/etc. functionalities)
        - Consumer candidates (use/compare/insert/deref/free/etc. functionalities)
        - Gate candidates (validate/accept/check/WARN_ON/etc. functionalities)
        - Error-path candidates (goto out / partial rollback/etc. functionalities)
        - Async boundary candidates (workqueue, timer, RCU, softirq, etc. functionalities)
        - Determine whether it is related to the candidate methods. If so, read it via method_content
Step 5: Rank Buggy Methods
    - Rank Top-10 methods by bug-likelihood:
        earliest "silent" corruption OR missing Gate check OR error-path asymmetry OR ownership/refcount mismatch.
    - Prefer the earliest method that can explain *all* evidence with minimal assumptions.
    - Point out the exact Buggy Statement. If there is no Buggy Statements, skip this method.

Step 6. OUTPUT your suspicious files
    Provide your final answer in the following format:
    ```
    [BUGGY_METHOD]
    1. method1(file1)
    2. method2(file2)
    ...
    10. method10(file10)
    ```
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
    case_name = f"diag-METHOD_no_agent"

    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)
    idx_count = 0
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        bug_id = bug_path.stem
        if bug_id in bug_id_range and bug_path.is_file():
            res_file_level_file = data_loader.no_agent_output_dir / "diag-FILE_no_agent" / f"{bug_id}.json" 

            if res_file_level_file.exists():
                with open(res_file_level_file, "r", encoding="utf-8") as f:
                    res_file_level = json.load(f)["answer"]
            else:
                res_file_level = ""
            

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

            
            input_text = f"Report:\n{report_text}\nSyscall:\n{syscall_text}\nLog:\n{log_text}\nFILE_LEVEL_RESULTS:\n{res_file_level}"

            problem_text = get_prompt(input_text)  
            with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
                f.write(problem_text)
                idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")

