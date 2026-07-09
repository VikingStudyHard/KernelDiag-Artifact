import sys
sys.path.extend([".", ".."])
from CONSTANTS import *
import subprocess
import select

from litellm import register_model
register_model({
    "deepseek/deepseek-v3.2-exp": {
        "cache_creation_input_token_cost": 0.0,
        "cache_read_input_token_cost": 7e-08,
        "input_cost_per_token": 2.7e-07,
        "input_cost_per_token_cache_hit": 7e-08,
        "litellm_provider": "deepseek",
        "max_input_tokens": 65536,
        "max_output_tokens": 8192,
        "max_tokens": 8192,
        "mode": "chat",
        "output_cost_per_token": 1.1e-06,
        "supports_assistant_prefill": True,
        "supports_function_calling": True,
        "supports_prompt_caching": True,
        "supports_tool_choice": True,
        
    }
})


def run_agent(base_commit, config_file, problem_file, extra_files, graph_dir, output_log_file, execution_time_file, per_instance_call_limit):
    start_time = time.time()
    download_dir = graph_dir / "download_dir"


    if not download_dir.exists():
        download_dir.mkdir(parents=True, exist_ok=True)

    swe_cmd = [
            "sweagent", "run",
            "--config", str(config_file),
            "--agent.model.name=deepseek/deepseek-v3",
            "--agent.model.per_instance_cost_limit=2.00",
            "--agent.model.total_cost_limit=10.0",
            "--agent.model.per_instance_call_limit=" + str(per_instance_call_limit),
            "--agent.model.temperature=0.0",
            "--env.deployment.image=python3.11_kernel-repo",
            "--env.repo.base_commit=" + base_commit,
            "--env.repo.repo_name=linux-mainline-latest-1",

            "--problem_statement.path=" + str(problem_file),
            "--env.repo.extra_files=" + ",".join(extra_files),
            "--env.deployment.download_dir=" + str(download_dir),
            "--env.deployment.startup_timeout=600"
        ]


    # run the command
    print(" ".join(swe_cmd))


    # log_path = f"ecd1f6_steps_log.log"

    # 使用Popen实现实时输出，设置bufsize=1实现行缓冲
    process = subprocess.Popen(
        swe_cmd, 
        stdout=subprocess.PIPE, 
        stderr=subprocess.PIPE, 
        text=True,
        bufsize=1
    )

    # 创建日志文件
    with open(output_log_file, "w") as f:
        # 创建文件描述符到流的映射
        streams = {
            process.stdout.fileno(): (process.stdout, "stdout"),
            process.stderr.fileno(): (process.stderr, "stderr")
        }
        
        # 使用select同时监听stdout和stderr
        while streams:
            # 监听文件描述符，直到有数据可读
            ready_fds, _, _ = select.select(streams.keys(), [], [])
            
            for fd in ready_fds:
                stream, name = streams[fd]
                line = stream.readline()
                
                if line:
                    # 实时打印到控制台
                    print(line, end='')
                    sys.stdout.flush()  # 强制刷新输出缓冲区
                    
                    # 写入日志文件
                    f.write(line)
                    f.flush()  # 强制刷新日志文件
                else:
                    # 流已关闭，从映射中移除
                    del streams[fd]

    # 获取返回码
    return_code = process.wait()
    print(f"Command finished with return code: {return_code}")
    end_time = time.time()
    execution_time_sec = end_time - start_time
    with open(execution_time_file, "w") as f:
        f.write(f"{execution_time_sec:.2f}")

    return return_code




