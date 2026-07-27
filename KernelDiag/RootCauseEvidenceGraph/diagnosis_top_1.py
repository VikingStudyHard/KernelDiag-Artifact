import sys
sys.path.extend([".", ".."])
import shutil
import concurrent.futures
import time
from CONSTANTS import *
from process.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.step_agent import *
from RootCauseEvidenceGraph.parsing_agent_output import parsing_by_BUGGY_METHOD
from tqdm import tqdm
from RootCauseEvidenceGraph.pipeline_common import StageIncompleteError

COMMIT_ID_FILE = INFO_DIR / "all_commit_id.json"
with open(COMMIT_ID_FILE, 'r') as f:
    commit_data = json.load(f)

def clear_directory(folder_path):
    """清空指定文件夹（删除并重新创建）"""
    path = Path(folder_path)
    
    if path.exists() and path.is_dir():
        # 删除整个文件夹
        shutil.rmtree(path)
        # 重新创建空文件夹
        path.mkdir(parents=True, exist_ok=True)
        print(f"已清空文件夹: {path}")
    else:
        print(f"文件夹不存在或不是目录: {path}")

def clear_files(folder_path):
    path = Path(folder_path)
    
    if path.exists() and path.is_dir():
        explanation_file = path / "explanation.txt"
        if explanation_file.exists():
            explanation_file.unlink()
            print(f"已删除文件: {explanation_file}")
        graph_file = path / "graph.txt"
        if graph_file.exists():
            graph_file.unlink()
            print(f"已删除文件: {graph_file}")
    else:
        print(f"文件夹不存在或不是目录: {path}")

    
def prepare_problem_for_top_1(data_loader, bug_id, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, method_diagnosis_case_name, case_name, llm_name):
    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    problem_combination_dir = problem_dir / "problem_combination"
    problem_combination_file = problem_combination_dir / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.txt"
    with open(problem_combination_file, "r") as f:
        combination_problem = f.read()
    
    file_graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / file_diagnosis_case_name / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}"
    file_explanation_file = file_graph_dir / "download_dir" / "explanation.txt"
    with open(file_explanation_file, "r") as f:
        file_explanation_res = f.read()

    method_graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / method_diagnosis_case_name / file_diagnosis_case_name / f"{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}"
    method_explanation_file = method_graph_dir / "download_dir" / "explanation.txt"
    with open(method_explanation_file, "r") as f:
        method_explanation_res = f.read()
    
    buggy_methods = parsing_by_BUGGY_METHOD(method_explanation_file)
    top_1_method = buggy_methods['1']
    if top_1_method[1]:
        top_1_res = f"{top_1_method[0]}({top_1_method[1]})\n"
    else:
        top_1_res = f"{top_1_method[0]}\n"
    
    

    res = f"====================== EVIDENCE_SUBGRAPHS ======================\n{combination_problem}\n\n\n\n"
    res += f"====================== FILE_LEVEL_DIAGNOSIS ======================\n{file_explanation_res}\n\n\n\n"
    res += f"====================== METHOD_LEVEL_DIAGNOSIS ======================\n{method_explanation_res}\n\n\n\n"
    res += f"====================== TOP_1_METHOD ======================\n\n{top_1_res}\n\n\n\n"


    save_dir = problem_dir / "problem_diagnosis" 
    if not save_dir.exists():
        save_dir.mkdir(parents=True, exist_ok=True)
    save_to_file = save_dir / f"{case_name}{llm_name}_{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.txt"
    with open(save_to_file, "w") as f:
        f.write(res)
    print(f"Combination Problem for Method Level saved to {save_to_file}")


def create_problem_for_top_1(bug_id_range, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, method_diagnosis_case_name, case_name, llm_name, max_workers):
    data_loader = BasicDataLoader()
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        for bug_id in bug_id_range:

            future = executor.submit(prepare_problem_for_top_1, data_loader, bug_id, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, method_diagnosis_case_name, case_name, llm_name)
            futures.append(future)
        
        # 等待所有任务完成
        print(f"Submitted {len(futures)} tasks to thread pool. Waiting for completion...")
        concurrent.futures.wait(futures)
        failures = []
        for future in futures:
            try:
                future.result()
            except Exception as exc:
                failures.append(exc)
        if failures:
            raise RuntimeError(
                f"{len(failures)} Top-1 problem preparation task(s) failed"
            ) from failures[0]
        print(f"All combination processing tasks completed: {len(bug_id_range)}")


