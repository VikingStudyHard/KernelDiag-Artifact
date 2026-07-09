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
    Identify the TOP 10 most likely buggy or suspicious files, ordered by likelihood of being responsible for the root cause or enabling its propagation.


# INPUT DATA

{input_data}

# INTRODUCTION of INPUT

1. Entry-Point Evidence (Syscall evidence)
2. Runtime Observation Evidence (Log evidence)
3. Crash Evidence (Report evidence)

# ROOT CAUSE DEFINITIONS

Tier-1: Primary Root Cause Files (THE CULPRITS)
- **Improper Lifecycle Teardown / Lifecycle Termination Violations:** 
    Files responsible for `disconnect`, `unregister`, `unbind`, `free`, or `exit` that fail to synchronize or cancel pending asynchronous work (workqueues, timers, URBs). If a device is removed but its callbacks still run, the removal handler is the culprit.
- **Missing Cleanup in Destructors:** 
    Files containing the final destructor/callback that fails to release memory, even if the allocation happened elsewhere.
- **Incorrect Initialization:** 
    Files that set up a structure with invalid invariants or incorrect refcounts.
- **Validation Bypass in Constructors/Producers: **
    Files that parse attributes (e.g., netlink attributes, mount options) or create complex objects (e.g., nexthop_group, f2fs_inode) but fail to reject invalid or incompatible configurations. 
    If an object is "born" with an invalid internal state, the file containing its creation/initialization logic is the Primary Root Cause.
- **Ownership Violations:** 
    Files where an object's ownership is transferred but its tracking/lifecycle metadata is corrupted at that moment.
- **Logic Flaws in Primary Ops:** 
    The specific driver or subsystem file where the core logic first deviates from the intended protocol.

    
Tier-2: Secondary Suspect Files (THE PROPAGATORS)
- **Allocation Sites:** Files that simply call `kzalloc` but correctly pass the ownership to another subsystem (these are often victims of a bad destructor elsewhere).
- **Subsystem Managers:** Files like GC or keyring management that trigger the cleanup but don't implement the actual `kfree`.

Tier-2 files may not be the FIRST violator, but they are still valid BUGGY_FILE candidates if they enable or amplify corruption.

# ANALYSIS STRATEGY (The "Detective Protocol")
You MUST follow these principles strictly:
1.  Victim vs. Culprit Rule:
    - Crash sites (BUG_ON, WARN_ON, page fault, Oops) are usually **Victims**.
    - Root cause usually exists in EARLIER lifecycle, state transition, or teardown code. 
    Such as the code that allocated the object or parsed the input attributes but failed to ensure the object's integrity.
    You MUST prioritize analyzing the **Object Constructor** (e.g., `nexthop_create_group`, `f2fs_fill_super`) over the **Object User** (e.g., `rt6_fill_node`, `__drop_extent_tree`).
    - Never stop analysis at the crash subsystem if async execution is involved.

2. Generic Interface vs. Specific Implementation:
    - If generic subsystems (MM, VFS, FB core, IOMMU core) are involved:
        - The bug is almost always in the specific driver or implementation
        - UNLESS proven to be a generic fallback bug
    - Prioritize driver-specific ops, init, and state or memory management code

3. The Trace-to-Origin (TTO) Protocol:
    You MUST follow the TTO protocol to trace the root cause back to the original corrupted object.
    
    - Ownership Escape & Callback Audit: 
    - Any kernel object that is created, registered, allocated, mounted, or scheduled introduces a lifecycle obligation. 
    - Identify if the crash happens in a context triggered by a timer, workqueue, or interrupt.
    - If its corresponding release, unregister, free, cancel, or teardown step is missing, delayed, or occurs after dependent logic continues running, the bug origin is at the lifecycle boundary — not at the crash location.

    - Memory Leak Misattribution Guard (CRITICAL):
        - If crash type is memory leak:
        Allocation sites (alloc_skb, kzalloc, kmalloc, sock_alloc_send_skb, etc.)
        MUST NOT be classified as Tier-1
        UNLESS:
            - double allocation
            - refcount bug at allocation
            - missing free in same function's error path
        - Memory leak detection location indicates where memory was noticed missing,
        NOT where lifecycle was broken.   
    
    - Asynchronous Manifestation Rule (CRITICAL):
        If crash occurs inside:
            workqueue, timer, delayed_work, RCU callback, net worker, GC thread
        You MUST assume the crash site is a late manifestation.
        Root cause is likely in:
            - earlier teardown / disconnect / unregister path
            - lifecycle boundary of the associated device/object     
    
    - Cross-Subsystem Object Ownership Heuristic:
        If Subsystem A (e.g., Nexthop) creates an object and Subsystem B (e.g., IPv6 Route) crashes while using it:
        - Assume Subsystem A failed its contract.
        - Prioritize files in Subsystem A that handle attribute validation and object construction.
    
    - Cross Subsystem Boundaries: 
        If the crash happens in a background worker (e.g., writeback, kworker, or async context), you MUST assume the crashing function is a victim. Trace backward to earlier syscalls that could invalidate shared kernel state (e.g., page cache, buffer heads, mappings, or device ownership), especially operations involving discard, truncate, invalidate, or cache dropping across subsystem boundaries.
        Example: If the crash indicates a resource cannot be released (e.g., unregister_* waiting, non-zero usage count, refcount leak), do NOT focus only on the final runtime path; instead, identify the resource being destroyed and trace globally to its registration/init sites, auditing lifecycle symmetry (register <-> unregister, init <-> exit, acquire <-> release) and prioritizing initialization-time or cross-subsystem lifecycle mismatches as the likely root cause.

