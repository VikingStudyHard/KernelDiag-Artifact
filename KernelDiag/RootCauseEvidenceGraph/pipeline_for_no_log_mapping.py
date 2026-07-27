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

def main_run_log_without_loc(log_case_name, max_workers=2, per_instance_call_limit=30):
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
            worker_kwargs={'log_with_loc': False},
        ),
        force_rerun=False,
    )


def create_problem_for_file_level(bug_id_range, syscall_case_name, log_case_name, report_case_name, max_workers):
    data_loader = BasicDataLoader()
    prepare_problems_in_parallel(
        bug_id_range,
        max_workers=max_workers,
        prepare_one=prepare_problem_for_file_level,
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
        expected_marker='[BUGGY_METHOD]',
        force_rerun_all=force_reran_all,
        parent_case_name=file_diagnosis_case_name,
    )



def prepare_no_log_location_problems_for_one(bug_id, data_loader):
    bug_path = KERNEL_BUGS_ROOT / f"{bug_id}"
    if not bug_path.exists():
        print(f"Bug {bug_id} not found in {bug_path}")
        return
    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    problem_dir_no_logging_loc = problem_dir / "log_wo_location"
    problem_dir_no_logging_loc.mkdir(parents=True, exist_ok=True)
    log_df = pd.read_csv(data_loader.complete_structured_log_dir / f"{bug_id}.csv")
    df_filtered = log_df[~log_df['template_id'].isin(invalid_template_ids["no_sense"])]
    df_filtered = df_filtered[["line_id","timestamp","process","message"]]
    df_filtered.to_csv(problem_dir_no_logging_loc / f"log.csv", index=False)
    print(f"Log Problem saved to {problem_dir_no_logging_loc / f'log.csv'}")



def run_experiment():
    """Run the no-log-mapping experiment through the shared stage protocol."""
    spec = PRESETS["no-log-mapping"]
    data_loader = BasicDataLoader()
    hooks = ExperimentHooks(
        evidence={
            "log": lambda: main_run_log_without_loc(spec.log_case, spec.max_workers, spec.per_instance_call_limit),
        },
        prepare_inputs=lambda ids: [prepare_no_log_location_problems_for_one(bug_id, data_loader) for bug_id in ids],
        prepare_file_problems=lambda ids: create_problem_for_file_level(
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
