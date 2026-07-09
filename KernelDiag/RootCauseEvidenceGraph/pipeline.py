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
import argparse
from enum import Enum
from RootCauseEvidenceGraph.pipeline_diagnosis_top_1 import main_run_diagnosis_for_top_1, create_problem_for_top_1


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

    
        



def main_run_syscall(syscall_case_name, max_workers=2, per_instance_call_limit=30):
    """运行系统调用代理的主函数"""
    data_loader = BasicDataLoader()
    
    def should_rerun_syscall(bug_id, syscall_num):
        """检查是否需要重新运行系统调用"""

        download_dir = data_loader.get_graph_for_multi_agent(bug_id) / syscall_case_name / f"syscall_{syscall_num}" / "download_dir"
        thought_action_log_file = data_loader.get_thought_action_log_for_multi_agent(bug_id) / syscall_case_name / f"output_syscall_{syscall_num}.log"
        
        # 缓存文件内容避免重复读取
        graph_content = None
        log_content = None
        
        def read_graph_content():
            nonlocal graph_content
            if graph_content is None and (download_dir / "graph.txt").exists():
                graph_content = (download_dir / "graph.txt").read_text(encoding='utf-8')
            return graph_content
        
        def read_log_content():
            nonlocal log_content
            if log_content is None and thought_action_log_file.exists():
                log_content = thought_action_log_file.read_text(encoding='utf-8')
            return log_content
        
        # 检查条件
        WHITELIST_BUG_IDS = []
        conditions = [
            (not download_dir.exists(), "不存在download_dir"),
            (not (download_dir / "graph.txt").exists() or not (download_dir / "explanation.txt").exists(), 
                "不存在graph.txt或explanation.txt"),
            (read_graph_content() == "", "graph.txt为空"),
            ((read_graph_content() and "type='Syscall'" not in read_graph_content() and "type='syscall'" not in read_graph_content()), "graph.txt中没有type='Syscall'或type='syscall'"),
            (read_graph_content() is not None and bug_id not in WHITELIST_BUG_IDS and 
                len(read_graph_content().splitlines()) < 10,
                f"graph.txt中行数不够)"
             ),
            (not thought_action_log_file.exists(), "不存在thought_action_log_file"),
            (read_log_content() == "", "thought_action_log_file为空"),  
            (read_log_content() is not None and "bash-$DISCUSSION" in read_log_content(), "thought_action_log_file中包含bash-$DISCUSSION")

        ]
        
        for condition, reason in conditions:
            if condition:
                return True, reason, download_dir
        
        return False, None, None
    
    # 收集所有需要处理的syscall任务
    tasks_to_run = []
    
    print("检查需要处理的syscall...")
    for bug_id in bug_id_range:
        problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
    
        syscall_numbers = []
        for item in problem_dir.iterdir():
            if item.is_file() and "problem_syscall_" in item.stem:
                syscall_numbers.append(item.stem.split("_")[-1])
        syscall_numbers = sorted(syscall_numbers)

        
        for syscall_num in syscall_numbers:
            need_rerun, reason, download_dir = should_rerun_syscall(bug_id, syscall_num)
            
            if need_rerun:
                print(f"Bug {bug_id}, Syscall {syscall_num}: {reason}")
                if download_dir and download_dir.exists():
                    clear_files(download_dir)
                base_commit = commit_data[bug_id]["commit_id"]
                tasks_to_run.append((bug_id, syscall_num, base_commit))
    # exit(0)
    
    # 并行处理任务
    if not tasks_to_run:
        print("没有需要处理的syscall")
        return True

    print(f"\n开始处理 {len(tasks_to_run)} 个syscall...")

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        from tqdm import tqdm
        
        # 提交所有任务
        future_to_task = {}
        for bug_id, syscall_num, base_commit in tasks_to_run:
            future = executor.submit(
                run_syscall_agent, 
                data_loader, 
                bug_id, 
                base_commit, 
                syscall_num, 
                syscall_case_name,
                per_instance_call_limit
            )
            future_to_task[future] = (bug_id, syscall_num)
        
        # 等待并处理结果
        with tqdm(total=len(future_to_task), desc="处理syscall进度", unit="task") as pbar:
            for future in concurrent.futures.as_completed(future_to_task):
                bug_id, syscall_num = future_to_task[future]
                
                try:
                    result = future.result()
                    # 可以在这里处理成功的结果
                except Exception as e:
                    print(f"Bug {bug_id}, Syscall {syscall_num} 处理失败: {e}")
                finally:
                    pbar.update(1)
    
    print("所有系统调用任务处理完成")   
    return False


