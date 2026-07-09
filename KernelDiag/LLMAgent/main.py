import sys
sys.path.extend([".", ".."])
import os
import json
from concurrent.futures import ThreadPoolExecutor, as_completed


from LLMAgent.llm_helper import LLMHelper
from LLMAgent.config_set import settings
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
# 全局 LLMHelper 实例（线程安全）
_llm_helper_instance = None


def init_llm_helper(gpt_model):
    global _llm_helper_instance
    if _llm_helper_instance is None:
        try:
            llm_setting = getattr(settings, gpt_model)
            _llm_helper_instance = LLMHelper(
                llm_setting=llm_setting,
                # http_proxy="http://your_proxy_url"
            )
        except AttributeError:
            raise ValueError(f"Unsupported model: {gpt_model}")
    return _llm_helper_instance


def chat(gpt_model, prompt_res):
    llm_helper = init_llm_helper(gpt_model)
    llm_res = {}
    messages = [{"role": "user", "content": prompt_res}]
    try:
        completion = llm_helper.query_without_reason(messages, number_of_result=1)
        for idx, choice in enumerate(completion.choices):
            llm_res["answer"] = choice.message.content
            break
    except Exception as e:
            print(f"LLM查询失败: {str(e)}")
    
    return llm_res


def get_llm_res_by_thread_pool(case_name, gpt_model="DEEPSEEK3"):
    skip = 0
    will_run = 0
    max_workers = min(10, (os.cpu_count() or 1) * 2)  # 线程数可以多一些
    print("使用线程数:", max_workers)
    data_loader = BasicDataLoader()



    prompt_dir = data_loader.no_agent_problem_dir / case_name
    prompt_files = sorted(list(prompt_dir.glob("*.txt")))

    output_dir = data_loader.no_agent_output_dir / case_name
    output_dir.mkdir(parents=True, exist_ok=True)

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = {}

        # 提交所有任务
        for prompt_file in prompt_files:
            try:
                bug_id = prompt_file.stem
                output_path = output_dir / f"{bug_id}.json"

                # if output_path.exists():
                #     skip += 1
                #     continue

                with open(prompt_file, 'r', encoding='utf-8') as f:
                    prompt_res = f.read()

                future = executor.submit(chat, gpt_model, prompt_res)
                futures[future] = (bug_id, prompt_file.name)
                will_run += 1

            except Exception as e:
                print(f"任务提交失败 {prompt_file.name}: {str(e)}")

        print(f"跳过: {skip}, 待处理: {will_run}")

        # 收集结果
        completed_count = 0
        for future in as_completed(futures):
            bug_id, filename = futures[future]
            try:
                llm_res = future.result()
                if not llm_res:
                    print(f"LLM未返回结果: {bug_id}")
                    continue
                if llm_res["answer"] is None or llm_res["answer"].strip() == "":
                    print(f"[ERROR] {bug_id} LLM answer 为空")
                print(f"{bug_id} LLM返回结果成功: {len(llm_res)}")
                output_path = output_dir / f"{bug_id}.json"

                with open(output_path, 'w', encoding='utf-8') as out_f:
                    json.dump(llm_res, out_f, ensure_ascii=False, indent=4)

                completed_count += 1
                print(f"任务完成 [{completed_count}/{will_run}]: {bug_id}")

            except Exception as e:
                print(f"任务执行失败: {bug_id}, 错误: {str(e)}")


if __name__ == "__main__":

    # case_name = "evaluate_top_1_consistency_v2"
    # case_name = "evaluate_top_1_usefulness_v2"
    # case_name = "evaluate_top_1_readability"
    case_name = "evaluate_top_1_clarification"
    get_llm_res_by_thread_pool(case_name, "GPT52")
