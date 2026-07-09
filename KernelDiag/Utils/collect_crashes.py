

from Utils.read_kgym_file import *
from Instance import *
from Utils.get_modified_func_from_diff import extract_modified_methods_from_diff




if __name__ == '__main__':
    benchmark_file_list = get_benchmark_file_list(reproducer_type)
    golden_subset_data = get_golden_subset(reproducer_type)
    # all_bug_list = []
    for bug_path in tqdm(benchmark_file_list):
        bug_data = json.load(open(bug_path, "r", encoding="utf-8"))
        bug_id = bug_data["id"]

        title = bug_data["title"]

        parent_of_fix_commit = bug_data["parent_of_fix_commit"]
        parent_job_id = golden_subset_data[bug_id]["parent_job_id"]

        parent_job_id_path = GOOGLE_CLOUD_DATA_PATH / parent_job_id
        if not parent_job_id_path.exists():
            print(f"Parent job ID path {parent_job_id_path} does not exist. Skipping...")
            continue

        report_file = parent_job_id_path / "0_kvmmanager_report0"
        with open(report_file, "r") as f:
            crash_report = f.read() # 这个是没有call trace细节的，只是为了从log中截取report和log



        log_file = parent_job_id_path / "0_kvmmanager_log0"
        with open(log_file, "rb") as f:  # 以二进制模式读取
            raw_data = f.read()
            # 尝试解码，忽略错误
            crash_log = raw_data.decode('utf-8', errors='ignore')

        raw_commits = {}
        if "fix-commits" in bug_data.keys():
            raw_commits["fix-commits"] = []
            for commit in bug_data["fix-commits"]:
                raw_commits["fix-commits"].append({
                    "hash": commit["hash"],
                    "message": commit["message"],
                    "title": commit["title"],
                })
        if "cause-commit" in bug_data.keys():
            raw_commits["cause-commit"] = {
                "hash": bug_data["cause-commit"]["hash"],
                "message": bug_data["cause-commit"]["message"],
                "title": bug_data["cause-commit"]["title"],
            }


        crash = bug_data["crashes"][0]
        syz_reproducer = crash["syz-reproducer-data"]
        c_reproducer = crash["c-reproducer-data"]

        patch_diff = bug_data["patch"]
        if "patch_modified_functions" in bug_data.keys():
            patch_modified_functions = bug_data["patch_modified_functions"]
        else:
            patch_modified_functions = []
        patch_modified_files = bug_data["patch_modified_files"]

        kernel_config = crash["kernel-config-data"]
        compiler_description = crash["compiler-description"]
        architecture = crash["architecture"]
        subsystems = bug_data["subsystems"]
        modified_functions_from_diff = extract_modified_methods_from_diff(raw_commits["fix-commits"][0]["hash"])
        line_num_of_logs_before_crash_reports = get_line_num_of_logs_before_crash_reports(crash_report, crash_log)
        if line_num_of_logs_before_crash_reports < 10:
            print(f"Processing bug {bug_id}...line_num_of_logs: {line_num_of_logs_before_crash_reports}")

        modified_files = modified_functions_from_diff.keys()
        modified_functions = []
        for func in modified_functions_from_diff.values():
            modified_functions.extend(func)

        syz_report_file = REPRODUCER_ROOT / "syz_report" / f"{bug_id}.txt"
        if not syz_report_file.exists(): # syz_report是带细节的report
            print(f"Syz report file {syz_report_file} does not exist. Skipping...")
            syz_report = ""
            ex_or_im_file_type = "im"
            ex_or_im_method_type = "im"
            all_call_trace = []
        else:
            with open(syz_report_file, "r") as f:
                syz_report = f.read()

            all_call_trace = extract_call_trace(syz_report)
            func_in_all_call_trace = set()
            file_in_all_call_trace = set()
            for item in all_call_trace:
                func_in_all_call_trace.add(item[0])
                if item[1]:
                    file_in_all_call_trace.add(item[1])


            ex_or_im_file_type = "im"
            ex_or_im_method_type = "im"


            for file in modified_files:
                if file in file_in_all_call_trace:
                    ex_or_im_file_type = "ex"
                    break
            for function in modified_functions:
                if function in func_in_all_call_trace:
                    ex_or_im_method_type = "ex"
                    break



        kernel_bug = KernelBug(
                        bug_id,
                        syz_reproducer,
                        c_reproducer,

                        crash_report,
                        crash_log,
                        raw_commits,
                        patch_modified_files,
                        patch_modified_functions,
                        patch_diff,

                        kernel_config,
                        compiler_description,
                        architecture,
                        subsystems,
                        parent_of_fix_commit, modified_functions_from_diff,
                        parent_job_id,
                        all_call_trace,
                        line_num_of_logs_before_crash_reports,
                        title,
                        syz_report,
                        ex_or_im_file_type,
                        ex_or_im_method_type,
                  )
        save_bug_to_json(kernel_bug, KERNEL_BUGS_ROOT)















