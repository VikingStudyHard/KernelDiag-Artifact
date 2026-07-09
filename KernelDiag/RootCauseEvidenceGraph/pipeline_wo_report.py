import sys
sys.path.extend([".", ".."])
import shutil
import concurrent.futures
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
from RootCauseEvidenceGraph.step_agent import *
from RootCauseEvidenceGraph.parsing_agent_output import main_parsing_for_file_level, main_parsing_for_method_level
from evaluation.get_metrics import print_metrics, record_rankings
from tqdm import tqdm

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
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        for bug_id in bug_id_range:

            future = executor.submit(prepare_problem_for_file_level_wo_report, data_loader, bug_id, syscall_case_name, log_case_name, report_case_name)
            futures.append(future)
        
        # 等待所有任务完成
        print(f"Submitted {len(futures)} tasks to thread pool. Waiting for completion...")
        concurrent.futures.wait(futures)
        print("All combination processing tasks completed.")


def create_problem_for_method_level(bug_id_range, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, max_workers):
    data_loader = BasicDataLoader()
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        for bug_id in bug_id_range:
            future = executor.submit(prepare_problem_for_method_level, data_loader, bug_id, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name)    
            futures.append(future)
        
        # 等待所有任务完成
        print(f"Submitted {len(futures)} tasks to thread pool. Waiting for completion...")
        concurrent.futures.wait(futures)
        print("All combination processing tasks completed.")



