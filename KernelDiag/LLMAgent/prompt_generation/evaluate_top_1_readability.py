import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json
from Utils.Instance import get_modified_functions_from_diff

def get_prompt(input_text):
    problem_text = f"""
# YOUR GOAL
    You are an expert in Linux kernel debugging and root-cause analysis.
    Your task is to assess the readability of the following diagnostic explanation.
    Evaluate the explanation based on:
    - whether the wording is clear and precise
    - whether the reasoning is presented in a coherent order
    - whether the explanation avoids unnecessary repetition or confusion
    - whether a software engineering researcher can easily follow the explanation
    - whether the explanation is concise yet sufficiently informative


# Output Format
    ## Provide:
    - Use the following 5-point Likert scale:
        1 = Very poor readability
        2 = Poor readability
        3 = Fair readability
        4 = Good readability
        5 = Excellent readability
    - A short rationale (3-6 sentences) explaining your reasoning.
    ## Format:
    ```
    [readability_score] 5
    [rationale] xxxxxxxxx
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


if __name__ == "__main__":

    case_name = f"evaluate_top_1_readability"

    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)

    with open(INFO_DIR / "Diagnosis.json", "r", encoding="utf-8") as f:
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
