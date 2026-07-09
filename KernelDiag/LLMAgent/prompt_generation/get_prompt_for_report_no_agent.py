import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json

def get_prompt(logs):
    problem_text = f"""
          
# YOUR GOAL
    Convert a kernel crash report into a summary.

# INPUT DATA
{logs}

# ANALYSIS PROCEDURE
    Step 1: Isolate the Failure Point (Crash-Site Audit)
        - Detector Identification: Locate the physical crash point (Panic/Oops) or the logical crash point (RIP method and Invariant Checkers like WARN_ON, BUG_ON, or ASSERT).
        - State Capture: Record the immediate register values or variable states reported at the crash site to serve as the "Terminal State".
        
          
    Step 2: Mandatory Deep Investigation (Data Provenance Rule)
        - Once a deviation or error or corrupted state is found, perform recursive backtracking:
            Recursive Trace-to-Origin: Continue tracing back to the original function call that triggered the deviation. Do not regard the corrupted state as the root cause. 

        - The "Why" Rule: 
            Always ask: Is the current function the original source of the fault, or just a victim of an inherited corrupted state? Shift focus from the 'Site of Failure' to the 'Site of Creation'. Trace the data lifecycle back to the earliest 'Silent Mutator' (e.g., encoding conversions, input sanitization, or state initialization) that first compromised the integrity.
            Never accept a "Surface Error" (e.g., OOB Read, NULL Pointer, UAF) as the root cause. You MUST trace back to the Logical Predicate or Calculation that produced the illegal state.
            Example: Don't accept "Memory allocation failed" as a root cause. Ask: "Why was this pointer NULL? Was it never initialized, or was it cleared by a silent deactivator?"

    Step 3: Shift Focus: 'Site of Failure' vs. 'Site of Creation'
        - Causality Provenance: Determine if the current method is the Architect of Corruption or merely a Victim of Poisoned State. If not, deeply investigate the data flow to find the root cause.
        - Silent Mutator Hunt: Trace the data lifecycle backward to the earliest point of compromise—look for:
            - input sanitization failures
            - incorrect encoding conversions
            - partial state initializations
            - incorrect input-boundary gates which lead to addr/format invariant violation
            - etc.
        - Never stop at the "Surface Error" (e.g., OOB Read, NULL Pointer, UAF, error code) as the root cause. You MUST trace the Poison back to the Logical Predicate or Calculation that produced the illegal state.
    
    Step 4: Object Lifecycle & State Persistence
        - Lifecycle Mapping: Track objects through three phases: Producer (Allocation/Init) -> Mutator (State Change/Modification) -> Consumer (Usage/Free).
        - Dependency Chain: Ensure every state change is linked to the Operation that caused it.
        - Cross Subsystem Boundaries: If the crash happens in a background worker (e.g., writeback, kworker, or async context), you MUST assume the crashing function is a victim. Trace backward to earlier syscalls that could invalidate shared kernel state (e.g., page cache, buffer heads, mappings, or device ownership), especially operations involving discard, truncate, invalidate, or cache dropping across subsystem boundaries.
    
    Step 5: Summary the Evidence.
        **OUTPUT FORMAT:**
        Provide your final answer in the following format:
        ```
        [SUMMARY]
        <your summary of the evidence>
        ```
"""
    return problem_text



if __name__ == "__main__":
    case_name = f"report_no_agent"

    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)
    idx_count = 0
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        if bug_path.stem in bug_id_range and bug_path.is_file():
            kernel_bug = load_bug_from_json(bug_path)
            bug_id = kernel_bug.bug_id
            report = kernel_bug.syz_report
            problem_text = get_prompt(report)  
            with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
                f.write(problem_text)
                idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")


