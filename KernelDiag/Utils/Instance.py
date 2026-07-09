from CONSTANTS import *

def extract_call_trace_parts(line):
    """
    从crash日志行中提取函数名和文件名
    """
    #  do_syscall_64+0x2d/0x70 arch/x86/entry/common.c:46
    #  entry_SYSCALL_64_after_hwframe+0x44/0xae
    # RIP: 0010:kvmalloc_node+0xf5/0x100 mm/util.c:590
    #  [<ffffffff83d2a4fb>] netlink_unicast_kernel net/netlink/af_netlink.c:1339 [inline]
    #  btf_parse_type_sec kernel/bpf/btf.c:5067
    #  xdp_umem_reg net/xdp/xdp_umem.c:219 [inline]


    # pattern = r'(\S+)\+0x([0-9a-f]+)/0x([0-9a-f]+)'
    # match = re.search(pattern, line)
    # if match:
    #     function = match.group(1)    # 函数名
    #     offset = match.group(2)      # 偏移量（如 3de）
    #     address = match.group(3)     # 地址（如 500）
    #     return function, "0x{}/0x{}".format(offset, address)


    # 统一匹配模式，按优先级尝试
    patterns = [
        # 情况1: 函数名+偏移量+文件名
        r'([\w\.]+)\+0x[0-9a-f]+/(?:0x)?[0-9a-f]+\s+(\S+\.[c|h|S]):[\d]+',
        # 情况2: 函数名+文件名（可能有地址前缀和inline标记）
        r'([\w\.]+)\s+(\S+\.[c|h|S]):[\d]+',
        # 情况3: 只有函数名+偏移量
        r'([\w\.]+)\+0x[0-9a-f]+/(?:0x)?[0-9a-f]+',
        # # 情况4: 只有函数名
        # r'(?:\[\<[0-9a-f]+\>\])?\s*([a-zA-Z_][a-zA-Z0-9_]*)'
    ]

    for pattern in patterns:
        match = re.search(pattern, line)
        if match:
            function = match.group(1)
            clean_func = function.split('.')[0]  # 去除可能的地址前缀
            filename = match.group(2) if len(match.groups()) > 1 else ""
            if clean_func in {"in", "at"}:
                return "", filename
            else:
                return clean_func, filename


    return None, ""



def extract_call_trace(crash_report_text):
    """
    Extracts the call trace from the crash report.
    """
    call_trace = []
    all_call_trace = []
    trace_flag = False
    for line in crash_report_text.splitlines():
        function, filename = extract_call_trace_parts(line.strip())
        #
        # 如果行中有函数名但没有偏移量或文件名，尝试提取函数名
        temp_token_list = line.strip().split()
        # # 用除了数字和字母和下划线以外的字符分割
        #
        # temp_token_list = re.split(r'[^a-zA-Z0-9_]', line.strip())

        # 判断哪些token可能是函数名，比如带有下划线
        if not function and not filename and temp_token_list:
            for token in temp_token_list:
                # 如果token中含有出了下划线字母数字点之外的字符，则跳过
                if not re.match(r'^[a-zA-Z0-9_\.]+$', token):
                    continue
                if '_' in token: # 简单判断含有下划线的token为函数名
                    function = token
                    temp = (function, "")
                    if temp not in all_call_trace and function:
                        all_call_trace.append(temp)

        else:
            temp = (function, filename)
            if temp not in all_call_trace:
                all_call_trace.append(temp)

    return all_call_trace

def get_line_num_of_logs_before_crash_reports(crash_report, crash_log):
    """
    获取日志中崩溃报告之前的行数
    """
    crash_report_lines = crash_report.splitlines()
    crash_log_lines = crash_log.splitlines()
    # log_pattern = re.compile(
    #     r'^\[(?P<timestamp>\s*\d+\.\d+)\]'  # 时间戳（如 "66.893445"）
    #     r'\[(?P<thread>\s*T\d+)\]'  # 线程标识（如 "T144"）
    #     r'\s(?P<message>.*)$'  # 日志内容（剩余部分）
    # )
    # 找到崩溃报告有内容的第一行
    first_crash_report_line = ""
    find_flag = False

    for i in range(len(crash_report_lines)):
        temp = crash_report_lines[i].strip()
        if not temp:
            continue
        if "[ cut here ]" in temp:
            # 找到崩溃报告的第一行
            first_crash_report_line = crash_report_lines[i]
            find_flag = True
            break
        elif 'general protection fault' in temp:
            # 找到崩溃报告的第一行
            first_crash_report_line = crash_report_lines[i]
            find_flag = True
            break
        elif temp.split()[0] in {'UBSAN:', 'BUG:', 'WARNING:', 'INFO:', 'ERROR:', 'FATAL:', 'ASSERT:', 'PANIC:'}:
            # 找到第一行有内容的崩溃报告
            first_crash_report_line = crash_report_lines[i]
            find_flag = True
            break
    if not find_flag:
        first_crash_report_line = crash_report_lines[0]  # 如果没有找到，使用第一行作为默认值
    # # 在日志中倒序查找崩溃报告的第一行
    # for i in range(len(crash_log_lines) - 1, -1, -1):
    #     if first_crash_report_line.strip() in crash_log_lines[i].strip():
    #         # 找到崩溃报告的第一行在日志中的位置
    #         return i - 1


    # 在日志中正序查找崩溃报告的第一行
    for i in range(len(crash_log_lines)):
        if first_crash_report_line.strip() in crash_log_lines[i].strip():
            # 找到崩溃报告的第一行在日志中的位置
            return i - 1
    print("Warning: Could not find the crash report line in the log.")
    return len(crash_log_lines) - 1  # 如果找不到，返回日志的最后一行索引




