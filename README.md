# KernelDiag: Agent-Based Root Cause Diagnosis for Kernel Crashes

We propose KernelDiag, an agent-based framework for kernel root-cause diagnosis grounded in structured reasoning over heterogeneous evidence. KernelDiag aligns runtime artifacts with code-level semantics and employs role-specialized agents to analyze syscalls, logs, and crash reports from complementary perspectives. During the reasoning process, each agent iteratively explores the kernel source code and environment artifacts while incrementally constructing structured Evidence Graph that captures inferred fault-propagation relationships.

![Overview of KernelDiag](./assets/overview.png)

## Artifact Structure

- `KernelDiag` : Main code and dataset.
- `Revised-SWE-agent` : A revised `SWE-agent` with our kernel-specific agent tools, derived from: [SWE-agent](https://github.com/swerex/sweagent)
- `Revised-SWE-ReX` : A revised `SWE-ReX`, derived from: [SWE-ReX](https://github.com/swerex/swe-rex)

## Main steps

1. Install SWE-agent from the `Revised-SWE-agent` repository.
    
    Our main modifications to `SWE-agent` repository are located in the following files and directories:
    
    ```bash
    Revised-SWE-agent/sweagent/environment/repo.py
    Revised-SWE-agent/sweagent/tools/parsing.py
    Revised-SWE-agent/tools/evidence_graph/
    Revised-SWE-agent/tools/method_info/
    ```
    
    The modifications include:
    
    - Setting `KERNEL_DIR` to the kernel repository path in the runtime container and adding it to `/root/.bashrc`, ensuring that subsequent tools can consistently locate the kernel source tree.
    - Adding an `extra_files` parameter to upload auxiliary files, such as `all_methods.json` and the kernel `.config` file, to `/root` in the agent's runtime container.
    - Adding an `evidence_graph` command-line tool for constructing Evidence Graphs through the commands, including `init_graph`, `add_node`,  `add_edge` , `show_graph`, `record_explanation`, and so on.
    - Adding a `method_content` command-line tool for retrieving the source code of a kernel function by its name.

2. Install SWE-ReX from the `Revised-SWE-ReX` repository.
    
    Our main modifications to `SWE-ReX` repository are located in the following files and directories:
    
    ```bash
    Revised-SWE-ReX/src/swerex/deployment/config.py
    Revised-SWE-ReX/src/swerex/deployment/docker.py
    ```
    
    The modifications include:
    
    - Adding a `download_dir` configuration that mounts a host directory to `/root/download_dir` in the runtime container, allowing generated evidence graphs and explanations to be persisted and retrieved after the container terminates.
3. Prepare a Docker image containing the Linux kernel repository. 
    
    By default, SWE-agent uploads the target repository to the runtime container. Because the Linux kernel repository is large, repeatedly uploading it is time-consuming. We therefore prepackage the repository in the Docker image and automatically check out the version specified by the input commit ID at runtime, substantially reducing setup time.
    
4. Prepare data and settings for KernelDiag

### (1) Install SWE-agent from the `Revised-SWE-agent` Repository

Enter the `Revised-SWE-agent` directory, upgrade `pip`, and install the project in editable mode:

```bash
cd Revised-SWE-agent
python -m pip install --upgrade pip && pip install --editable .
```

Next, edit the `.env` file in Revised-SWE-agent and add the **API key** required by the selected LLM backend:

```
vi .env
```

### (2) Install SWE-ReX from the `Revised-SWE-ReX` Repository

Enter the `Revised-SWE-ReX` directory. 

```bash
cd Revised-SWE-ReX
```

If a *proxy* is required, edit the following file:

```
Revised-SWE-ReX/src/swerex/deployment/docker.py
```

In the `DockerDeployment` class, locate the `glibc_dockerfile` property and configure the proxy settings for both the builder and production stages. If necessary, also configure the APT proxy or replace the default Debian package sources in the same function.

Finally, install the modified SWE-ReX package in editable mode:

```bash
python -m pip install -e '.[dev]'
```

### (3) Prepare a Docker image containing the Linux kernel repository

The image should be prepared as follows:

1. Use default `python3.11` as the base image. 
2. Copy the local Linux source directory (e.g.,  `/data/linux-mainline-latest-1` ) to `/root/linux-mainline-latest-1` in the image. **Note that this destination path must not be changed**.
3. Add `export KERNEL_DIR=/root/linux-mainline-latest-1` to `/root/.bashrc`.
4. If a *proxy* is required, configure the corresponding proxy settings. 
5. Build the new image as `python3.11_kernel-repo`.

The main preparation steps are as follows:

**1. Prepare the Build Directory**

Create a build directory containing the Dockerfile and Linux source code:

```bash
mkdir -p build/data
cp -r /data/linux-mainline-latest-1 build/data/
cd build
```

The directory structure should be:

```
build/
├── Dockerfile
└── data/
    └── linux-mainline-latest-1/
        ├── Makefile
        ├── arch/
        ├── drivers/
        └── ...
```

**2. Create the Dockerfile**

```docker
FROM python3.11

# Configure proxy settings if required by your network environment.

# Copy the Linux kernel repository to /root.
COPY data/linux-mainline-latest-1 /root/linux-mainline-latest-1

ENV KERNEL_DIR=/root/linux-mainline-latest-1

# Add the environment variable to root's .bashrc.
RUN echo '' >> /root/.bashrc && \
    echo '# Kernel source directory' >> /root/.bashrc && \
    echo 'export KERNEL_DIR=/root/linux-mainline-latest-1' >> /root/.bashrc
```

**3. Build the Image**

Run the following command to build the image:

```bash
docker build -t python3.11_kernel-repo .
```

### (4) Prepare data and settings for KernelDiag

### (5) Run KernelDiag


## Main prompts:
To quickly inspect each agent's prompt template, refer to the prompts below:

- Prompt for Syscall Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/testcase.yaml`
- Prompt for Log Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/log.yaml`
- Prompt for Report Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/report.yaml`
- Prompt for File-level Localization Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/localization-FILE.yaml`
- Prompt for Method-level Localization Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/localization-METHOD.yaml`
- Prompt for Diagnosis Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/diagnosis_top_1.yaml`