def main_run_log(log_case_name, max_workers=2, per_instance_call_limit=30):
    """运行日志代理的主函数 - 优化版本"""
    data_loader = BasicDataLoader()
    
    # 特殊bug_id白名单（不需要检查行数）
    # WHITELIST_BUG_IDS = {"0ec05481e31f2772a2c6f16aecb38f48467da26e", "4157935be2e32fae6b62aa95bb0a08b07160b986", "6922c8c31f1fdd120d1cef3f58b319b6dd1d8c00", "d92cc44e8c8ce5af6d2bea9f7a73cee791989fc8", "7f34dec8b4c3be61baad2f552b05d2011d64ae87"}
    WHITELIST_BUG_IDS = []
    def should_rerun_log(bug_id):
        """检查是否需要重新运行日志处理"""
        download_dir = data_loader.get_graph_for_multi_agent(bug_id) / log_case_name / "log" / "download_dir"
        thought_action_log_file = data_loader.get_thought_action_log_for_multi_agent(bug_id) / log_case_name / f"output_log.log"
        
        # 缓存文件内容避免重复读取
        graph_content = None
        log_content = None
        
        def read_graph_content():
            nonlocal graph_content
            if graph_content is None and (download_dir / "graph.txt").exists():
                try:
                    graph_content = (download_dir / "graph.txt").read_text(encoding='utf-8')
                except Exception:
                    graph_content = ""
            return graph_content
        
        def read_log_content():
            nonlocal log_content
            if log_content is None and thought_action_log_file.exists():
                try:
                    log_content = thought_action_log_file.read_text(encoding='utf-8')
                except Exception:
                    log_content = ""
            return log_content
        
        # 定义检查条件（优先级顺序）
        conditions = [
            # 条件1: download_dir不存在
            (not download_dir.exists(), 
             f"不存在download_dir: {download_dir}"
             ),
            
            # 条件2: 缺少必要文件
            (not ((download_dir / "graph.txt").exists() and (download_dir / "explanation.txt").exists()),
             "不存在graph.txt或explanation.txt"
             ),
            (read_graph_content() == "", "graph.txt为空"),  
            (read_log_content() == "", "thought_action_log_file为空"),  
            # 条件3: graph.txt行数不足（白名单除外）
            (read_graph_content() is not None and bug_id not in WHITELIST_BUG_IDS and 
                len(read_graph_content().splitlines()) < 8,
                f"graph.txt中行数不够)"
            ),
            
            # 条件4: thought_action_log_file不存在
            (not thought_action_log_file.exists(),
                f"不存在thought_action_log_file: {thought_action_log_file}"
             ),

            # 条件5: 包含bash-$DISCUSSION
            (read_log_content() is not None and read_log_content() and "bash-$DISCUSSION" in read_log_content(),
                "thought_action_log_file中包含bash-$DISCUSSION"
             )
        ]
        
        # 检查条件
        for condition_func, reason in conditions:
            if condition_func:
                return True, reason, download_dir
        
        return False, None, None
    
    # 第一阶段：收集需要处理的任务
    tasks_to_run = []
    
    print(f"开始检查 {len(bug_id_range)} 个log...")
    
    with tqdm(bug_id_range, desc="检查bugs的log", unit="bug") as pbar:
        for bug_id in pbar:
            need_rerun, reason, download_dir = should_rerun_log(bug_id)
            
            if need_rerun:
                print(f"\nBug {bug_id}: {reason}")
                if download_dir and download_dir.exists():
                    clear_files(download_dir)
                
                tasks_to_run.append(bug_id)
    
    # 第二阶段：并行处理任务
    if not tasks_to_run:
        print("\n没有需要处理的log")
        return True
    
    print(f"\n开始处理 {len(tasks_to_run)} 个log...")
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        future_to_bug = {}
        for bug_id in tasks_to_run:
            base_commit = commit_data[bug_id]["commit_id"]
            future = executor.submit(
                run_log_agent, 
                data_loader, 
                bug_id, 
                base_commit, 
                log_case_name,
                per_instance_call_limit
            )
            future_to_bug[future] = bug_id
        
        # 等待并处理结果
        with tqdm(total=len(future_to_bug), desc="处理log进度", unit="task") as pbar:
            for future in concurrent.futures.as_completed(future_to_bug):
                bug_id = future_to_bug[future]
                
                try:
                    result = future.result()
                    # 可以在这里处理成功的结果
                    # print(f"Bug {bug_id} 处理成功")
                except Exception as e:
                    print(f"\nBug {bug_id} 处理失败: {e}")
                finally:
                    pbar.update(1)
    
    print("\n所有log任务处理完成")
    return False


