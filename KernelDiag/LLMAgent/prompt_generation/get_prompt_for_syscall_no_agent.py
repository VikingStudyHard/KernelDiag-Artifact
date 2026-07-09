import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json

def get_prompt(test_case):
    problem_text = f"""
# YOUR GOAL
1. Infer what kernel methods the syscalls are attempting to test.
2. Summary the Evidence as a causal chain.

# INPUT DATA
{test_case}


# ANALYSIS PROCEDURE
Step 1: Define Testing Intent & Syscall Analysis
    - Test Intent: Understand the intent of the test case.
        
Step 2. Recursive Full-Stack Traversal from EACH SYSCALL
    Investigate the most likely target methods under test for the SYSCALL by reading the method content. Identify branching points (if/else) and sub-method calls.
    - State-Checking Integration: Do not just list calls; include nodes for critical Invariants (the if checks) that determine the path taken by the syscall.

Step 3: Mandatory Deep Investigation
    - When investigating method calls, you MUST extract the following information:
        - Object created (e.g., file, socket, process)
        - Lifecycle binding (e.g., file to inode, socket to file)
        - Resources acquired (Locks, Memory, Refcounts)
        - State changed (Flags, List pointers)
        - locations (file, line number) of the method declaration
    
Step 4: Summary the Evidence.
    **OUTPUT FORMAT:**
    Provide your final answer in the following format:
    ```
    [SUMMARY]
    <syscall_1>: <your summary of the evidence for syscall_1>
    <syscall_2>: <your summary of the evidence for syscall_2>
    ...
    ```

"""
    return problem_text



if __name__ == "__main__":
    case_name = f"syscall_no_agent"
    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)
    idx_count = 0
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        if bug_path.stem in bug_id_range and bug_path.is_file():
            kernel_bug = load_bug_from_json(bug_path)
            bug_id = kernel_bug.bug_id
            test_case = kernel_bug.syz_reproducer
            small_test_case_list = process_syscall_line(test_case)

            problem_text = get_prompt(test_case)
            with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
                f.write(problem_text)
                idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")


