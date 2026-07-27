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





def prepare_problem_for_file_level_wo_report(data_loader, bug_id, syscall_case_name, log_case_name, report_case_name):
    graphs_dir = data_loader.get_graph_for_multi_agent(bug_id)
    log_explanation_res, log_graph_res = get_graph_and_explanation(graphs_dir / log_case_name, "log")

    combination_problem = "\n# Test Case Evidence Graph\n"
    bug_path = KERNEL_BUGS_ROOT / f"{bug_id}"
    kernel_bug = load_bug_from_json(bug_path)
    test_case = kernel_bug.syz_reproducer
    syscall_list = parsing_test_case(test_case)
    syscall_range = range(len(syscall_list))
    if bug_id == "39ab3e5efebf884fd72eef1df306285bffcdaa56":
        syscall_range = [0,1,2,4,5,9,10,17,18,19,20,21]
    elif bug_id == "a1a049fcf154a2c466232111c09a030ac656a833":
        syscall_range = [0,1,2,4,5,6,9,20,21]

    for i in syscall_range:
        syscall = syscall_list[i]
        syscall_num = f"syscall_{i}"
        syscall_explanation_res, syscall_graph_res = get_graph_and_explanation(graphs_dir / syscall_case_name, syscall_num)
        combination_problem += f"## SYSCALL_LIST[{i}]: '{syscall}'\n\n### Graph:\n\n```\n{syscall_graph_res}\n```\n\n### Explanation: \n\n```\n{syscall_explanation_res}\n```\n\n\n\n"
    
    # combination_problem += f"# Crash Report Evidence Graph:\n\n## Graph:\n\n```\n{report_graph_res}\n```\n\n## Explanation:\n\n```\n{report_explanation_res}\n```\n\n\n\n"
    combination_problem += f"# Log Evidence Graph:\n\n## Graph:\n\n```\n{log_graph_res}\n```\n\n## Explanation:\n\n```\n{log_explanation_res}\n```\n\n\n\n" 
    combination_problem += f"# KERNEL_CONFIG_FILE:\n/root/.config\n\n\n\n"

    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    
    save_dir = problem_dir / "problem_combination"
    if not save_dir.exists():
        save_dir.mkdir(parents=True, exist_ok=True)
    save_to_file = save_dir / f"{syscall_case_name}_{log_case_name}_{report_case_name}.txt"
    with open(save_to_file, "w") as f:
        f.write(combination_problem)
    print(f"Combination Problem saved to {save_to_file}")




def create_problem_for_file_level_wo_report(bug_id_range, syscall_case_name, log_case_name, report_case_name, max_workers):
    data_loader = BasicDataLoader()
    prepare_problems_in_parallel(
        bug_id_range,
        max_workers=max_workers,
        prepare_one=prepare_problem_for_file_level_wo_report,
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



def main_run_diagnosis_for_file_level_wo_report(bug_id_range, diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit=30, force_reran_all=False):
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
        expected_marker='BUGGY_FILE',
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
    """Run the wo-report experiment through the shared stage protocol."""
    spec = PRESETS["wo-report"]
    data_loader = BasicDataLoader()
    hooks = ExperimentHooks(
        evidence={

        },
        prepare_file_problems=lambda ids: create_problem_for_file_level_wo_report(
            ids, spec.syscall_case, spec.log_case, spec.report_case, spec.max_workers
        ),
        run_file_diagnosis=lambda: main_run_diagnosis_for_file_level_wo_report(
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
