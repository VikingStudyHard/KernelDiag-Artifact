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



    
        



def main_run_syscall(syscall_case_name, max_workers=2, per_instance_call_limit=30, llm_name=""):
    return run_evidence_stage(
        bug_id_range,
        data_loader=BasicDataLoader(),
        commit_data=commit_data,
        run_agent=run_syscall_agent,
        case_name=syscall_case_name,
        max_workers=max_workers,
        per_instance_call_limit=per_instance_call_limit,
        policy=EvidencePolicy(
            stage='syscall',
            required_artifacts=('explanation.txt','graph.txt',),
            min_graph_lines=4,
            worker_kwargs={'llm_name': llm_name},
        ),
        force_rerun=False,
        artifact_case_name=f"{syscall_case_name}{llm_name}",
    )


def main_run_log(log_case_name, max_workers=2, per_instance_call_limit=30, llm_name=""):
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
            required_artifacts=('explanation.txt','graph.txt',),
            worker_kwargs={'llm_name': llm_name},
        ),
        force_rerun=False,
        artifact_case_name=f"{log_case_name}{llm_name}",
    )


def main_run_report(report_case_name, max_workers, per_instance_call_limit=30, llm_name=""):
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
            required_artifacts=('explanation.txt', 'graph.txt'),
            min_graph_lines=8,
            required_graph_text="type='Crash'",
            worker_kwargs={'llm_name': llm_name},
        ),
        force_rerun=False,
        artifact_case_name=f"{report_case_name}{llm_name}",
    )


def create_problem_for_file_level(bug_id_range, syscall_case_name, log_case_name, report_case_name, max_workers, llm_name):
    data_loader = BasicDataLoader()
    prepare_problems_in_parallel(
        bug_id_range,
        max_workers=max_workers,
        prepare_one=prepare_problem_for_file_level,
        data_loader=data_loader,
        prepare_args=(syscall_case_name, log_case_name, report_case_name, llm_name),
    )


def create_problem_for_method_level(bug_id_range, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, max_workers, llm_name):
    data_loader = BasicDataLoader()
    prepare_problems_in_parallel(
        bug_id_range,
        max_workers=max_workers,
        prepare_one=prepare_problem_for_method_level,
        data_loader=data_loader,
        prepare_args=(syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, llm_name),
    )



def main_run_diagnosis_for_file_level(bug_id_range, diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit=30, llm_name="", force_reran_all=False):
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
        combined_name=f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}",
        force_combined_name=f"{syscall_case_name}_{log_case_name}_{report_case_name}",
        run_agent_kwargs={"llm_name": llm_name},
    )


def main_run_diagnosis_for_method_level(bug_id_range, method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit, llm_name="", force_reran_all=False):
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
        combined_name=f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}",
        force_combined_name=f"{syscall_case_name}_{log_case_name}_{report_case_name}",
        run_agent_kwargs={"llm_name": llm_name},
    )



def run_experiment():
    """Run the qwen experiment through the shared stage protocol."""
    spec = PRESETS["qwen"]
    data_loader = BasicDataLoader()
    hooks = ExperimentHooks(
        evidence={
            "syscall": lambda: main_run_syscall(spec.syscall_case, spec.max_workers, spec.per_instance_call_limit, spec.llm_name),
            "log": lambda: main_run_log(spec.log_case, spec.max_workers, spec.per_instance_call_limit, spec.llm_name),
            "report": lambda: main_run_report(spec.report_case, spec.max_workers, spec.per_instance_call_limit, spec.llm_name),
        },
        prepare_file_problems=lambda ids: create_problem_for_file_level(
            ids, spec.syscall_case, spec.log_case, spec.report_case, spec.max_workers, spec.llm_name
        ),
        run_file_diagnosis=lambda: main_run_diagnosis_for_file_level(
            bug_id_range, spec.file_diagnosis_case, spec.syscall_case, spec.log_case,
            spec.report_case, spec.max_workers, spec.per_instance_call_limit, spec.llm_name
        ),
        prepare_method_problems=lambda ids: create_problem_for_method_level(
            ids, spec.syscall_case, spec.log_case, spec.report_case,
            spec.file_diagnosis_case, spec.max_workers, spec.llm_name
        ),
        run_method_diagnosis=lambda: main_run_diagnosis_for_method_level(
            bug_id_range, spec.method_diagnosis_case, spec.file_diagnosis_case,
            spec.syscall_case, spec.log_case, spec.report_case, spec.max_workers,
            spec.per_instance_call_limit, spec.llm_name
        ),
    )
    ExperimentRunner(spec, hooks, bug_id_range, data_loader).run()


if __name__ == "__main__":
    run_experiment()