def main_run_report(report_case_name, max_workers, per_instance_call_limit=30):
    """运行报告代理的主函数 - 优化版本"""
    data_loader = BasicDataLoader()
    
    
    def should_rerun_report(bug_id):
        """检查是否需要重新运行report"""
        download_dir = data_loader.get_graph_for_multi_agent(bug_id) / report_case_name / "report" / "download_dir"
        thought_action_log_file = data_loader.get_thought_action_log_for_multi_agent(bug_id) / report_case_name / f"output_report.log"
        
        # 缓存文件内容，避免重复读取
        graph_content = None
        log_content = None
        
        def read_graph_content():
            nonlocal graph_content
            if graph_content is None and (download_dir / "graph.txt").exists():
                try:
                    graph_content = (download_dir / "graph.txt").read_text(encoding='utf-8')
                except Exception as e:
                    print(f"读取graph.txt失败: {e}")
                    graph_content = ""
            return graph_content
        
        def read_log_content():
            nonlocal log_content
            if log_content is None and thought_action_log_file.exists():
                try:
                    log_content = thought_action_log_file.read_text(encoding='utf-8')
                except Exception as e:
                    print(f"读取日志文件失败: {e}")
                    log_content = ""
            return log_content
        
        # 定义检查条件（按优先级顺序）
        conditions = [
            # 条件1: download_dir不存在
            (not download_dir.exists(),
             f"不存在download_dir: {download_dir}"),
            
            # 条件2: 缺少必要文件
            (not ((download_dir / "graph.txt").exists() and 
                         (download_dir / "explanation.txt").exists()),
             "不存在graph.txt或explanation.txt"),
            
            (read_graph_content() == "", "graph.txt为空"),  
            
            # 条件3: graph.txt行数不足
            (read_graph_content() is not None and len(read_graph_content().splitlines()) < 8,
             f"graph.txt中行数不够"),
            
            # 条件4: 缺少crash
            (read_graph_content() and "type='Crash'" not in read_graph_content(),
             "graph.txt中不存在type='Crash'"),
            
            # 条件5: thought_action_log_file不存在
            (not thought_action_log_file.exists(),
             f"不存在thought_action_log_file: {thought_action_log_file}"),
            
            (read_log_content() == "", "thought_action_log_file为空"),  
            
            # 条件6: 包含bash-$DISCUSSION
            (read_log_content() is not None and "bash-$DISCUSSION" in read_log_content(),
             "thought_action_log_file中包含bash-$DISCUSSION")
        ]
        
        # 按顺序检查条件
        for condition_func, reason in conditions:
            if condition_func:
                return True, reason, download_dir
        
        return False, None, None
    
    # 第一阶段：收集需要处理的任务
    tasks_to_run = []
    
    print(f"开始检查 {len(bug_id_range)} 个bug的report...")
    from tqdm import tqdm
    
    with tqdm(bug_id_range, desc="检查bugs的report", unit="bug") as pbar:
        for bug_id in pbar:
            need_rerun, reason, download_dir = should_rerun_report(bug_id)
            
            if need_rerun:
                print(f"\nBug {bug_id}: {reason}")
                if download_dir and download_dir.exists():
                    clear_files(download_dir)
                
                tasks_to_run.append(bug_id)
    
    # 第二阶段：并行处理任务
    if not tasks_to_run:
        print("\n所有bug的报告都已完整，无需处理")
        return True
    
    print(f"\n开始处理 {len(tasks_to_run)} 个需要重新生成report...")
    
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        # 提交所有任务
        future_to_bug = {}
        for bug_id in tasks_to_run:
            base_commit = commit_data[bug_id]["commit_id"]
            future = executor.submit(
                run_report_agent, 
                data_loader, 
                bug_id, 
                base_commit, 
                report_case_name,
                per_instance_call_limit
            )
            future_to_bug[future] = bug_id
        
        # 等待并处理结果
        with tqdm(total=len(future_to_bug), desc="生成报告", unit="bug") as pbar:
            results = []
            failures = []
            
            for future in concurrent.futures.as_completed(future_to_bug):
                bug_id = future_to_bug[future]
                
                try:
                    result = future.result()
                    results.append((bug_id, result))
                except Exception as e:
                    error_msg = f"Bug {bug_id} 报告生成失败: {e}"
                    failures.append(error_msg)
                    print(f"\n{error_msg}")
                finally:
                    pbar.update(1)
    
    # 输出统计信息
    print(f"\n{'='*50}")
    print("report生成任务完成统计:")
    print(f"  成功: {len(results)} 个")
    print(f"  失败: {len(failures)} 个")
    
    if failures:
        print("\n失败的bug列表:")
        for failure in failures:
            print(f"  {failure}")
    
    print(f"{'='*50}")
    return False


