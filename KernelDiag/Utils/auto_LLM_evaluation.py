import sys
sys.path.extend([".", ".."])
from CONSTANTS import *


from Utils.get_diagnosis_res import get_diagnosis_json
from LLMAgent.prompt_generation.evaluate_top_1_clarification import evaluate_by_clarification
from LLMAgent.prompt_generation.evaluate_top_1_consistency import evaluate_by_consistency
from LLMAgent.prompt_generation.evaluate_top_1_usefulness import evaluate_by_usefulness
from LLMAgent.main import get_llm_res_by_thread_pool
from LLMAgent.diagnosis_evaluation import run_evaluation



def run_auto_evaluation(output_diagnosis_json_name, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, method_diagnosis_case_name, diagnosis_case_name, llm_name):

    ranking_file = get_diagnosis_json(output_diagnosis_json_name, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, method_diagnosis_case_name, diagnosis_case_name, llm_name)

    clarification_case_name = evaluate_by_clarification(output_diagnosis_json_name, llm_name)
    get_llm_res_by_thread_pool(clarification_case_name, "GPT52")

    consistency_case_name = evaluate_by_consistency(output_diagnosis_json_name, llm_name)
    get_llm_res_by_thread_pool(consistency_case_name, "GPT52")

    usefulness_case_name = evaluate_by_usefulness(output_diagnosis_json_name, llm_name)
    get_llm_res_by_thread_pool(usefulness_case_name, "GPT52")

    run_evaluation(consistency_case_name, ranking_file)
    run_evaluation(usefulness_case_name, ranking_file)
    run_evaluation(clarification_case_name, ranking_file)

