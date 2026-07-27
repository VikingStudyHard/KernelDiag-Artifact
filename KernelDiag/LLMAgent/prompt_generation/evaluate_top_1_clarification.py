import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader


def get_prompt(input_text):
    problem_text = f"""
# YOUR GOAL
    Evaluate the clarification quality of the following root cause explanation.
    Clarification measures whether the explanation turns a vague bug report, crash symptom, or fragmented evidence into a clearer understanding of the issue.
    A strong explanation should not merely restate the observed failure, but should clarify what is actually going wrong and why the issue is meaningful.

    Consider:
    - whether the explanation resolves ambiguity in the observed symptom
    - whether it reveals a clearer failure mechanism, condition, or causal relation
    - whether it adds interpretive value beyond repeating logs, stack traces, or patch text
    - whether it helps a software engineer better understand the essence of the bug

    Do not judge readability, stylistic quality, or repair usefulness unless they directly affect clarification.
    Do not judge correctness or consistency with the ground truth unless they directly affect how much the explanation clarifies the issue.

    Use the following 5-point Likert scale:
    1 = Not clarifying at all
    2 = Slightly clarifying
    3 = Moderately clarifying
    4 = Clarifying
    5 = Highly clarifying

# Output Format
    ## Provide:
    - Use the following 5-point Likert scale:
        1 = Very poor clarification
        2 = Poor clarification
        3 = Fair clarification
        4 = Good clarification
        5 = Excellent clarification
    - A short explanation (3-6 sentences) explaining your reasoning.
    ## Format:
    ```
    [clarification_score] X 
    [explanation] xxxxxxxxx
    ```


# Input
```
{input_text}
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


def evaluate_by_clarification(output_diagnosis_json_name, llm_name):
    data_loader = BasicDataLoader()
    # llm_name = "qwen3"
    # llm_name = ""
    if llm_name:
        case_name = f"evaluate_top_1_clarification_{llm_name}"
    else:
        case_name = f"evaluate_top_1_clarification"
    case_name += f"_for_{output_diagnosis_json_name}"
    
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)

    with open(INFO_DIR / f"Diagnosis_for_{output_diagnosis_json_name}.json", "r", encoding="utf-8") as f:
        raw_commit_data = json.load(f)
    idx_count = 0

    for i in raw_commit_data.keys():
        bug_id = i
        input_text = raw_commit_data[i]["RC_PREDICTION"]

        problem_text = get_prompt(input_text)   
        with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
            f.write(problem_text)
            idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")
    return case_name
