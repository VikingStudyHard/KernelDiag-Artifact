

from CONSTANTS import *
import json
from Utils.Instance import load_bug_from_json
from process.BasicDataLoader import BasicDataLoader

data_loader = BasicDataLoader()

data_dir = data_loader.info_dir
data_dict = {}
if not os.path.exists(data_dir):
    os.makedirs(data_dir)
for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir(), desc="Processing bugs", unit="bug"):

    if bug_path.stem in bug_id_range and bug_path.is_file():
        kernel_bug = load_bug_from_json(bug_path)
        bug_id = kernel_bug.bug_id
        commit_id = kernel_bug.parent_of_fix_commit
        kernel_config = kernel_bug.kernel_config
        data_dict [bug_id] = {
            "commit_id": commit_id,
        }
with open(data_dir / "all_commit_id.json", 'w') as f:
    json.dump(data_dict, f, indent=4)
print(len(data_dict))
