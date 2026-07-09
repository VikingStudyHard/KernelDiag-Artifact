import sys
sys.path.extend([".", ".."])
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader
import subprocess



class LogTemplate:
    def __init__(self, raw_string_parts, location_file, location_line_num, location_method_name, logging_method, logging_level):
        self.raw_string_parts = raw_string_parts
        self.location_file = location_file
        self.location_line_num = location_line_num
        self.location_method_name = location_method_name
        self.logging_method = logging_method
        self.logging_level = logging_level
        self.regex_string_parts = []
        self.fixed_string_parts = []
    

    def get(self, method_para):
        for item in tqdm(method_para, desc="Searching method parameter", unit="statement"):
            is_log_statement = False
            args = item["args"]
            for arg in args:
                if arg["kind"] == "string":
                    is_log_statement = True
                    break
            if is_log_statement:
                location_file = item["file"]
                if location_file.startswith("./"):
                    location_file = location_file[2:]
                
                location_line_num = item["line"]
                location_method_name = item["caller"]
                logging_method = item["callee"]
                logging_level = None        
                for arg in args:
                    if arg["kind"] == "string":
                        self.raw_string_parts.append(arg["value"])
                    
                    elif arg["kind"] == "log_string":
                        self.fixed_string_parts.append(arg["value"])


                    
            
        return None
        



def run_command(command):
    """运行shell命令并实时输出到控制台"""
    import select
    import sys
    print(f"Running command: {command}")
    
    # 使用Popen实现实时输出，设置bufsize=1实现行缓冲
    process = subprocess.Popen(
        command,
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1
    )
    
    # 实时输出 stdout
    while True:
        reads = [process.stdout.fileno(), process.stderr.fileno()]
        ret = select.select(reads, [], [])
        
        for fd in ret[0]:
            if fd == process.stdout.fileno():
                line = process.stdout.readline()
                if line:
                    print(line, end='')
                    sys.stdout.flush()
            elif fd == process.stderr.fileno():
                line = process.stderr.readline()
                if line:
                    print(line, end='')
                    sys.stderr.flush()
        
        # 检查子进程是否结束
        if process.poll() is not None:
            break
    
    # 子进程结束后，读取剩余输出
    remaining_stdout, remaining_stderr = process.communicate()
    if remaining_stdout:
        print(remaining_stdout, end='')
    if remaining_stderr:
        print(remaining_stderr, end='')
    
    # 等待子进程完全结束并获取返回码
    return_code = process.wait()
    print(f"Command finished with return code: {return_code}")
    return return_code



def get_method_para_by_bitcode(data_loader, bug_id):

    if not data_loader.get_method_para_file(bug_id).exists():
        # opt -load-pass-plugin=build/CGPass-16/libHelloPass1.so  -passes=log-infer  -input-json /data/cg-generate/test_printk.json  -output-json /data/cg-generate/test_printk-output.json  /data/kernel_repo/linux_mainlines/17a0bc9bd697f75cfdf9b378d5eb2d7409c91340ivixq/built-in.bc
        repo_base_dir = data_loader.get_kernel_dir_with_commit_id(bug_id)
        bc_file = repo_base_dir / "built-in.bc"

        # for llvm 16:

        # 在Python中直接设置环境变量
        import os
        os.environ['PATH'] = f"/usr/lib/llvm-16/bin:{os.environ['PATH']}"
        res = run_command("which clang")
        if res != 0:
            print("clang not found")
            return None
        
        input_json = data_loader.get_caller_by_has_printk_file(bug_id)
        # input_json = Path("/data/cg-generate/test_printk.json")
        output_json = data_loader.get_method_para_file(bug_id)
        load_pass_plugin = CG_TOOL_ROOT / "build/CGPass-16/libHelloPass1.so"
        command = f"opt -load-pass-plugin={str(load_pass_plugin)} -passes=log-infer  -input-json {str(input_json)}  -output-json {str(output_json)}  -log-infer-threads=10  -log-infer-timer  {bc_file}" 
        run_command(command)
        # method_para = data_loader.load_method_para(bug_id)
        # data_loader.save_method_para(bug_id, method_para)

        return method_para

    else:
        method_para = data_loader.load_method_para(bug_id)
        return method_para
    








if __name__ == "__main__":
    data_loader = BasicDataLoader()
    bug_id = "ecd1f6c4b2442ea4c47c7331ed1c27c0cfdc627e"
    # repo_base_dir = Path("/data/kernel_repo/linux_mainlines/17a0bc9bd697f75cfdf9b378d5eb2d7409c91340ivixq/")
    get_method_para_by_bitcode(data_loader, bug_id)
    
