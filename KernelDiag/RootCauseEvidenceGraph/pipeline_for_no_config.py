import sys
sys.path.extend([".", ".."])
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.step_agent import *

from RootCauseEvidenceGraph.utils import parsing_test_case, process_syscall_line
from RootCauseEvidenceGraph.prepare_problems import create_report_problem, create_log_problem, create_syscall_problem
from RootCauseEvidenceGraph.pipeline import create_problem_for_file_level, create_problem_for_method_level
from RootCauseEvidenceGraph.pipeline_common import EvidencePolicy, run_diagnosis_stage, run_evidence_stage
from RootCauseEvidenceGraph.experiment_runner import ExperimentHooks, ExperimentRunner
from RootCauseEvidenceGraph.experiment_specs import PRESETS


def prepare_problems_for_no_config_one(bug_id, data_loader):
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
    # print(f"Problem dir: {problem_dir}")
    problem_dir.mkdir(parents=True, exist_ok=True)
    create_report_problem(report, syscall_list_str, title, problem_dir / "problem_report_no_config.txt", has_config=False)
    # read from problem_dir / f"log.csv"
    df = pd.read_csv(problem_dir / f"log.csv")
    df_len = len(df)
    create_log_problem(syscall_list_str, problem_dir / "problem_log_no_config.txt", df_len, has_config=False)
    
    create_syscall_problem(syscall_list, syscall_list_str, small_test_case_list, problem_dir, has_config=False)
    
    



COMMIT_ID_FILE = INFO_DIR / "all_commit_id.json"
with open(COMMIT_ID_FILE, 'r') as f:
    commit_data = json.load(f)







def main_run_syscall(syscall_case_name, max_workers=2, per_instance_call_limit=30, llm_name="", force_rerun=False):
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
            min_graph_lines=4,
            required_artifacts=('graph.txt', 'explanation.txt'),
            worker_kwargs={'extra_files_flag': [1, 0], 'llm_name': llm_name},
        ),
        force_rerun=force_rerun,
        artifact_case_name=f"{syscall_case_name}{llm_name}",
        force_artifact_case_name=syscall_case_name,
    )


def main_run_log(log_case_name, max_workers=2, per_instance_call_limit=30, llm_name="", force_rerun=False):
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
            worker_kwargs={'extra_files_flag': [1, 0], 'problem_file_name': 'problem_log_no_config.txt', 'llm_name': llm_name},
        ),
        force_rerun=force_rerun,
        artifact_case_name=f"{log_case_name}{llm_name}",
    )


def main_run_report(report_case_name, max_workers, per_instance_call_limit=30, llm_name="", force_rerun=False):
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
            min_graph_lines=8,
            required_graph_text="type='Crash'",
            worker_kwargs={'extra_files_flag': [1, 0], 'problem_file_name': 'problem_report_no_config.txt', 'llm_name': llm_name},
        ),
        force_rerun=force_rerun,
        artifact_case_name=f"{report_case_name}{llm_name}",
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
        run_agent_kwargs={"extra_files_flag": [1, 0], "llm_name": ""},
    )


def main_run_diagnosis_for_method_level(bug_id_range, method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit=30, force_reran_all=False):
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
        run_agent_kwargs={"extra_files_flag": [1, 0], "llm_name": ""},
    )





def run_experiment():
    """Run the no-config experiment through the shared stage protocol."""
    spec = PRESETS["no-config"]
    data_loader = BasicDataLoader()
    hooks = ExperimentHooks(
        evidence={
            "syscall": lambda: main_run_syscall(spec.syscall_case, spec.max_workers, spec.per_instance_call_limit, spec.llm_name),
            "log": lambda: main_run_log(spec.log_case, spec.max_workers, spec.per_instance_call_limit, spec.llm_name),
            "report": lambda: main_run_report(spec.report_case, spec.max_workers, spec.per_instance_call_limit, spec.llm_name),
        },
        prepare_inputs=lambda ids: [prepare_problems_for_no_config_one(bug_id, data_loader) for bug_id in ids],
        prepare_file_problems=lambda ids: create_problem_for_file_level(
            ids, spec.syscall_case, spec.log_case, spec.report_case, spec.max_workers, has_config=False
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
