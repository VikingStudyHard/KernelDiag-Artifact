
import sys
sys.path.extend([".", ".."])

from CONSTANTS import *
from Utils.Instance import load_bug_from_json
from process.BasicDataLoader import BasicDataLoader




def clean_log_line(log_line):
    # 替换k,v对中的value值
    log_line = re.sub(r'([a-zA-Z0-9_]+)=(?:"([^"]*)"|(\S+))', lambda m: f'{m.group(1)}=<VALUE>', log_line)


    # 替换IP地址（IPv4/IPv6）
    log_line = re.sub(r'\b(?:\d{1,3}\.){3}\d{1,3}\b', '<IP>', log_line)
    log_line = re.sub(r'\b([0-9a-fA-F]{1,4}:){7}[0-9a-fA-F]{1,4}\b', '<IP>', log_line)

    # 设备
    log_line = re.sub(r'\b[0-9a-fA-F@_]+\.service\b', '<DEV>', log_line)



    # 内存地址
    log_line = re.sub(r'\b<[0-9a-f]{8,16}>\b', '<ADDR>', log_line)
    log_line = re.sub(r'\b[0-9a-f]{16}\b', '<ADDR>', log_line)

    # UUID
    log_line = re.sub(r'\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b', '<UUID>', log_line)

    # USB 设备
    log_line = re.sub(r'\b[0-9a-f]{4}:[0-9a-f]{4}:[0-9a-f]{4}\.[0-9a-f]{4}\b', '<ADDR>', log_line, flags=re.IGNORECASE)

    # mac address
    log_line = re.sub(r'\b(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}\b', '<MAC>', log_line)

    # 内核设备名
    log_line = re.sub(r'\[sd[a-z]{1,2}\]', '<ADDR>', log_line)










    # 替换设备名（如结尾是数字的单词）
    log_line = re.sub(r'\b[A-Za-z_]+[0-9]{1,2}\b', '<DEV>', log_line)
    log_line = re.sub(r'\b(veth|eth|br|bond|wlan)\d+_[a-z0-9_]+\b', '<DEV>', log_line)


    # 替换数字（包括十六进制）

    log_line = re.sub(r'\b0x[0-9a-fA-F]+\b', '<HEX>', log_line)
    log_line = re.sub(r'\b[0-9]+\b', '<NUM>', log_line)

    return log_line


def get_structured_log(data_loader):
    log_pattern =  re.compile(
        r'\[(?P<timestamp>\s*\d+\.\d+)\]'  # 时间戳
        r'(?:\[(?P<process>\s*[A-Za-z]?\d+)\])?'  # 进程 
        # 进程可能不存在
        r'\s*(?P<message>.*)'  # 日志内容
    )

    for bug_path in tqdm(KERNEL_BUGS_ROOT.iterdir(), desc="Processing logs", unit="bug"):
        if bug_path.is_file():
            kernel_bug = load_bug_from_json(bug_path)
            print(f"========{kernel_bug.bug_id}")
            raw_log = kernel_bug.crash_log.splitlines()
            if raw_log:
                last_log_line_num = kernel_bug.line_num_of_logs_before_crash_reports
                log_list = raw_log[:last_log_line_num + 1]
            else:
                log_file = REPRODUCER_ROOT / "log" / f"{kernel_bug.bug_id}.log"
                with open(log_file, 'r') as f:
                    log_list = f.readlines()

            structured_log = []
            for line in log_list:
                match = log_pattern.match(line)
                if match:
                    timestamp = match.group('timestamp').strip()
                    process = match.group('process').strip() if match.group('process') else ''
                    message = match.group('message')
                    if not message:
                        continue

                    structured_log.append({
                        'timestamp': timestamp,
                        'process': process,
                        'message': message
                    })

            structured_log_file = data_loader.structured_dir / (bug_path.name + '.csv')
            df = pd.DataFrame(structured_log)
            df['line_id'] = range(len(df))

            call_trace_in_logs = []

            message_list = [line for line in df['message']]

            process_has_call_trace = set()

            for i in range(len(message_list)):
                call_trace_in_log_flag = 0
                message_i = message_list[i]
                if re.match(r'CPU:\s*(?P<cpu>\d+).*?PID:\s*(?P<pid>\d+).*?Comm:\s*(?P<comm>[^\s]+).*?(?:Not tainted|Tainted:\s*[A-Z]+)\s*(?P<version>[^\s]+)(?:\s*#(?P<num>\d+))?', message_i):
                    call_trace_in_log_flag = 1
                    process_has_call_trace.add(df['process'][i])
                    call_trace_in_logs.append(call_trace_in_log_flag)
                elif message_i.strip() == "</TASK>":
                    call_trace_in_log_flag = 1
                    process_has_call_trace.add(df['process'][i])
                    call_trace_in_logs.append(call_trace_in_log_flag)
                elif re.match(r'^\s*\S+\+0x[0-9a-f]+/0x[0-9a-f]+', message_i):
                    call_trace_in_log_flag = 1
                    process_has_call_trace.add(df['process'][i])
                    call_trace_in_logs.append(call_trace_in_log_flag)
                else:
                    call_trace_in_logs.append(call_trace_in_log_flag)


            if len(process_has_call_trace) > 0:
                print(f"Info: call trace in log found in {structured_log_file}, processes: {process_has_call_trace}")
                # 修改df，将所有process在df_has_call_trace中的行的call_trace_in_log_flag设为1
                for i in range(len(df)):
                    if df['process'][i] in process_has_call_trace:
                        call_trace_in_logs[i] = 1

            df['call_trace_in_log'] = call_trace_in_logs

            # pure_log_list = []
            # for i in range(len(df)):
            #     if df['call_trace_in_log'][i] == 1:
            #         pure_log_list.append("")
            #     else:
            #         pure_log_list.append(get_pure_log(df['message'][i]))
            # df['pure_log'] = pure_log_list
            # if df['pure_log'] has nan:
            # if df['pure_log'].isnull().any():
            #     print(f"Warning: pure_log has NaN in {structured_log_file}")
            #     # df['pure_log'] = df['pure_log'].fillna('')
            # df = df[['line_id', 'timestamp', 'process', 'message', 'pure_log', 'call_trace_in_log']]
            df = df[['line_id', 'timestamp', 'process', 'message', 'call_trace_in_log']]
            # df = df[['line_id', 'timestamp', 'process', 'message']]


            df.to_csv(structured_log_file, index=False)  # 不保存行索引


# def parsing_by_regex(data_loader):
    bug_id2template_id = {}
    templates_list = []
    for structured_log_file in tqdm(data_loader.structured_dir.iterdir(), desc="Processing logs", unit="log"):
        bug_id = structured_log_file.stem
        bug_id2template_id[bug_id] = {"line_num": [], "template_id": []}
        if structured_log_file.is_file():
            df = pd.read_csv(structured_log_file)
            # lines = df['pure_log'].tolist()
            for i in range(len(df)):
                if 'call_trace_in_log' in df.columns and df['call_trace_in_log'][i] == 1:
                    continue
                else:
                    line = df['message'][i]
                    if isinstance(line, str):
                        content = clean_log_line(line)

                        if content not in templates_list:
                            templates_list.append(content)

                        bug_id2template_id[bug_id]["line_num"].append(df['line_id'][i])
                        bug_id2template_id[bug_id]["template_id"].append(templates_list.index(content))

    data_loader.save_bug_id2template_id(bug_id2template_id)
    data_loader.save_templates(templates_list)



def main():
    data_loader = BasicDataLoader()
    get_structured_log(data_loader) # 先生成结构化日志




if __name__ == "__main__":
    main()