def run_diagnosis_agent_for_top_1(data_loader, bug_id, base_commit, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, method_diagnosis_case_name, case_name, llm_name, per_instance_call_limit=30):
    config_file = SWE_CONFIG_YAML / f"{case_name}.yaml"
    problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    thought_action_log_dir = data_loader.get_thought_action_log_for_multi_agent(bug_id) / f"{case_name}{llm_name}_{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}"
    if not thought_action_log_dir.exists():
        thought_action_log_dir.mkdir(parents=True, exist_ok=True)

    extra_files = [
        str(METHOD_INFO_DIR / f"{bug_id}" / "all_methods.json"),
        str(problem_dir / ".config"),
    ]

    problem_file = problem_dir / f"problem_diagnosis" / f"{case_name}{llm_name}_{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}.txt"
    graph_dir = data_loader.get_graph_for_multi_agent(bug_id) / f"{case_name}{llm_name}_{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}"
    if not graph_dir.exists():
        graph_dir.mkdir(parents=True, exist_ok=True)
    output_log_file = thought_action_log_dir / f"output_{case_name}{llm_name}.log"
    execution_time_file = thought_action_log_dir / f"execution_time_{case_name}{llm_name}.log"

    run_agent(base_commit, config_file, problem_file, extra_files, graph_dir, output_log_file, execution_time_file, per_instance_call_limit, llm_name)

