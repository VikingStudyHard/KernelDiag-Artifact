import git
import re
from CONSTANTS import *
from collections import defaultdict


def extract_modified_methods_from_diff(commit_hash):
    # 打开仓库
    repo = git.Repo(REPO_ROOT)

    # 获取指定 commit
    commit = repo.commit(commit_hash)

    # 获取与父 commit 的 diff
    if not commit.parents:
        return {}  # 初始 commit 没有父节点

    parent_commit = commit.parents[0]
    diff = parent_commit.diff(commit, create_patch=True, unified=0)

    result = {}

    for diff_item in diff:
        if not diff_item.a_path.endswith('.c') and not diff_item.a_path.endswith('.h'):
            continue  # 只处理 C 文件

        file_path = diff_item.a_path
        diff_text = diff_item.diff.decode('utf-8') if isinstance(diff_item.diff, bytes) else diff_item.diff

        # 解析 diff 获取修改的行范围
        modified_ranges = []
        current_method = None
        method_line_map = {}

        # 读取原始文件内容以查找方法名
        try:
            blob = parent_commit.tree[file_path]
            file_content = blob.data_stream.read().decode('utf-8').splitlines()
        except:
            file_content = []

        # 首先解析 diff 获取修改的行号
        diff_lines = diff_text.split('\n')
        for line in diff_lines:
            # 匹配 @@ -366,6 +360,9 @@ 这样的行
            match = re.match(r'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@', line)
            if match:
                old_start = int(match.group(1))
                old_line_count = int(match.group(2)) if match.group(2) else 1
                modified_ranges.append((old_start, old_start + old_line_count))

        # 然后从原始文件中查找方法名
        for start, end in modified_ranges:
            # 从修改行的开始向上查找方法定义
            method_name, _ = find_c_method(file_content, start)
            if method_name:
                if file_path not in result:
                    result[file_path] = set()
                result[file_path].add(method_name)

    # 转换 set 为 list
    return {k: list(v) for k, v in result.items()}


# def find_c_method(file_content, line_number):
#     """
#     从指定行向上查找 C 函数定义
#     """
#     if not file_content or line_number > len(file_content):
#         return None
#
#     # 从指定行向上搜索
#     for i in range(min(line_number - 1, len(file_content) - 1), -1, -1):
#         line = file_content[i].strip()
#         # 匹配类似 "static int nf_tables_netdev_event(" 这样的函数定义
#         match = re.match(r'^(?:\w+\s+)+\*?\s*(\w+)\s*\([^)]*\)\s*(?:\{|$)', line)
#         if match:
#             return match.group(1)
#
#     return None
C_KEYWORDS = {
    'if', 'else', 'for', 'while', 'do', 'switch', 'case', 'break', 'continue',
    'return', 'goto', 'typedef', 'struct', 'enum', 'union', 'const', 'static',
    'volatile', 'extern', 'inline', 'register', 'sizeof', 'void', 'int', 'char',
    'short', 'long', 'float', 'double', 'signed', 'unsigned'
}

def find_c_method(file_content, line_number):
    """
    支持普通函数
    NO: 和宏函数（如 SYSCALL_DEFINE*）
    的跨行定义。
    返回真实函数名（如 fsmount），若未找到则返回 None。
    """
    # 匹配普通函数
    # 以及宏函数定义
    # NO 或宏函数
    pattern = r"""
        (?:
            ########################################################
            # 匹配普通函数名
            ########################################################
            (?:
                (?:[\w*:<>]+\s+)+     # 返回类型
                \*?\s*                # 可选 *
                (?P<func>\w+)         # ➜ 捕获函数名
                \s*\([^)]*\)\s*       # 参数列表
                (?:__attribute__\s*\([^)]*\)\s*)?
                (?:\{|$)              # { 或行结束
            )
            |
            ########################################################
            # 匹配宏名
            ########################################################
            (?:
                \#\s*define\s+     
                (?P<macro>[A-Za-z_][A-Za-z0-9_]*)   # ➜ 捕获宏名
            )
        )
    """
    # pattern = r'''
    #     (?:^|\s)
    #     (?:
    #         # 普通函数（如 int foo()）
    #         (?:[\w*:<>]+\s+)+     # 返回类型。匹配1个或多个 “类型修饰符 + 空格”（如 static、const、char 等）
    #         \*?\s*                # 可选的指针符号
    #         (\w+)\s*\([^)]*\)\s*              # 函数名和参数
    #         (?:__attribute__\s*\([^)]*\)\s*)? # 属性
    #         (?:\{|$)
    #     # )
    #     |
    #     # 宏定义 如 # define MACRO(...) do {
    #         ^\s*#\s*define\s+
    #         ([A-Za-z_][A-Za-z0-9_]*)  # 宏名称
    #         (?:\s*\([^)]*\))?         # 可选参数列表
    #     )
    #
    # # |
    # #     # 宏函数（如 SYSCALL_DEFINE3(fsmount, ...)）
    # #     (?:SYSCALL_DEFINE\d+|DEFINE_\w+)  # 宏名
    # #     \s*\(\s*(\w+)\s*,                 # 捕获第一个参数（真实函数名）
    # # )
    # '''

    if not file_content or line_number <= 0 or line_number > len(file_content):
        return None, None

    max_search_lines = 10000  # 最大向上搜索行数
    search_start = max(0, line_number - 1 - max_search_lines)
    candidate_lines = []

    for i in range(line_number - 1, search_start - 1, -1):
        line = file_content[i].strip()
        candidate_lines.insert(0, line)
        candidate_text = ' '.join(candidate_lines)
        if candidate_text:
            match = re.search(pattern, candidate_text, re.VERBOSE)
            if match:
                # 提取候选函数名（普通函数或宏的第一个参数）
                func_name = match.group("func") or match.group("macro")
                # func_name = match.group(2) if match.group(1) is None else match.group(1)
                # 检查是否为 C 关键字
                if func_name not in C_KEYWORDS:
                    return func_name, i

    return None, None




