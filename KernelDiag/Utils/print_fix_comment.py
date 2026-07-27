import sys
sys.path.extend([".", ".."])

from CONSTANTS import *
import json
from Utils.Instance import load_bug_from_json
from process.BasicDataLoader import BasicDataLoader

data_loader = BasicDataLoader()

data_dir = INFO_DIR
data_dict = {}
if not os.path.exists(data_dir):
    os.makedirs(data_dir)
    
for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir(), desc="Processing bugs", unit="bug"):

    if bug_path.stem in bug_id_range and bug_path.is_file():
        kernel_bug = load_bug_from_json(bug_path)
        bug_id = kernel_bug.bug_id
        fix_commits = kernel_bug.raw_commits["fix-commits"]
        fix_comment_text = ""
        for i in range(len(fix_commits)):

            message = fix_commits[i]["message"]
            message_lines = message.strip().split("\n")
            end_index = len(message_lines)
            for j in reversed(range(len(message_lines))):
                line = message_lines[j]
                if line == "" and not message_lines[j-1].startswith("Link:") and not message_lines[j-1].startswith("LINK:"):  
                    end_index = j
                    break
            for k in message_lines[:end_index]:
                fix_comment_text += k + "\n"
        data_dict[bug_id] = fix_comment_text.strip()

with open(data_dir / "all_fix_comment.json", 'w') as f:
    json.dump(data_dict, f, indent=4)
print(len(data_dict))
