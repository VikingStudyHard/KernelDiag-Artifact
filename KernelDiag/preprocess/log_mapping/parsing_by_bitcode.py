
import sys
sys.path.extend([".", ".."])
from CONSTANTS import *
from preprocess.BasicDataLoader import BasicDataLoader


def parsing_cg(cg_file):
    caller_and_callees = defaultdict(list)  # caller -> list of callees
    original_function_to_location = {}  # original_name -> location

    """解析LTP输出文本"""
    with open(cg_file, 'r', encoding='utf-8', errors='ignore') as f:
        lines = f.readlines()

    i = 0

    while i < len(lines):
        line_text = lines[i].strip()
        if line_text.startswith('Function:'):
            # 解析函数定义
            func_match = re.match(r'Function:\s+([\w\._]+)', line_text)
            if func_match:
                current_function = func_match.group(1)
                i += 1

                # 解析源文件位置
                if i < len(lines) and lines[i].startswith('Origin File:'):
                    origin_match = re.match(r'Origin File:\s+([\w\./_\-]+):\s*(\d+)', lines[i])
                    if origin_match:
                        filename, line_num = origin_match.groups()
                        if filename.startswith("./"):
                            filename = filename[2:]
                        location = f"{filename}:{int(line_num)}"
                        original_function_to_location[current_function] = location

                    i += 1

                # 解析调用关系
                if i < len(lines) and lines[i].startswith('Calls:'):
                    i += 1

                    while i < len(lines) and "@" in lines[i]:
                        callee_text = lines[i].strip()
                        callee_match = re.match(r'(\S+)\s+@\s+([\w\./_\-]+):\s*(\d+)', callee_text)
                        if callee_match:
                            name_of_callee = callee_match.group(1)
                            filename = callee_match.group(2)
                            line_num = callee_match.group(3)
                            if filename.startswith("./"):
                                filename = filename[2:]
                            location = f"{filename}:{int(line_num)}"
                            caller_and_callees[current_function].append([name_of_callee, location])

                        i += 1
                    continue
        i += 1
    return caller_and_callees, original_function_to_location

def get_atomic_functions(caller_and_callees):
    has_printk = []
    for caller, callees in caller_and_callees.items():
        for callee in callees:
            if "_printk" == callee[0]:
                has_printk.append(caller)
                break
    
    return has_printk


def get_loggable_functions(caller_and_callees, all_method):
    has_printk = get_atomic_functions(caller_and_callees)

    caller_by_has_printk = {} # caller在哪个位置调用了has_printk的函数
    for caller, callees in caller_and_callees.items():
        if caller in has_printk:
            for callee in callees:
                if callee[0] in has_printk:
                    if caller not in caller_by_has_printk.keys():
                        caller_by_has_printk[caller] = []
                    if callee[0] not in caller_by_has_printk[caller]:
                        caller_by_has_printk[caller].append(callee[0])
                elif callee[0] == "_printk":
                    if caller not in caller_by_has_printk.keys():
                        caller_by_has_printk[caller] = []
                    if callee[0] not in caller_by_has_printk[caller]:
                        caller_by_has_printk[caller].append(callee[0])
        else:
            for callee in callees:
                if callee[0] in has_printk:
                    if caller not in caller_by_has_printk.keys():
                        caller_by_has_printk[caller] = []
                    if callee[0] not in caller_by_has_printk[caller]:
                        caller_by_has_printk[caller].append(callee[0])
    
    return caller_by_has_printk




def main(data_loader, bug_id):
    repo_base_dir = data_loader.get_kernel_dir_with_commit_id(bug_id)
    cg_file = repo_base_dir / "cg_loc.txt"
    # bc_file = base_dir / "built-in.bc"
    caller_and_callees, original_function_to_location = parsing_cg(cg_file)
    data_loader.save_caller_and_callees(bug_id, caller_and_callees)
    data_loader.save_original_function_to_location(bug_id, original_function_to_location)

    # caller_by_has_printk 记录了哪些函数调用了_printk的函数（has_printk），以及哪些函数调用了has_printk。并记录了调用的位置
    all_method = data_loader.load_all_methods(bug_id)
    caller_by_has_printk_all = get_loggable_functions(caller_and_callees, all_method)
    print(len(caller_by_has_printk_all))
    pure_caller_by_has_printk = {}
    for caller, callees in caller_by_has_printk_all.items():

        pure_caller = caller.split(".", 1)[0]
        if pure_caller not in pure_caller_by_has_printk.keys():
            pure_caller_by_has_printk[pure_caller] = callees
    
    print(len(pure_caller_by_has_printk))

    data_loader.save_caller_by_has_printk(bug_id, pure_caller_by_has_printk)


if __name__ == "__main__":
    data_loader = BasicDataLoader()
    bug_id = "ecd1f6c4b2442ea4c47c7331ed1c27c0cfdc627e"

    main(data_loader, bug_id)

    

                