def main_run_diagnosis_for_top_1(bug_id_range, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, method_diagnosis_case_name, case_name, llm_name, max_workers, per_instance_call_limit, force_reran_all=False, max_attempts=5, retry_delay_seconds=5.0, _attempt=1):
    data_loader = BasicDataLoader()
    
    def should_rerun_diagnosis(bug_id):
        """检查是否需要重新运行诊断"""
        # 构建路径
        download_dir = data_loader.get_graph_for_multi_agent(bug_id) / f"{case_name}{llm_name}_{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}" / "download_dir"
        thought_action_log_file = data_loader.get_thought_action_log_for_multi_agent(bug_id) / f"{case_name}{llm_name}_{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}" / f"output_{case_name}{llm_name}.log"
        
        # 缓存文件内容
        explanation_content = None
        log_content = None
        
        def read_explanation_content():
            nonlocal explanation_content
            if explanation_content is None and (download_dir / "explanation.txt").exists():
                try:
                    explanation_content = (download_dir / "explanation.txt").read_text(encoding='utf-8')
                except Exception as e:
                    print(f"读取explanation.txt失败: {e}")
                    explanation_content = ""
            return explanation_content
        
        def read_log_content():
            nonlocal log_content
            if log_content is None and thought_action_log_file.exists():
                try:
                    log_content = thought_action_log_file.read_text(encoding='utf-8')
                except Exception as e:
                    print(f"读取日志文件失败: {e}")
                    log_content = ""
            return log_content
        
        # 定义检查条件（按优先级）
        conditions = [
            # 条件1: download_dir不存在
            (not download_dir.exists(),
             f"不存在download_dir: {download_dir}"),
            
            # 条件2: 缺少explanation.txt
            (not (download_dir / "explanation.txt").exists(),
             "不存在explanation.txt"),

            ((download_dir / "explanation.txt").exists() and not read_explanation_content().strip(),
             "explanation.txt为空"),

            (not thought_action_log_file.exists(),
             f"不存在thought_action_log_file: {thought_action_log_file}"),

            (thought_action_log_file.exists() and not read_log_content().strip(),
             "thought_action_log_file为空"),
            
        ]
        
        # 按顺序检查
        for condition_func, reason in conditions:
            if condition_func:
                return True, reason, download_dir
        
        return False, None, None
    
    # 第一阶段：收集需要处理的任务
    diagnosis_tasks = []  # 需要运行diagnosis_agent的任务
    print(f"开始检查 {len(bug_id_range)} 个bug的diagnosis...")

    if not force_reran_all:        
        with tqdm(bug_id_range, desc="检查bugs的diagnosis", unit="bug") as pbar:
            for bug_id in pbar:
                need_rerun, reason, download_dir = should_rerun_diagnosis(bug_id)
                
                if need_rerun:
                    print(f"\nBug {bug_id}: {reason}")
                    
                    # 清理目录
                    if download_dir and download_dir.exists():
                        clear_files(download_dir)
                    
                    # 根据条件决定运行哪个agent
                    base_commit = commit_data[bug_id]["commit_id"]
                    
                    # 需要重新运行diagnosis_agent
                    task_info = (bug_id, base_commit)
                    diagnosis_tasks.append(task_info)
    else:
        for bug_id in bug_id_range:
            
            download_dir = data_loader.get_graph_for_multi_agent(bug_id) / f"{case_name}{llm_name}_{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}{llm_name}_{log_case_name}{llm_name}_{report_case_name}{llm_name}" / "download_dir"
            if download_dir and download_dir.exists():
                clear_files(download_dir)
            task_info = (bug_id, commit_data[bug_id]["commit_id"])
            diagnosis_tasks.append(task_info)
    
    # 第二阶段：并行处理任务
    total_tasks = len(diagnosis_tasks)
    
    if total_tasks == 0:
        print("\n所有bug的diagnosis都已完整，无需处理")
        return
    
    print(f"\n开始处理 {total_tasks} 个diagnosis任务...")


    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {}
        
        # 提交诊断任务
        for task_info in diagnosis_tasks:
            bug_id, base_commit = task_info  
            future = executor.submit(
                run_diagnosis_agent_for_top_1,
                data_loader,
                bug_id,
                base_commit,
                syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, method_diagnosis_case_name, 
                case_name,
                llm_name, 
                per_instance_call_limit
            )
            future_to_task[future] = bug_id

        
        # 等待并处理结果
        with tqdm(total=len(future_to_task), desc="处理diagnosis任务", unit="task") as pbar:
            failures = []
            
            for future in concurrent.futures.as_completed(future_to_task):
                bug_id = future_to_task[future]
                
                try:
                    result = future.result()

                except Exception as e:
                    error_msg = f"Bug {bug_id} 处理失败: {e}"
                    failures.append(error_msg)
                    print(f"\n{error_msg}")
                finally:
                    pbar.update(1)
    
    # 输出统计信息
    print(f"\n{'='*60}")
    print("诊断任务完成统计:")
    print(f"  成功: {total_tasks - len(failures)} 个")
    print(f"  失败: {len(failures)} 个")
    
    if failures:
        print("\n失败的bug列表:")
        for failure in failures[:10]:  # 只显示前10个失败
            print(f"  {failure}")
        if len(failures) > 10:
            print(f"  ... 还有 {len(failures) - 10} 个失败")
    
    print(f"{'='*60}")

    remaining = [
        (bug_id, should_rerun_diagnosis(bug_id)[1])
        for bug_id in bug_id_range
        if should_rerun_diagnosis(bug_id)[0]
    ]
    if not remaining:
        print(f"{case_name}阶段的全部case均已通过产物校验")
        return

    pending_labels = [f"{bug_id}: {reason}" for bug_id, reason in remaining]
    if _attempt >= max_attempts:
        raise StageIncompleteError(case_name, _attempt, pending_labels)

    print(
        f"{case_name}阶段仍有 {len(remaining)} 个case不完整；"
        f"{retry_delay_seconds:g} 秒后进行第 {_attempt + 1}/{max_attempts} 次尝试"
    )
    if retry_delay_seconds > 0:
        time.sleep(retry_delay_seconds)
    return main_run_diagnosis_for_top_1(
        bug_id_range,
        syscall_case_name,
        log_case_name,
        report_case_name,
        file_diagnosis_case_name,
        method_diagnosis_case_name,
        case_name,
        llm_name,
        max_workers,
        per_instance_call_limit,
        force_reran_all=False,
        max_attempts=max_attempts,
        retry_delay_seconds=retry_delay_seconds,
        _attempt=_attempt + 1,
    )





            

            
