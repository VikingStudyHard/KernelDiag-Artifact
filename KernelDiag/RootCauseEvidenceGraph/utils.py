import re

def clean_real_escape_chars(s):
    """清理真正的转义字符（null字节和换行符）"""
    if isinstance(s, str):
        # 直接替换真正的null字节(\x00)和换行符(\n)
        return s.replace('\x00', '').replace('\n', '')
    return s
    
def parsing_test_case(text):
    syscalls = []
    # Extract syscall lines
    syscall_lines = [
        l.strip() for l in text.splitlines()
        if l.strip() and not l.strip().startswith("#")
    ]
    syscall_pattern = re.compile(
        r"(?:(r\d+)\s*=\s*)?([\w$]+)\((.*)\)(?:\s*\((async)\))?"
    )

    # 3️⃣ Parse each syscall line
    for line in syscall_lines:
        m = syscall_pattern.search(line)
        if not m:
            continue

        res_id, syscall_name, args_str, async_flag = m.groups()

        syscalls.append(syscall_name)
    return syscalls



# 完整的处理函数
def process_syscall_line(call_str):


    def replace_long_string(match):
        full_match = match.group(0)  # 整个匹配，包括引号
        quote_char = match.group(1)  # 引号字符
        content = match.group(2)  # 引号内的内容

        cleaned_content = clean_real_escape_chars(content)

        # 计算清理后的长度
        if len(cleaned_content) > 20:
            return f'{quote_char}<LARGE_BINARY_DATA>{quote_char}'
        else:
            return f'{quote_char}{cleaned_content}{quote_char}'
    res_list = []
    for syscall_line in call_str.splitlines():
        call_str = syscall_line.strip()
        if not call_str:
            continue
        if call_str.startswith("#"):
            res_list.append(call_str)
            continue
        # 匹配引号内的内容，包括转义字符
        pattern = r'([\'"])([^\'"]*?)\1'
        result = re.sub(pattern, replace_long_string, call_str)
        res_list.append(result)
    return res_list
    # return '\n'.join(res_list)
    