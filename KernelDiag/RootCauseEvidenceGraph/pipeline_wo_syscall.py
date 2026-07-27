import sys
sys.path.extend([".", ".."])
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.step_agent import *
from RootCauseEvidenceGraph.pipeline_common import EvidencePolicy, prepare_problems_in_parallel, run_diagnosis_stage, run_evidence_stage
from RootCauseEvidenceGraph.experiment_runner import ExperimentHooks, ExperimentRunner
from RootCauseEvidenceGraph.experiment_specs import PRESETS


COMMIT_ID_FILE = INFO_DIR / "all_commit_id.json"
with open(COMMIT_ID_FILE, 'r') as f:
    commit_data = json.load(f)






def main_run_log_wo_syscall(log_case_name, max_workers=2, per_instance_call_limit=30):
    return run_evidence_stage(
        bug_id_range,
        data_loader=BasicDataLoader(),
        commit_data=commit_data,
        run_agent=run_log_agent,
        case_name=log_case_name,
        max_workers=max_workers,
        per_instance_call_limit=per_instance_call_limit,
        policy=EvidencePolicy(
            stage='log',
            required_artifacts=('graph.txt', 'explanation.txt'),
            worker_kwargs={'problem_file_name': 'problem_log_wo_syscall.txt'},
        ),
        force_rerun=False,
    )


def main_run_report_wo_syscall(report_case_name, max_workers, per_instance_call_limit=30):
    return run_evidence_stage(
        bug_id_range,
        data_loader=BasicDataLoader(),
        commit_data=commit_data,
        run_agent=run_report_agent,
        case_name=report_case_name,
        max_workers=max_workers,
        per_instance_call_limit=per_instance_call_limit,
        policy=EvidencePolicy(
            stage='report',
            required_artifacts=('graph.txt', 'explanation.txt'),
            worker_kwargs={'problem_file_name': 'problem_report_wo_syscall.txt'},
        ),
        force_rerun=False,
    )




def prepare_problem_for_file_level_wo_syscall(data_loader, bug_id, syscall_case_name, log_case_name, report_case_name):
    graphs_dir = data_loader.get_graph_for_multi_agent(bug_id)
    report_explanation_res, report_graph_res = get_graph_and_explanation(graphs_dir / report_case_name, "report")
    log_explanation_res, log_graph_res = get_graph_and_explanation(graphs_dir / log_case_name, "log")
    combination_problem = ""
    combination_problem += f"# Crash Report Evidence Graph:\n\n## Graph:\n\n```\n{report_graph_res}\n```\n\n## Explanation:\n\n```\n{report_explanation_res}\n```\n\n\n\n"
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




def create_problem_for_file_level_wo_syscall(bug_id_range, syscall_case_name, log_case_name, report_case_name, max_workers):
    data_loader = BasicDataLoader()
    prepare_problems_in_parallel(
        bug_id_range,
        max_workers=max_workers,
        prepare_one=prepare_problem_for_file_level_wo_syscall,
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

def prepare_problem_wo_syscall(bug_id, data_loader):
    bug_path = KERNEL_BUGS_ROOT / f"{bug_id}"
    if not bug_path.exists():
        print(f"Bug {bug_id} not found in {bug_path}")
        return 
    kernel_bug = load_bug_from_json(bug_path)
    title = kernel_bug.title
    report = kernel_bug.syz_report

    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    print(f"Problem dir: {problem_dir}")
    problem_dir.mkdir(parents=True, exist_ok=True)
    
    report_save_to_file = problem_dir / f"problem_report_wo_syscall.txt"
    report_res = f"\n# CRASH_TITLE:\n {title}\n\n# SYZKALLER_CRASH_REPORT:\n{report}\n\n# KERNEL_CONFIG_FILE:\n/root/.config\n\n"
    with open(report_save_to_file, "w") as f:
        f.write(report_res)
    log_save_to_file = problem_dir / f"problem_log_wo_syscall.txt"
    log_res = f"\n# LOG_PATH:\n/root/log.csv\n\n# KERNEL_CONFIG_FILE:\n/root/.config\n\n"
    with open(log_save_to_file, "w") as f:
        f.write(log_res)


def run_experiment():
    """Run the wo-syscall experiment through the shared stage protocol."""
    spec = PRESETS["wo-syscall"]
    data_loader = BasicDataLoader()
    hooks = ExperimentHooks(
        evidence={
            "log": lambda: main_run_log_wo_syscall(spec.log_case, spec.max_workers, spec.per_instance_call_limit),
            "report": lambda: main_run_report_wo_syscall(spec.report_case, spec.max_workers, spec.per_instance_call_limit),
        },
        prepare_inputs=lambda ids: [prepare_problem_wo_syscall(bug_id, data_loader) for bug_id in ids],
        prepare_file_problems=lambda ids: create_problem_for_file_level_wo_syscall(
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
