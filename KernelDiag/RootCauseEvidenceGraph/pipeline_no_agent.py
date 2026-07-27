import sys
sys.path.extend([".", ".."])
import shutil
from CONSTANTS import *
from LLMAgent.prompt_generation.get_prompt_for_syscall_no_agent import run_syscall_no_agent
from LLMAgent.prompt_generation.get_prompt_for_log_no_agent import run_log_no_agent
from LLMAgent.prompt_generation.get_prompt_for_report_no_agent import run_report_no_agent

from LLMAgent.prompt_generation.get_prompt_for_diag_METHOD_no_agent import run_diag_method_no_agent
from LLMAgent.prompt_generation.get_prompt_for_diag_FILE_no_agent import run_diag_file_no_agent
from LLMAgent.main import get_llm_res_by_thread_pool
from LLMAgent.results_evaluation import run_localization_evaluation
from LLMAgent.prompt_generation.get_prompt_for_diagnosis_no_agent import run_diag_no_agent
from RootCauseEvidenceGraph.experiment_specs import PRESETS



def run_experiment():
    """Evaluate the already-generated direct-query experiment artifacts."""
    from Utils.auto_LLM_evaluation import run_auto_evaluation

    spec = PRESETS["direct-query"]
    if spec.model == "deepseek-v3":
        gpt_model = "DEEPSEEK3"

    run_syscall_no_agent(spec.syscall_case)
    get_llm_res_by_thread_pool(spec.syscall_case, gpt_model)

    run_log_no_agent(spec.log_case)
    get_llm_res_by_thread_pool(spec.log_case, gpt_model)
    
    run_report_no_agent(spec.report_case)
    get_llm_res_by_thread_pool(spec.report_case, gpt_model)
    
    run_diag_file_no_agent(spec.file_diagnosis_case)
    get_llm_res_by_thread_pool(spec.file_diagnosis_case, gpt_model)

    run_localization_evaluation(spec.file_diagnosis_case)
    
    run_diag_method_no_agent(spec.method_diagnosis_case)
    get_llm_res_by_thread_pool(spec.method_diagnosis_case, gpt_model)
    run_localization_evaluation(spec.method_diagnosis_case)

    run_diag_no_agent(spec.top1_case)
    get_llm_res_by_thread_pool(spec.top1_case, gpt_model)

    run_auto_evaluation(
        spec.name,
        spec.syscall_case,
        spec.log_case,
        spec.report_case,
        spec.file_diagnosis_case,
        spec.method_diagnosis_case,
        spec.top1_case,
        spec.llm_name,
    )


if __name__ == "__main__":
    run_experiment()
