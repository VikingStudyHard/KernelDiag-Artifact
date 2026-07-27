import sys
sys.path.extend([".", ".."])
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.step_agent import *
from RootCauseEvidenceGraph.pipeline_common import prepare_problems_in_parallel, run_diagnosis_stage
from RootCauseEvidenceGraph.experiment_runner import ExperimentHooks, ExperimentRunner
from RootCauseEvidenceGraph.experiment_specs import PRESETS



COMMIT_ID_FILE = INFO_DIR / "all_commit_id.json"
with open(COMMIT_ID_FILE, 'r') as f:
    commit_data = json.load(f)



    




def prepare_problem_for_file_level_with_single_agent(data_loader, bug_id, syscall_case_name, log_case_name, report_case_name):

    log_df = pd.read_csv(data_loader.complete_structured_log_dir / f"{bug_id}.csv")
    df_filtered = log_df[~log_df['template_id'].isin(invalid_template_ids["no_sense"])]
    message_list = df_filtered["message"].tolist()

    
    combination_problem = "\n# Test Case:\n"
    bug_path = KERNEL_BUGS_ROOT / f"{bug_id}"
    kernel_bug = load_bug_from_json(bug_path)
    test_case = kernel_bug.syz_reproducer
    syscall_list = parsing_test_case(test_case)
    temp_syscall_list = [f"'{syscall}'" for i, syscall in enumerate(syscall_list)]
    syscall_list_str = f"[{', '.join(temp_syscall_list)}]"
    combination_problem += f"{syscall_list_str}\n\n"
    report = kernel_bug.syz_report

    combination_problem += f"# Crash Report:\n{report}\n\n"
    combination_problem += f"# Log: \n"
    for message in message_list[-500:]:
        combination_problem += f"{message}\n"
    combination_problem += f"\n"
    combination_problem += f"# KERNEL_CONFIG_FILE:\n/root/.config\n\n"

    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    
    save_dir = problem_dir / "problem_combination"
    if not save_dir.exists():
        save_dir.mkdir(parents=True, exist_ok=True)
    save_to_file = save_dir / f"{syscall_case_name}_{log_case_name}_{report_case_name}.txt"
    with open(save_to_file, "w") as f:
        f.write(combination_problem)
    print(f"Combination Problem saved to {save_to_file}")




def create_problem_for_file_level_single_agent(bug_id_range, syscall_case_name, log_case_name, report_case_name, max_workers):
    data_loader = BasicDataLoader()
    prepare_problems_in_parallel(
        bug_id_range,
        max_workers=max_workers,
        prepare_one=prepare_problem_for_file_level_with_single_agent,
        data_loader=data_loader,
        prepare_args=(syscall_case_name, log_case_name, report_case_name),
    )


def create_problem_for_method_level(bug_id_range, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, max_workers):
    data_loader = BasicDataLoader()
    prepare_problems_in_parallel(
        bug_id_range,
        max_workers=max_workers,
        prepare_one=prepare_problem_for_method_level,
        data_loader=data_loader,
        prepare_args=(syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name),
    )



def main_run_diagnosis_for_file_level(bug_id_range, diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit=30, force_reran_all=False):
    return run_diagnosis_stage(
        bug_id_range,
        data_loader=BasicDataLoader(),
        commit_data=commit_data,
        run_agent=run_diagnosis_agent_for_file_level,
        diagnosis_case_name=diagnosis_case_name,
        syscall_case_name=syscall_case_name,
        log_case_name=log_case_name,
        report_case_name=report_case_name,
        max_workers=max_workers,
        per_instance_call_limit=per_instance_call_limit,
        expected_marker='[BUGGY_FILE]',
        force_rerun_all=force_reran_all,
    )


def main_run_diagnosis_for_method_level(bug_id_range, method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit, force_reran_all=False):
    return run_diagnosis_stage(
        bug_id_range,
        data_loader=BasicDataLoader(),
        commit_data=commit_data,
        run_agent=run_diagnosis_agent_for_method_level,
        diagnosis_case_name=method_diagnosis_case_name,
        syscall_case_name=syscall_case_name,
        log_case_name=log_case_name,
        report_case_name=report_case_name,
        max_workers=max_workers,
        per_instance_call_limit=per_instance_call_limit,
        expected_marker='BUGGY_METHOD',
        force_rerun_all=force_reran_all,
        parent_case_name=file_diagnosis_case_name,
    )




def run_experiment():
    """Run the single-agent experiment through the shared stage protocol."""
    spec = PRESETS["single-agent"]
    data_loader = BasicDataLoader()
    hooks = ExperimentHooks(
        evidence={

        },
        prepare_file_problems=lambda ids: create_problem_for_file_level_single_agent(
            ids, spec.syscall_case, spec.log_case, spec.report_case, spec.max_workers
        ),
        run_file_diagnosis=lambda: main_run_diagnosis_for_file_level(
            bug_id_range, spec.file_diagnosis_case, spec.syscall_case, spec.log_case,
            spec.report_case, spec.max_workers, spec.per_instance_call_limit
        ),
        prepare_method_problems=lambda ids: create_problem_for_method_level(
            ids, spec.syscall_case, spec.log_case, spec.report_case,
            spec.file_diagnosis_case, spec.max_workers
        ),
        run_method_diagnosis=lambda: main_run_diagnosis_for_method_level(
            bug_id_range, spec.method_diagnosis_case, spec.file_diagnosis_case,
            spec.syscall_case, spec.log_case, spec.report_case, spec.max_workers,
            spec.per_instance_call_limit
        ),
    )
    ExperimentRunner(spec, hooks, bug_id_range, data_loader).run()


if __name__ == "__main__":
    run_experiment()