def create_problem_for_file_level(bug_id_range, syscall_case_name, log_case_name, report_case_name, max_workers):
    data_loader = BasicDataLoader()
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = []
        for bug_id in bug_id_range:

            future = executor.submit(prepare_problem_for_file_level, data_loader, bug_id, syscall_case_name, log_case_name, report_case_name)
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



def main_run_localization_for_file_level(bug_id_range, file_localization_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit=30, force_reran_all=False):
    """运行诊断代理的主函数 - 优化版本"""
    data_loader = BasicDataLoader()
    
    def should_rerun_localization(bug_id):
        """检查是否需要重新运行诊断"""
        # 构建路径
        combined_name = f"{syscall_case_name}_{log_case_name}_{report_case_name}"
        download_dir = data_loader.get_graph_for_multi_agent(bug_id) / file_localization_case_name / combined_name / "download_dir"
        thought_action_log_file = data_loader.get_thought_action_log_for_multi_agent(bug_id) / file_localization_case_name / f"output_{combined_name}.log"
        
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
                     "[BUGGY_FILE]" not in read_explanation_content(),
             "explanation.txt中不存在[BUGGY_FILE]"), 
            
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
                need_rerun, reason, download_dir = should_rerun_localization(bug_id)
                
                if need_rerun:
                    print(f"\nBug {bug_id}: {reason}")
                    
                    # 清理目录
                    if download_dir and download_dir.exists():
                        clear_files(download_dir)
                    
                    # 根据条件决定运行哪个agent
                    base_commit = commit_data[bug_id]["commit_id"]
                    
                    # 需要重新运行diagnosis_agent
                    task_info = (bug_id, base_commit, 
                                file_localization_case_name, syscall_case_name, 
                                log_case_name, report_case_name)
                    diagnosis_tasks.append(task_info)
    else:
        for bug_id in bug_id_range:
            combined_name = f"{syscall_case_name}_{log_case_name}_{report_case_name}"
            download_dir = data_loader.get_graph_for_multi_agent(bug_id) / file_localization_case_name / combined_name / "download_dir"
            if download_dir and download_dir.exists():
                clear_files(download_dir)
            task_info = (bug_id, commit_data[bug_id]["commit_id"], 
                        file_localization_case_name, syscall_case_name, 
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
                run_localization_agent_for_file_level,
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


def main_run_localization_for_method_level(bug_id_range, method_diagnosis_case_name, file_diagnosis_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit, force_reran_all=False):
    data_loader = BasicDataLoader()
    
    def should_rerun_localization(bug_id):
        """检查是否需要重新运行localization"""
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
                     "[BUGGY_METHOD]" not in read_explanation_content(),
             "explanation.txt中不存在[BUGGY_METHOD]"), 
            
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
                run_localization_agent_for_method_level,
                data_loader,
                bug_id,
                base_commit,
                method_diag_name, file_diag_name,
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
    llm_backend = args.llm_backend
    max_workers = args.workers
    # agent may return not formated results, or failed within call limits.
    # rerun up to max_reruns times to make sure the results are valid.
    max_reruns = 10
    per_instance_call_limit = 30

    # bug_id_range = [""]
    RCA_LEVEL = "FILE"

    syscall_case_name = "testcase"
    log_case_name = "log"
    report_case_name = "report"
    
    # =======
    for i in range(max_reruns):
        res = main_run_syscall(syscall_case_name, max_workers, per_instance_call_limit)
        if res:
            break
    
    for i in range(max_reruns):
        res = main_run_log(log_case_name, max_workers, per_instance_call_limit)
        if res:
            break
    
    for i in range(max_reruns):
        res = main_run_report(report_case_name, max_workers, per_instance_call_limit)
        if res:
            break

    create_problem_for_file_level(bug_id_range, syscall_case_name, log_case_name, report_case_name, max_workers)

    # ========
    file_localization_case_name = "localization-FILE"
    # force_reran_all = True
    force_reran_all = False
    for i in range(max_reruns):
        res = main_run_localization_for_file_level(bug_id_range, file_localization_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit, force_reran_all=force_reran_all)
        if res:
            break

    main_parsing_for_file_level(file_localization_case_name, syscall_case_name, log_case_name, report_case_name, bug_id_range)
    case_name = f"{file_localization_case_name}_{syscall_case_name}_{log_case_name}_{report_case_name}"
    print_metrics(case_name, RCA_LEVEL, bug_id_range)

    record_rankings(case_name, RCA_LEVEL, bug_id_range)
    
    # ========
    method_localization_case_name = "localization-METHOD"
    create_problem_for_method_level(bug_id_range, syscall_case_name, log_case_name, report_case_name, file_localization_case_name, max_workers)
    # force_reran_all = True
    force_reran_all = False
    for i in range(max_reruns):
        res = main_run_localization_for_method_level(bug_id_range, method_localization_case_name, file_localization_case_name, syscall_case_name, log_case_name, report_case_name, max_workers, per_instance_call_limit, force_reran_all=force_reran_all)
        if res:
            break
    
    RCA_LEVEL = "METHOD"
    main_parsing_for_method_level(method_localization_case_name, file_localization_case_name, syscall_case_name, log_case_name, report_case_name, bug_id_range)
    case_name = f"{method_localization_case_name}_{file_localization_case_name}_{syscall_case_name}_{log_case_name}_{report_case_name}"
    print_metrics(case_name, RCA_LEVEL, bug_id_range)
    record_rankings(case_name, RCA_LEVEL, bug_id_range)


    case_name = "diagnosis_top_1"
    create_problem_for_top_1(bug_id_range, case_name, max_workers)
    force_reran_all = False
    for _ in range(max_reruns):
        if main_run_diagnosis_for_top_1(bug_id_range, case_name, max_workers, per_instance_call_limit, force_reran_all=force_reran_all):
            break



    







            

            