def main_run_diagnosis_for_file_level_wo_report(bug_id_range, diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit=30, force_reran_all=False):
    """运行诊断代理的主函数 - 优化版本"""
    data_loader = BasicDataLoader()
    
    def should_rerun_diagnosis(bug_id):
        """检查是否需要重新运行诊断"""
        # 构建路径
        combined_name = f"{syscall_case_name}_{log_case_name}_{report_case_name}"
        download_dir = data_loader.get_graph_for_multi_agent(bug_id) / diagnosis_case_name / combined_name / "download_dir"
        thought_action_log_file = data_loader.get_thought_action_log_for_multi_agent(bug_id) / diagnosis_case_name / f"output_{combined_name}.log"
        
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
            
            # 条件3: explanation.txt中不存在[BUGGY_FILE]
            (read_explanation_content() and 
                     "BUGGY_FILE" not in read_explanation_content(),
             "explanation.txt中不存在BUGGY_FILE"), 
            
            # 条件4: thought_action_log_file不存在
            (not thought_action_log_file.exists(),
             f"不存在thought_action_log_file: {thought_action_log_file}"),
            
            # 条件5: 包含bash-$DISCUSSION
            (read_log_content() and "bash-$DISCUSSION" in read_log_content(),
             "thought_action_log_file中包含bash-$DISCUSSION")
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
                    task_info = (bug_id, base_commit, 
                                diagnosis_case_name, syscall_case_name, 
                                log_case_name, report_case_name)
                    diagnosis_tasks.append(task_info)
    else:
        for bug_id in bug_id_range:
            combined_name = f"{syscall_case_name}_{log_case_name}_{report_case_name}"
            download_dir = data_loader.get_graph_for_multi_agent(bug_id) / diagnosis_case_name / combined_name / "download_dir"
            if download_dir and download_dir.exists():
                clear_files(download_dir)
            task_info = (bug_id, commit_data[bug_id]["commit_id"], 
                        diagnosis_case_name, syscall_case_name, 
                        log_case_name, report_case_name)
            diagnosis_tasks.append(task_info)

    # 第二阶段：并行处理任务
    total_tasks = len(diagnosis_tasks)
    
    if total_tasks == 0:
        print("\n所有bug的diagnosis都已完整，无需处理")
        return True
    
    print(f"\n开始处理 {total_tasks} 个diagnosis任务...")


    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {}
        
        # 提交诊断任务
        for task_info in diagnosis_tasks:
            bug_id, base_commit, diag_name, sys_name, log_name, report_name = task_info
            future = executor.submit(
                run_diagnosis_agent_for_file_level,
                data_loader,
                bug_id,
                base_commit,
                diag_name,
                sys_name,
                log_name,
                report_name,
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
    return False


def main_run_diagnosis_for_method_level(bug_id_range, method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit, force_reran_all=False):
    data_loader = BasicDataLoader()
    
    def should_rerun_diagnosis(bug_id):
        """检查是否需要重新运行诊断"""
        # 构建路径
        combined_name = f"{syscall_case_name}_{log_case_name}_{report_case_name}"
        download_dir = data_loader.get_graph_for_multi_agent(bug_id) / method_diagnosis_case_name / file_diagnosis_case_name / combined_name / "download_dir"
        thought_action_log_file = data_loader.get_thought_action_log_for_multi_agent(bug_id) / method_diagnosis_case_name / file_diagnosis_case_name  / f"output_{combined_name}.log"
        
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
            
            # 条件3: explanation.txt中不存在[BUGGY_METHOD]
            (read_explanation_content() and 
                     "BUGGY_METHOD" not in read_explanation_content(),
             "explanation.txt中不存在BUGGY_METHOD"), 
            
            # 条件4: thought_action_log_file不存在
            (not thought_action_log_file.exists(),
             f"不存在thought_action_log_file: {thought_action_log_file}"),
            
            # 条件5: 包含bash-$DISCUSSION
            (read_log_content() and "bash-$DISCUSSION" in read_log_content(),
             "thought_action_log_file中包含bash-$DISCUSSION")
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
                    task_info = (bug_id, base_commit, 
                                method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, 
                                log_case_name, report_case_name)
                    diagnosis_tasks.append(task_info)
    else:
        for bug_id in bug_id_range:
            combined_name = f"{syscall_case_name}_{log_case_name}_{report_case_name}"
            download_dir = data_loader.get_graph_for_multi_agent(bug_id) / method_diagnosis_case_name / file_diagnosis_case_name / combined_name / "download_dir"
            if download_dir and download_dir.exists():
                clear_files(download_dir)
            task_info = (bug_id, commit_data[bug_id]["commit_id"], 
                        method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, 
                        log_case_name, report_case_name)
            diagnosis_tasks.append(task_info)
    
    # 第二阶段：并行处理任务
    total_tasks = len(diagnosis_tasks)
    
    if total_tasks == 0:
        print("\n所有bug的diagnosis都已完整，无需处理")
        return True
    
    print(f"\n开始处理 {total_tasks} 个diagnosis任务...")


    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task = {}
        
        # 提交诊断任务
        for task_info in diagnosis_tasks:
            bug_id, base_commit, method_diag_name, file_diag_name, sys_name, log_name, report_name = task_info  
            future = executor.submit(
                run_diagnosis_agent_for_method_level,
                data_loader,
                bug_id,
                base_commit,
                method_diag_name, file_diag_name,
                sys_name,
                log_name,
                report_name,
                per_instance_call_limit,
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
    return False



def parse_args():
    parser = argparse.ArgumentParser(description="Example CLI with enum argument")

    parser.add_argument(
        "--input",
        type=str,
        required=True,
        help="bug id range file, one id per line"
    )
    parser.add_argument(
        "--workers",
        type=int,
        default=10,
        help="Number of concurrent workers (default: 10)"
    )
    return parser.parse_args()

if __name__ == "__main__":
    args = parse_args()
    bug_id_range_file = args.input
    max_workers = args.workers
    # agent may return not formated resutls, or failed within call limits.
    # rerun up to max_reruns times to make sure the results are valid.
    max_reruns = 10
    

    per_instance_call_limit = 30

    RCA_LEVEL = "FILE"

    # max_workers = 10
    syscall_case_name = "testcase-11"
    log_case_name = "log-15"
    report_case_name = "none"
    

    create_problem_for_file_level_wo_report(bug_id_range, syscall_case_name, log_case_name, report_case_name, max_workers)
    
    file_diagnosis_case_name = "diagnosis-no-report-FILE"

    # force_reran_all = True
    force_reran_all = False
    for i in range(max_reruns):
        res = main_run_diagnosis_for_file_level_wo_report(bug_id_range, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit, force_reran_all=force_reran_all)
        if res:
            break

   
    main_parsing_for_file_level(file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, bug_id_range)
    case_name = f"{file_diagnosis_case_name}_{syscall_case_name}_{log_case_name}_{report_case_name}"
    print_metrics(case_name, RCA_LEVEL, bug_id_range)
    record_rankings(case_name, RCA_LEVEL, bug_id_range)


    method_diagnosis_case_name = "diagnosis-no-report-METHOD"
    # create_problem_for_method_level(bug_id_range, syscall_case_name, log_case_name, report_case_name, file_diagnosis_case_name, max_workers)
    # force_reran_all = True
    force_reran_all = False
    for i in range(max_reruns):
        res = main_run_diagnosis_for_method_level(bug_id_range, method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit, force_reran_all=force_reran_all)
        if res:
            break
    
    RCA_LEVEL = "METHOD"
    main_parsing_for_method_level(method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, bug_id_range)
    case_name = f"{method_diagnosis_case_name}_{file_diagnosis_case_name}_{syscall_case_name}_{log_case_name}_{report_case_name}"
    print_metrics(case_name, RCA_LEVEL, bug_id_range)
    record_rankings(case_name, RCA_LEVEL, bug_id_range)