class KernelBug:

    def __init__(self, bug_id:str, syz_reproducer: str, c_reproducer: str, crash_report: str, crash_log: str,
                 raw_commits, patch_modified_files, patch_modified_functions, patch_diff,
                 kernel_config, compiler_description, architecture, subsystems, parent_of_fix_commit,
                modified_functions_from_diff, parent_job_id, all_call_trace, line_num_of_logs_before_crash_reports,
                 title, syz_report, ex_or_im_file_type, ex_or_im_method_type):
        self.bug_id = bug_id
        self.syz_reproducer = syz_reproducer
        self.c_reproducer = c_reproducer
        self.crash_report = crash_report # 无细节的report
        self.crash_log = crash_log
        self.raw_commits = raw_commits
        self.patch_modified_files = patch_modified_files
        self.patch_modified_functions = patch_modified_functions
        self.patch_diff = patch_diff
        self.kernel_config = kernel_config
        self.compiler_description = compiler_description
        self.architecture = architecture
        self.subsystems = subsystems
        self.parent_of_fix_commit = parent_of_fix_commit
        self.modified_functions_from_diff = modified_functions_from_diff
        self.parent_job_id = parent_job_id
        self.all_call_trace = all_call_trace
        self.line_num_of_logs_before_crash_reports = line_num_of_logs_before_crash_reports
        self.title = title
        self.syz_report = syz_report # 有细节的syz报告
        self.ex_or_im_file_type = ex_or_im_file_type
        self.ex_or_im_method_type = ex_or_im_method_type

    def to_dict(self) -> dict:
        return {
            "bug_id": self.bug_id,
            "parent_job_id": self.parent_job_id,
            "parent_of_fix_commit": self.parent_of_fix_commit,
            "compiler_description": self.compiler_description,
            "architecture": self.architecture,
            "subsystems": self.subsystems,
            "patch_diff": self.patch_diff,
            "modified_functions_from_diff": self.modified_functions_from_diff,
            "patch_modified_functions": self.patch_modified_functions,
            "ex_or_im_file_type": self.ex_or_im_file_type,
            "ex_or_im_method_type": self.ex_or_im_method_type,

            "all_call_trace": self.all_call_trace,
            "line_num_of_logs_before_crash_reports": self.line_num_of_logs_before_crash_reports,
            "title": self.title,
            "crash_report": self.crash_report,
            "syz_report": self.syz_report,
            "crash_log": self.crash_log,
            "raw_commits": self.raw_commits,
            "patch_modified_files": self.patch_modified_files,
            "kernel_config": self.kernel_config,
            "syz_reproducer": self.syz_reproducer,
            "c_reproducer": self.c_reproducer,

        }


def save_bug_to_json(instance: KernelBug, save_dir) -> None:
    # 将所有实例转换为字典列表
    # 写入JSON文件
    with open(save_dir / instance.bug_id , 'w', encoding='utf-8') as f:
        json.dump(instance.to_dict(), f, indent=4, ensure_ascii=False)

def load_bug_from_json(file_path) -> KernelBug:

    with open(file_path, 'r', encoding='utf-8') as f:
        data = json.load(f)
    # 将字典转换回实例
    return KernelBug(data["bug_id"], data["syz_reproducer"],
                     data["c_reproducer"], data["crash_report"], data["crash_log"],
                     data["raw_commits"], data["patch_modified_files"],
                     data["patch_modified_functions"], data["patch_diff"],
                     data["kernel_config"], data["compiler_description"],
                     data["architecture"], data["subsystems"],
                     data["parent_of_fix_commit"], data["modified_functions_from_diff"],
                     data["parent_job_id"], data["all_call_trace"], data["line_num_of_logs_before_crash_reports"],
                     data["title"], data["syz_report"],
                     data["ex_or_im_file_type"], data["ex_or_im_method_type"]
                     )


def get_modified_functions_from_diff(bug_id):
    bug_path = KERNEL_BUGS_ROOT / f'{bug_id}'
    assert bug_path.is_file()

    kernel_bug = load_bug_from_json(bug_path)
    modified_functions_from_diff = kernel_bug.modified_functions_from_diff
    # modified_functions = list(modified_functions_from_diff.keys())
    return modified_functions_from_diff




