import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader


def get_prompt(logs):
    problem_text = f"""
# YOUR GOAL
    Convert kernel logs into a summary.

# INPUT DATA
{logs}

# ANALYSIS PROCEDURE
    Step 1: Read the logs
    Step 2: Business Flow Baseline Recording
    Step 3: Mandatory Deep Investigation (Data Provenance Rule)
        - Once a deviation or error or corrupted state is found (e.g., Logs with severe log level), perform recursive backtracking:
            Recursive Trace-to-Origin: Continue tracing back to the original function call that triggered the deviation.
    Step 4: Summary the Evidence.
        **OUTPUT FORMAT:**
        Provide your final answer in the following format:
        ```
        [SUMMARY]
        <your summary of the evidence>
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

def run_log_no_agent(case_name):


    # bug_id_range = ["3ac451d171eed4f6027b4c46176f6eda99e8547b"]
    data_loader = BasicDataLoader()
    output_dir =  data_loader.no_agent_problem_dir / case_name 
    output_dir.mkdir(parents=True, exist_ok=True)
    idx_count = 0
    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir()):
        bug_id = bug_path.stem
        if bug_id in bug_id_range and bug_path.is_file():
            log_df = pd.read_csv(data_loader.complete_structured_log_dir / f"{bug_id}.csv")
            df_filtered = log_df[~log_df['template_id'].isin(invalid_template_ids["no_sense"])]
            message_list = df_filtered["message"].tolist()
            log_text = ""
            for message in message_list[-500:]:
                log_text += f"{message}\n"
            count_token = estimate_tokens_word_based(log_text)
            if count_token['token_count'] > 60000:
                log_text = ""
                for message in message_list[-400:]:
                    log_text += f"{message}\n"
                count_token = estimate_tokens_word_based(log_text)
                if count_token['token_count'] > 60000:
                    log_text = ""
                    for message in message_list[-300:]:
                        log_text += f"{message}\n"
                
            problem_text = get_prompt(log_text)  
            with open(output_dir / f"{bug_id}.txt", "w", encoding="utf-8") as f:
                f.write(problem_text)
                idx_count += 1

    print(f"Total {idx_count} problems generated for case: {case_name} at {output_dir}")


