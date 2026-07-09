
import json
# import numpy as np
from pathlib import Path
import os
import subprocess



# Get KERNEL_DIR from environment or from .bashrc
try:
    KERNEL_DIR = os.environ.get("KERNEL_DIR")
    if KERNEL_DIR is None:
        # Try to get KERNEL_DIR from .bashrc by running bash
        result = subprocess.run(
            ". /root/.bashrc && echo $KERNEL_DIR",
            shell=True,
            capture_output=True,
            text=True,
            check=True
        )
        KERNEL_DIR = result.stdout.strip()
        # Set it to environment for future use
        os.environ["KERNEL_DIR"] = KERNEL_DIR
    
    # Convert to Path object for easier file operations
    KERNEL_DIR = Path(KERNEL_DIR)

except Exception as e:
    print(f"Failed to get KERNEL_DIR: {e}")
    KERNEL_DIR = None

# print(f"KERNEL_DIR: {KERNEL_DIR}")


class BasicDataLoader():
    def __init__(self, ):
        self.root = Path("/root")
        self.all_methods_file = self.root / "all_methods.json"
       
        
    # ------------------------------------------------
    # caller_and_callees
    # ------------------------------------------------

    # def get_caller_and_callees_file(self, bug_id):
    #     """获取caller_and_callees.json文件路径"""
    #     return self.get_log_mapping_dir(bug_id) / "caller_and_callees.json"


    # def save_caller_and_callees(self, bug_id, caller_and_callees):
    #     """保存caller_and_callees.json文件内容"""
    #     file_path = self.get_caller_and_callees_file(bug_id)
    #     with open(file_path, 'w') as f:
    #         f.write(CompactJSONEncoder().encode(caller_and_callees))

    # def load_caller_and_callees(self, bug_id):
    #     """加载caller_and_callees.json文件内容"""
    #     file_path = self.get_caller_and_callees_file(bug_id)
    #     if not file_path.exists():
    #         raise FileNotFoundError(f"caller_and_callees.json not found for bug_id {bug_id} at {file_path}")
    #     with open(file_path, 'r') as f:
    #         return json.load(f)

    # ------------------------------------------------
    # original_function_to_location
    # ------------------------------------------------

    # def get_original_function_to_location_file(self, bug_id):
    #     """获取original_function_to_location.json文件路径"""
    #     return self.get_log_mapping_dir(bug_id) / "original_function_to_location.json"

    # def load_original_function_to_location(self, bug_id):
    #     """加载original_function_to_location.json文件内容"""
    #     file_path = self.get_original_function_to_location_file(bug_id)
    #     if not file_path.exists():
    #         raise FileNotFoundError(f"original_function_to_location.json not found for bug_id {bug_id} at {file_path}")
    #     with open(file_path, 'r') as f:
    #         return json.load(f)
    
    # def save_original_function_to_location(self, bug_id, original_function_to_location):
    #     """保存original_function_to_location.json文件内容"""
    #     file_path = self.get_original_function_to_location_file(bug_id)
    #     with open(file_path, 'w') as f:
    #         f.write(CompactJSONEncoder().encode(original_function_to_location))

    # ------------------------------------------------
    # caller_by_has_printk
    # ------------------------------------------------

    # def get_caller_by_has_printk_file(self, bug_id):
    #     """获取caller_by_has_printk.json文件路径"""
    #     return self.get_log_mapping_dir(bug_id) / "caller_by_has_printk.json"

    # def save_caller_by_has_printk(self, bug_id, caller_by_has_printk):
        # """保存caller_by_has_printk.json文件内容"""
        # file_path = self.get_caller_by_has_printk_file(bug_id)
        # with open(file_path, 'w') as f:
        #     f.write(CompactJSONEncoder().encode(caller_by_has_printk))
    
    # def load_caller_by_has_printk(self, bug_id):
    #     """加载caller_by_has_printk.json文件内容"""
    #     file_path = self.get_caller_by_has_printk_file(bug_id)
    #     if not file_path.exists():
    #         raise FileNotFoundError(f"caller_by_has_printk.json not found for bug_id {bug_id} at {file_path}")
    #     with open(file_path, 'r') as f:
    #         return json.load(f)

    # ------------------------------------------------
    # all_methods
    # ------------------------------------------------


    def load_all_methods(self):
        """加载all_methods.json文件内容"""
        file_path = self.all_methods_file
        if not file_path.exists():
            raise FileNotFoundError(f"all_methods.json not found at {file_path}")
        with open(file_path, 'r') as f:
            return json.load(f)
    

    def get_content_by_line_num(self, method_name, input_relative_file_path="", extra_context_lines=0):
        """根据函数名加载kernel_dir中的内容"""

        all_methods = self.load_all_methods()
        res = []
        valid_relative_file_flag = False

        if input_relative_file_path:
            input_relative_file_path = Path(input_relative_file_path)
            if input_relative_file_path.is_absolute():
                input_relative_file_path = input_relative_file_path.relative_to(KERNEL_DIR)
            if str(input_relative_file_path) in all_methods.keys():
                if method_name in all_methods[str(input_relative_file_path)]:
                    valid_relative_file_flag = True
                    info = all_methods[str(input_relative_file_path)][method_name]
                    abs_file_path = KERNEL_DIR / input_relative_file_path
                    res.append((abs_file_path, info[0], info[1]))
        
        if not valid_relative_file_flag:
            if input_relative_file_path:
                print(f"Your input relative file path {input_relative_file_path} does not exist in all_methods.json. Start to search in all .c/.h files in KERNEL_DIR recursively.")
            for file_path, methods in all_methods.items():
                if method_name in methods:
                    info = methods[method_name]
                    relative_file_path = file_path
                    # print(f"relative_file_path: {relative_file_ path}")
                    abs_file_path = KERNEL_DIR / relative_file_path
                    # print(f"abs_file_path: {abs_file_path}")
                    res.append((abs_file_path, info[0], info[1]))
                    
        content_res = []
        if not res:
            # print(f"method_name {method_name} does not exist. Please check the method name.")
            return None
        else:
            for abs_file_path, start_line, end_line in res:
                with open(abs_file_path, 'r') as f:
                    lines = f.readlines()
                    # print(f"start_line: {start_line}, end_line: {end_line}")
                    content = lines[max(0, start_line - 1 - extra_context_lines) : min(len(lines), end_line + extra_context_lines)]
                    content_res.append((str(abs_file_path.relative_to(KERNEL_DIR)), start_line, end_line, content))
            return content_res