4. Code Semantics Rule
    - Hypotheses MUST be consistent with real code semantics.
    - Reject explanations that contradict how the code actually works.

# ANALYSIS PROCEDURE
    1. Analyze each analysis, to have a overall overview of the crash.
    2. Classify the Crash into One of following Root-Cause Categories
        Before classification:
            - Do NOT restrict reasoning to the crashing syscall.
            - Re-evaluate prior syscalls to determine whether the corrupted object/state/resource was created, mutated, or freed earlier.
        (1) Lifecycle Violation
            Pattern:
            A resource is accessed outside its valid lifetime because lifecycle symmetry (create/destroy, acquire/release, register/unregister) was broken earlier. The crash occurs when later logic assumes the resource is still valid.
            
            What To Do:
            Trace lifecycle transitions backward and verify symmetry under all paths. Identify the earliest point where ownership or invalidation rules were violated.
        
        (2) State Corruption / Invalid Transition
            Pattern:
            The system entered an inconsistent, corrupted, or semantically invalid state earlier, but the crash occurs later when that state is consumed, traversed, or validated. includes cases where:
                - A verifier or validation step was skipped or bypassed.
                - A replay/recovery path skipped integrity checks.
                - A boundary check was missing for input or metadata.
                - A silent state mutation introduced inconsistency.
                - Corrupted metadata propagates across subsystems before failure.
                - Derived Data Corruption: A buffer, metadata field, or derived representation (e.g., converted, encoded, copied, normalized data) becomes inconsistent with its size/length or invariant due to an earlier transformation. The crash occurs later when the corrupted data is consumed.
            The crash site is typically a victim (consumer or checker), not the origin.
            
            What To Do:
            Identify the violated invariant at the crash, and determine which object/field/metadata is invalid. Trace backward to the earliest point where validation should have occurred but did not, a verifier was bypassed, a state transition silently introduced inconsistency.

        (3) Incomplete or Failed Initialization
            Pattern:
            Execution continues despite partial or failed initialization, leaving fields unset, NULL, or inconsistent. Later logic assumes initialization succeeded.
            What To Do:
            Audit initialization and error branches to ensure required fields are set before use. Check early returns and failure paths for skipped setup steps.
        (4) Contract or Interface Mismatch
            Pattern:
            Two components interact under incompatible assumptions about ownership, lifetime, ordering, or side effects. Each side is locally correct but globally inconsistent.
            What To Do:
            Examine cross-boundary API contracts and pairing semantics. Verify that caller and callee agree on ownership, reference, and lifecycle expectations.
        (5) Concurrency or Ordering Violation
            Pattern:
            Correct operations occur in the wrong order or without proper synchronization, creating races or delayed inconsistencies. The crash may appear nondeterministic.
            What To Do:
            Analyze execution contexts and ordering guarantees (locks, async paths, callbacks). Search for missing synchronization or reordered lifecycle events.
        (6) Hidden Side-Effect / Cross-Subsystem Mutation
            Pattern:
            An earlier operation silently modifies shared state relied upon elsewhere, and the crash surfaces far from the mutation site. The true corrupter lies outside the crashing subsystem.
            What To Do:
            Trace writers of shared objects or global state across subsystems. Identify prior mutations capable of corrupting the same resource indirectly.
        (7) Error-Path Corruption
            Pattern:
            Failure or rollback paths leave partially cleaned or inconsistent objects alive, diverging from normal execution symmetry. Later logic assumes a fully valid state.
            What To Do:
            Compare normal and error paths and verify cleanup symmetry. Inspect early exits and partial rollback logic for inconsistent state transitions.
        (8) Reference or Resource Accounting Drift
            Pattern:
            Reference counts or usage counters gradually diverge from real resource state, with the crash triggered by a detector rather than the imbalance origin. The bug is in accounting, not the detector.
            What To Do:
            Trace increments and decrements across all paths and ensure balance. Locate the first imbalance instead of focusing on the final detection site.
    
    3. Determine which object's field is corrupted and Identify all state/resource/buffer/memory transitions, assumptions, and invariants.  
    4. Investigate where corrupted or inconsistent state/resource/buffer/memory was introduced.
        Do NOT stop at the function that directly manipulates the corrupted state/resource/buffer/memory. You MUST find where that object was allocated and initialized.
        The bug is almost certainly in the creation/validation logic.
    5. Inspect relevant code using the provided tools.
    6. Classify suspicious files into Tier-1 and Tier-2.
    7. Expand the suspect set until 10 files are listed.
    8. OUTPUT your suspicious files
    
    Provide your final answer in the following format:
    ```
    [BUGGY_FILE]
    1. file1
    2. file2
    ...
    10. file10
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
    bug_id_range_file = "kgym_repro_all_279.txt"
    # bug_id_range_file = "kgym_repro_test_6.txt"
    with open(BUG_ID_RANGE_DIR / bug_id_range_file, "r") as f:
        lines = f.readlines()
        bug_id_range = [line.strip() for line in lines if line.strip() and not line.startswith("#")]

    case_name = f"diag-FILE_no_agent"


    # bug_id_range = ["3ac451d171eed4f6027b4c46176f6eda99e8547b"]
    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)
    idx_count = 0
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        bug_id = bug_path.stem
        if bug_id in bug_id_range and bug_path.is_file():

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
            
            input_text = f"Report:\n{report_text}\nSyscall:\n{syscall_text}\nLog:\n{log_text}"

            problem_text = get_prompt(input_text)  
            with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
                f.write(problem_text)
                idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")


