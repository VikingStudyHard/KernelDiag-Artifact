import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json
from Utils.Instance import get_modified_functions_from_diff

def get_prompt(patch,commit_a, commit_b, related_function_content):
    problem_text = f"""
# YOUR GOAL
    You are an expert in Linux kernel debugging and root-cause analysis.
    Your task is to determine whether the GENERATED_ROOT_CAUSE describes the same underlying bug mechanism as the ACTUAL_PATCH_COMMENT, even if they differ in repair details, helper function names, code locations, or statement-level code.

# Instructions
    Analyze the ACTUAL_PATCH_COMMENT from a high-level semantic perspective to infer the actual root cause mechanism, rather than the literal patch action.
    Focus on whether the GENERATED_ROOT_CAUSE captures the same semantic defect pattern as the ACTUAL_PATCH_COMMENT, even if they describe different functions, different layers of the call chain, or different concrete fixes.
    Prioritize semantic root-cause equivalence over code location differences, patch wording differences, and statement-level implementation details.

    Note that a ground-truth patch may involve multiple functions, while the explanation may mention only one candidate function.
    An explanation that correctly points to any ground-truth relevant function should receive a high consistency score if the root cause mechanism is correct in the mentioned function.

    Importantly, the ACTUAL_PATCH_COMMENT may describe the direct repair site, while the GENERATED_ROOT_CAUSE may describe the triggering site, caller context, or an equivalent manifestation point of the same bug mechanism.
    These should still be treated as highly consistent if they correspond to the same underlying semantic defect.

    When judging consistency, compare the underlying bug mechanism at an abstract semantic level, such as:
    - missing / delayed / insufficient validation
    - incorrect ordering of checks
    - invalid state propagation
    - missing initialization
    - ownership or lifetime violation
    - incorrect error handling
    - race or concurrency misuse
    - violated invariants or broken lifecycle assumptions

    Treat the following as potentially the same root cause mechanism if they lead to the same bug pattern:
    - a missing NULL check vs. a delayed NULL check vs. an incorrect ordering of NULL-related checks
    - a bug described in a helper function vs. the same bug described in its caller
    - a patch that fixes one manifestation point vs. an explanation that identifies another semantically equivalent point in the same causal chain

    Do not over-penalize:
    - different function names, if they are semantically related in the same bug mechanism
    - extra propagation details in GENERATED_ROOT_CAUSE, unless they contradict the patch comment
    - differences in abstraction level, if the semantic defect pattern is the same

    Only assign a low score when the GENERATED_ROOT_CAUSE describes a genuinely different semantic defect pattern from the ACTUAL_PATCH_COMMENT.

# Output Format
    ## Provide:
    - A consistency score on 5-point Likert scale:
        1 — Completely inconsistent: The conclusion is significantly inconsistent with the true root cause.
        2 — Mostly inconsistent: Only a small amount of relevant information is captured, but the core mechanism is incorrect.
        3 — Partially consistent: Partially captures the root cause mechanism, but it is incomplete, overly vague, or mixes in substantial incorrect mechanism-level reasoning, or inconsistent.
        4 — Mostly consistent: Captures the same semantic root cause mechanism, with only minor deviations in details, abstraction level, or repair-specific description.
        5 — Fully consistent: Highly consistent with the true semantic root cause mechanism.

    - A short explanation (3-6 sentences) explaining your reasoning.

    ## Format:
    ```
    [consistency_score] X
    [explanation] xxxxxxxxx
    ```

# Input

ACTUAL_PATCH:
```
{patch}
```

ACTUAL_PATCH_COMMENT:
```
{commit_a}
```


GENERATED_ROOT_CAUSE:
```
{commit_b}
```



RELATED_FUNCTION_CONTENTS:
```
{related_function_content}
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
    # bug_id_range_file = "kgym_repro_all_279.txt"
    # # bug_id_range_file = "kgym_repro_test_6.txt"
    # # bug_id_range_file = "kgym_repro_test_5.txt"

    # with open(BUG_ID_RANGE_DIR / bug_id_range_file, "r") as f:
    #     lines = f.readlines()
    #     bug_id_range = [line.strip() for line in lines if line.strip() and not line.startswith("#")]

    case_name = f"evaluate_top_1_consistency"



    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)


    with open(INFO_DIR / "Diagnosis.json", "r", encoding="utf-8") as f:
        diagnosis_res = json.load(f)


    idx_count = 0
    skip_count = 0
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        bug_id = bug_path.stem
        if Path(output_dir / f"{bug_id}.txt").exists():
            skip_count += 1
            continue
        if bug_id in bug_id_range and bug_path.is_file():

            data = diagnosis_res[bug_id]

            problem_text = get_prompt(data["RC_PATCH"], data["RC_GROUND_TRUTH"], data["RC_PREDICTION"], data["RC_CONTENT"])  
            with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
                f.write(problem_text)
                idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")
    print(f"Total {skip_count} problems skipped for case: {case_name} at {output_dir}")
