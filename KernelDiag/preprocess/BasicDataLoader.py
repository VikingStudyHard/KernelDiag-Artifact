
import sys
sys.path.extend([".", ".."])

from CONSTANTS import *
from pathlib import Path
from Utils.save_to_json import CompactJSONEncoder

def default(obj):
    if isinstance(obj, (np.int64, np.int32)):
        return int(obj)
    raise TypeError

class BasicDataLoader():
    def __init__(self, ):
        self.log_process_dir = REPRODUCER_ROOT / "logs_processing"
        self.structured_dir = self.log_process_dir / "structured_logs"
        self.structured_dir.mkdir(parents=True, exist_ok=True)

        self.complete_structured_log_dir = self.log_process_dir / "complete_structured_log"
        self.complete_structured_log_dir.mkdir(parents=True, exist_ok=True)


        self.multi_agent_dir = REPRODUCER_ROOT / "multi_agent"
        self.multi_agent_dir.mkdir(parents=True, exist_ok=True)

        self.no_agent_dir = REPRODUCER_ROOT / "no_agent"
        self.no_agent_dir.mkdir(parents=True, exist_ok=True)
        self.no_agent_problem_dir = self.no_agent_dir / "problem"
        self.no_agent_problem_dir.mkdir(parents=True, exist_ok=True)
        self.no_agent_output_dir = self.no_agent_dir / "output"
        self.no_agent_output_dir.mkdir(parents=True, exist_ok=True)



    # ------------------------------------------------
    # all_methods
    # ------------------------------------------------

    def get_method_info_dir(self, bug_id):
        """获取指定bug_id的method_info目录"""
        res = METHOD_INFO_DIR / bug_id
        res.mkdir(parents=True, exist_ok=True)
        return res

    def get_all_methods_file(self, bug_id):
        """获取all_methods.json文件路径"""
        return self.get_method_info_dir(bug_id) / "all_methods.json"
    
    def save_all_methods(self, bug_id, all_methods):
        """保存all_methods.json文件内容"""
        file_path = self.get_all_methods_file(bug_id)
        with open(file_path, 'w') as f:
            f.write(CompactJSONEncoder().encode(all_methods, max_indent_level=2, indent_num=4))   
    
    def load_all_methods(self, bug_id):
        """加载all_methods.json文件内容"""
        file_path = self.get_all_methods_file(bug_id)
        if not file_path.exists():
            raise FileNotFoundError(f"all_methods.json not found for bug_id {bug_id} at {file_path}")
        with open(file_path, 'r') as f:
            return json.load(f)


    def get_content_by_line_num(self, bug_id, method_name, extra_context_lines=0): 
        """根据函数名加载kernel_dir中的内容"""
        kernel_dir = self.get_kernel_dir_with_commit_id(bug_id)
        all_methods = self.load_all_methods(bug_id)
        info = None
        for file_path, methods in all_methods.items():
            if method_name in methods:
                info = methods[method_name]
                relative_file_path = file_path
                abs_file_path = kernel_dir / relative_file_path
                break
        
        if info is None:
            # print(f"method_name {method_name} does not exist. Please check the method name.")
            return None
        else:
            with open(abs_file_path, 'r') as f:
                lines = f.readlines()
                start_line, end_line = info[0], info[1]
                # print(f"start_line: {start_line}, end_line: {end_line}")
                return relative_file_path, start_line, end_line, lines[max(0, start_line - 1 - extra_context_lines) : min(len(lines), end_line + extra_context_lines)]

    
    # ------------------------------------------------
    # kernel_dir
    # ------------------------------------------------

    def get_kernel_dir_with_commit_id(self, bug_id):
        kernel_dirs_file = INFO_DIR / "kernel_dirs.json"
        with open(kernel_dirs_file, 'r') as f:
            kernel_dirs = json.load(f)
        
        if bug_id not in kernel_dirs:
            raise ValueError(f"bug_id {bug_id} not found in kernel_dir")
        
        kernel_dir = kernel_dirs[bug_id]
        return Path(kernel_dir)

    
    # ------------------------------------------------
    # MULTI-AGENT
    # ------------------------------------------------

    def get_multi_agent_dir_for_bug_id(self, bug_id):
        """获取multi_agent目录"""
        res = self.multi_agent_dir / bug_id
        res.mkdir(parents=True, exist_ok=True)
        return res

    
    def get_graph_for_multi_agent(self, bug_id):
        """获取graph目录"""
        res = self.get_multi_agent_dir_for_bug_id(bug_id) / "graphs"
        res.mkdir(parents=True, exist_ok=True)
        return res
    
    def get_problem_for_multi_agent(self, bug_id):
        """获取problem目录"""
        res = self.get_multi_agent_dir_for_bug_id(bug_id) / "problems"
        res.mkdir(parents=True, exist_ok=True)
        return res
    
    def get_thought_action_log_for_multi_agent(self, bug_id):
        """获取thought_action_log目录"""
        res = self.get_multi_agent_dir_for_bug_id(bug_id) / "thought_action_log"
        res.mkdir(parents=True, exist_ok=True)
        return res
    
    # ------------------------------------------------
    # RESULT
    # ------------------------------------------------  
    
    def get_result_dir_for_RCA_level(self, RCA_level):
        """获取result目录"""
        res = METRIC_DIR / f"{RCA_level}_level_RCA"
        res.mkdir(parents=True, exist_ok=True)
        return res
    
    def get_parsed_result_dir_for_RCA_level(self, RCA_level):
        """获取result_parsing文件路径"""
        res = self.get_result_dir_for_RCA_level(RCA_level) / f"result_parsing"
        if not res.exists():
            res.mkdir(parents=True, exist_ok=True)
        return res
    
    def get_ranking_dir_for_RCA_level(self, RCA_level):
        """获取result_parsing文件路径"""
        res = self.get_result_dir_for_RCA_level(RCA_level) / f"show_ranking"
        if not res.exists():
            res.mkdir(parents=True, exist_ok=True)
        return res
    

