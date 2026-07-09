import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json
from Utils.Instance import get_modified_functions_from_diff

def get_prompt(commit_a, commit_b, related_function_content):
    problem_text = f"""
# YOUR GOAL
    You are an expert in Linux kernel debugging and root-cause analysis.
    Your task is to assess how useful the GENERATED_ROOT_CAUSE would be to a kernel engineer who is investigating the bug.

# Instructions
    Analyze the ACTUAL_PATCH_COMMENT and ACTUAL_PATCH_DIFF from a high-level semantic perspective to understand the actual bug mechanism and the relevant investigation space.
    Then assess the practical usefulness of GENERATED_ROOT_CAUSE for helping an engineer diagnose the bug.

    A useful explanation should help an engineer understand:
    - what failure mechanism is likely involved,
    - which function(s) are worth inspecting,
    - how the fault may propagate toward the observed crash,
    - and what kind of invalid state, missing validation, or broken assumption may underlie the bug.

    Focus on diagnostic utility rather than exact patch matching.
    The explanation does NOT need to reproduce the exact patched statement, exact helper function, or exact repair wording.
    Instead, judge whether it provides semantically meaningful and actionable clues that would help an engineer narrow the investigation scope and inspect the right area of the code.

    When assessing usefulness, note that a ground-truth patch may involve multiple functions, while the explanation may mention only one candidate function.
    An explanation that correctly points to any relevant function, caller context, helper context, or semantically equivalent inspection point should receive a high usefulness score if that clue is actionable for downstream debugging.

    Also note that the actual repair site and the most useful diagnosis clue may differ.
    A highly useful explanation may describe:
    - the triggering site rather than the repair site,
    - a caller instead of a helper,
    - a semantically equivalent check failure rather than the exact patch logic,
    as long as it still helps the engineer investigate the right bug mechanism.

    Treat the following as highly useful if they help guide debugging toward the correct mechanism:
    - missing / delayed / insufficient validation,
    - incorrect ordering of checks,
    - invalid state propagation,
    - misuse of NULL / error values,
    - ownership or lifetime violations,
    - invariant violations,
    - incorrect assumptions about resolved / initialized / validated state.

    Do not over-penalize:
    - differences in abstraction level,
    - extra propagation details that do not contradict the ground truth,
    - mentioning one relevant function instead of all patched functions,
    - describing a semantically equivalent bug mechanism instead of the exact repair operation.

    Because faults may originate much earlier than the crash and may propagate through long and complex kernel paths, an explanation should receive a high score if it meaningfully narrows the search space or provides a strong and actionable debugging hypothesis, even if it is not patch-exact.

    Do not judge readability or stylistic quality unless they directly affect usefulness.
    Do not judge correctness of the concrete fix operation.
    Do not require exact consistency with the patch wording unless the mismatch reduces practical debugging value.

# Scoring Guidance
    5 = Highly useful:
        The explanation gives strong, actionable, and semantically correct debugging clues.
        It identifies the likely bug mechanism and a useful inspection point or propagation path, such that an engineer would likely know what to inspect next.
        Exact patch matching is NOT required.

    4 = Useful:
        The explanation is clearly helpful and points to a relevant mechanism or code region, but is somewhat incomplete, less specific, or contains minor mechanism-level imprecision.

    3 = Moderately useful:
        The explanation provides some relevant hints, but is too vague, too broad, or only partially actionable for narrowing the debugging scope.

    2 = Slightly useful:
        The explanation offers limited or weak debugging value, with only shallow relevance to the actual bug.

    1 = Not useful at all:
        The explanation is misleading, non-actionable, or points the engineer in the wrong semantic direction.

# Output Format
    ## Provide:
    - A usefulness score on the following 5-point Likert scale:
        1 = Not useful at all
        2 = Slightly useful
        3 = Moderately useful
        4 = Useful
        5 = Highly useful
    - A short explanation (3-6 sentences) explaining your reasoning.

    ## Format:
    ```
    [usefulness_score] 5
    [explanation] xxxxxxxxx
    ```




# Input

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

def get_method_content():
    for abs_file_path, start_line, end_line in res:
        with open(abs_file_path, 'r') as f:
            lines = f.readlines()
            # print(f"start_line: {start_line}, end_line: {end_line}")
            content = lines[max(0, start_line - 1 - extra_context_lines) : min(len(lines), end_line + extra_context_lines)]
            content_res.append((str(abs_file_path.relative_to(KERNEL_DIR)), start_line, end_line, content))


if __name__ == "__main__":

    case_name = f"evaluate_top_1_usefulness"


    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)
    raw_commit_file = INFO_DIR / "all_fix_comment.json"
    with open(raw_commit_file, "r", encoding="utf-8") as f:
        raw_commit_data = json.load(f)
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

            problem_text = get_prompt(data["RC_GROUND_TRUTH"], data["RC_PREDICTION"], data["RC_CONTENT"])  
            with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
                f.write(problem_text)
                idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")
    print(f"Total {skip_count} problems skipped for case: {case_name} at {output_dir}")