import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from Utils.Instance import load_bug_from_json
from RootCauseEvidenceGraph.experiment_specs import FULL

def create_report_problem(report, syscall_list_str, crash_title, save_to_file, has_config=True):
    res = f"\n# SYSCALL_LIST:\n{syscall_list_str}\n\n# CRASH_TITLE:\n {crash_title}\n\n# SYZKALLER_CRASH_REPORT:\n{report}\n\n"
    if has_config:
        res += "# KERNEL_CONFIG_FILE:\n/root/.config\n\n"
    with open(save_to_file, "w") as f:
        f.write(res)
    # print(f"Report Problem saved to {save_to_file}")
    return res

def create_log_problem(syscall_list_str, save_to_file, df_filtered_len, has_config=True):
    res = f"\n# SYSCALL_LIST:\n{syscall_list_str}\n\n# LOG_PATH:\n/root/log.csv\n\n# LOG_FILE_LEN:\n{df_filtered_len}\n\n"
    if has_config:
        res += "# KERNEL_CONFIG_FILE:\n/root/.config\n\n"
    with open(save_to_file, "w") as f:
        f.write(res)
    # print(f"Log Problem saved to {save_to_file}")
    return res


def create_syscall_problem(syscall_list, syscall_list_str, small_test_case_list, save_to_dir, has_config=True):
    for i in range(len(syscall_list)):
        small_test_case = '\n'.join(small_test_case_list)
        invocations = []
        for j in range(len(small_test_case_list)):
            if small_test_case_list[j].strip().startswith("#"):
                continue
            invocations.append(f"{small_test_case_list[j]}")
        res = f"\n# SYZKALLER_TEST_CASE:\n```\n{small_test_case}\n```\n\n# SYSCALL_LIST:\n{syscall_list_str}\n\n# TARGET_SYSCALL:\nSYSCALL_LIST[{i}]: '{syscall_list[i]}'\n\nInvocation for TARGET_SYSCALL:\n```\n{invocations[i]}\n```\n\n"
        if has_config:
            res += "# KERNEL_CONFIG_FILE:\n/root/.config\n\n"
            save_to_file = save_to_dir / f"problem_syscall_{i}.txt"
        else:
            save_to_file = save_to_dir / f"problem_syscall_{i}_no_config.txt"
        with open(save_to_file, "w") as f:
            f.write(res)
        # print(f"Syscall Problem {i} saved to {save_to_file}")


def prepare_problems_for_one(bug_id, data_loader):
    bug_path = KERNEL_BUGS_ROOT / f"{bug_id}"
    if not bug_path.exists():
        print(f"Bug {bug_id} not found in {bug_path}")
        return
    kernel_bug = load_bug_from_json(bug_path)
    title = kernel_bug.title
    report = kernel_bug.syz_report
    test_case = kernel_bug.syz_reproducer
    syscall_list = parsing_test_case(test_case)
    temp_syscall_list = [f"'{syscall}'" for i, syscall in enumerate(syscall_list)]
    syscall_list_str = f"[{', '.join(temp_syscall_list)}]"
    small_test_case_list = process_syscall_line(test_case)

    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    print(f"Problem dir: {problem_dir}")
    problem_dir.mkdir(parents=True, exist_ok=True)
    create_report_problem(report, syscall_list_str, title, problem_dir / "problem_report.txt")


    log_df = pd.read_csv(data_loader.complete_structured_log_dir / f"{bug_id}.csv")
    df_filtered = log_df[~log_df['template_id'].isin(invalid_template_ids["no_sense"])]
    df_filtered = df_filtered[["line_id","timestamp","process","message","location","level"]]
    df_filtered.to_csv(problem_dir / f"log.csv", index=False)
    df_filtered_len = len(df_filtered)
    print(f"Log Problem saved to {problem_dir / f'log.csv'}")
    create_log_problem(syscall_list_str, problem_dir / "problem_log.txt", df_filtered_len)
    
    create_syscall_problem(syscall_list, syscall_list_str, small_test_case_list, problem_dir)
    

    config_file = problem_dir / f'.config'
        
    kernel_config = kernel_bug.kernel_config
    with open(config_file, "w") as f:
        f.write(kernel_config)

    print(f"Save config file to {problem_dir / f'.config'}")
    





    

    


