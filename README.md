# KernelDiag: Agent-Based Root Cause Diagnosis for Kernel Crashes

We propose KernelDiag, an agent-based framework for kernel root-cause diagnosis grounded in structured reasoning over heterogeneous evidence. KernelDiag aligns runtime artifacts with code-level semantics and employs role-specialized agents to analyze syscalls, logs, and crash reports from complementary perspectives. During the reasoning process, each agent iteratively explores the kernel source code and environment artifacts while incrementally constructing structured Evidence Graph that captures inferred fault-propagation relationships.

![Overview of KernelDiag](./assets/overview.png)


The figure below shows the schema-validated evidence graphs from different artifacts.

![Example of Evidence Graph](./assets/evidence_graphs.png)

The figure below presents the causal topology structure of Evidence Graphs.

![Example of Causal Topology Structure of Evidence Graphs](./assets/causal_topology.png)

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

5. Run KernelDiag

6. Run ablation Experiments

**The details are as follows:**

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

#### Requirements for KernelDiag

KernelDiag requires Python 3.10 or later. The core Python dependencies used by the current source tree are:

| Package | Purpose |
|---|---|
| `numpy` | Numeric utilities and metric processing. |
| `pandas` | Loading and filtering structured kernel logs. |
| `tqdm` | Progress reporting for preprocessing and experiment tasks. |
| `GitPython` | Inspecting Linux repositories and commit metadata. |
| `tree-sitter` | Parsing Linux C source code for semantic function introspection. |
| `tree-sitter-c` | C-language grammar used by Tree-sitter. |
| `dynaconf` | Loading model and API configuration. |
| `openai` | OpenAI-compatible LLM client used by direct-query utilities. |
| `httpx` | HTTP transport for LLM requests. |
| `litellm` | Model-provider integration used by the Agent execution stack. |

#### Repository Structure of KernelDiag

```text
KernelDiag/
├── RootCauseEvidenceGraph/   # Full and ablation experiment pipelines
├── LLMAgent/                 # LLM utilities and direct-query baselines
├── process/                  # Dataset and source-code preprocessing
├── evaluation/               # Localization metrics and ranking generation
├── Utils/                    # Dataset and result-processing utilities
├── data/                     # Datasets and generated experiment artifacts
├── trajectories/             # Agent execution trajectories
└── CONSTANTS.py              # Shared paths and compatibility constants
```

#### Data Structure of KGYM Dataset

The `KernelDiag/data/kgym` directory contains the KGym dataset and generated experiment artifacts:

```text
KernelDiag/data/kgym/
├── bug_id_range/                 # Bug-ID lists that define experiment subsets
├── complete_structured_log/      # Structured kernel runtime logs in CSV format
├── info/                         # Dataset-wide commit and kernel-directory mappings
├── kernel_bugs/                  # Metadata and ground truth for each bug
├── method_info/                  # Extracted function metadata for each kernel version
├── metric_results/               # Parsed predictions, rankings, and evaluation metrics
├── multi_agent/<bug_id>/         # Inputs and outputs of agent-based experiments
│   ├── problems/                 # Agent input problems and supporting files
│   ├── graphs/                   # Evidence graphs and explanations
│   └── thought_action_log/       # Agent execution logs
└── no_agent/                     # Inputs and outputs of LLM single-pass manner (i.e., ablation experiment `direct-query` and LLM-assisted diagnosis evaluation)
    ├── problem/
    └── output/
```

Important files and artifacts include:

| Path | Description |
|---|---|
| `bug_id_range/<subset>.txt` | One bug ID per line; selects the cases used by an experiment. |
| `complete_structured_log/<bug_id>.csv` | Structured runtime log for one kernel bug. |
| `info/all_commit_id.json` | Maps each bug ID to the kernel commit used for analysis. |
| `info/kernel_dirs.json` | Maps each bug ID to its local kernel source checkout. |
| `kernel_bugs/<bug_id>` | Bug metadata, reproducer, crash report, patch, and localization ground truth. |
| `method_info/<bug_id>/all_methods.json` | Functions, source files, and line ranges extracted from a kernel checkout. |
| `multi_agent/<bug_id>/problems/.config` | Kernel configuration supplied to an agent. |
| `multi_agent/<bug_id>/problems/log.csv` | Structured log supplied to the Log Agent. |
| `multi_agent/<bug_id>/problems/problem_syscall_<index>.txt` | Input for one syscall-analysis task. |
| `multi_agent/<bug_id>/problems/problem_log.txt` | Input for the Log Agent. |
| `multi_agent/<bug_id>/problems/problem_report.txt` | Input for the Report Agent. |
| `multi_agent/<bug_id>/graphs/**/graph.txt` | Structured Root-Cause Evidence Graph. |
| `multi_agent/<bug_id>/graphs/**/explanation.txt` | Natural-language rationale for the generated evidence. |

The directories `bug_id_range` and `kernel_bugs` are given, while the other directories are generated during the experiment pipeline.


#### Experiment Configuration of KernelDiag

Full and ablation experiment settings are defined in:

```text
KernelDiag/RootCauseEvidenceGraph/experiment_specs.py
```

The configuration selects the dataset, bug-ID subset, evidence sources, model, case names, concurrency, and per-agent call limit. For example:

```python
reproducer_type="kgym"
bug_id_range_file="kgym_repro_all_279.txt"
evidence_sources=frozenset({"syscall", "log", "report"})
max_workers=10
per_instance_call_limit=30
```

Use a small bug-ID file such as `test_1.txt` for an initial smoke test before selecting the complete dataset.

#### Preparation of KernelDiag Data

Run all commands from the KernelDiag repository root.

- Generate the mapping from bug IDs to kernel commits:

```bash
python process/semantic_function_introspection/print_commit_id.py
```

This produces:

```text
data/kgym/info/all_commit_id.json
```

- Clone the Linux kernel repository:

```bash
git clone https://github.com/torvalds/linux.git /path/to/linux
```

- Set `REPO_ROOT` in `CONSTANTS.py` to the cloned repository, then create a checkout for the commit associated with each selected bug:

```bash
python process/semantic_function_introspection/checkout_kernel_dir.py \
    --target_path /path/to/kernel-checkouts
```

The script records the checkout paths in:

```text
data/kgym/info/kernel_dirs.json
```

- Extract function definitions and source ranges from each kernel checkout:

```bash
python process/semantic_function_introspection/extract_method_content.py
```

The extracted metadata is stored under:

```text
data/kgym/method_info/<bug_id>/all_methods.json
```

#### Log-to-Code Mapping
Log-to-Code mapping is performed by the script `process/log_mapping/run.py`. 

```bash
python process/log_mapping/run.py
```

The output is stored under:

```text
data/kgym/complete_structured_log/<bug_id>.csv
```

#### Preparation for LLM single-pass manner

LLM single-pass manner is required to run the ablation experiment `direct-query` and LLM-assisted diagnosis evaluation.


- If a *proxy* is required, set `HTTP_PROXY` in `CONSTANTS.py` to the proxy server address and port number.

- Set `BASE_URL` and `API_KEY` in `KernelDiag/data/settings.toml` for each LLM model.



### (5) Run KernelDiag

Run the full experiment pipeline with:

```bash
python RootCauseEvidenceGraph/pipeline.py
```

The pipeline executes the following stages in order:

1. construct problems for syscall, log, and report;
2. generate syscall evidence by syscall agent;
3. generate log evidence by log agent;
4. generate crash-report evidence by report agent;
5. construct file-level localization problems;
6. perform file-level root-cause localization by file-level localization agent;
7. parse and evaluate file-level predictions;
8. construct method-level localization problems;
9. perform method-level root-cause localization by method-level localization agent;
10. parse and evaluate method-level predictions;
11. generate the final Top-1 root-cause explanation by explanation agent;
12. run automatic LLM-based evaluation.

The stages are sequential and protected by strict completion barriers. The syscall stage must finish before the log stage begins, all evidence stages must finish before file-level problem construction begins, and file-level outputs must be complete before method-level processing starts.

A stage is considered complete only when every selected case passes its artifact validation rules. Calling an Agent successfully is not sufficient by itself: KernelDiag validates the files written to disk before allowing a downstream stage to run.


The settings are defined in:

```text
RootCauseEvidenceGraph/experiment_runner.py
```

#### Main Prompts
To quickly inspect each agent's prompt template, refer to the prompts below:

- Prompt for Syscall Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/testcase.yaml`
- Prompt for Log Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/log.yaml`
- Prompt for Report Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/report.yaml`
- Prompt for File-level Localization Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/diagnosis-FILE.yaml`
- Prompt for Method-level Localization Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/diagnosis-METHOD.yaml`
- Prompt for Diagnosis Agent: `KernelDiag/RootCauseEvidenceGraph/config_yaml/diagnosis_top_1.yaml`

#### Concurrency

Tasks within an individual stage run concurrently through a thread pool controlled by `max_workers`:

- For syscall evidence, each `(bug_id, syscall)` pair is an independent task. Multiple syscalls from the same bug may therefore run concurrently.
- For log and report evidence, each bug ID is an independent task.
- File-level and method-level problem construction and diagnosis also process different bug IDs concurrently.

Task completion order is not guaranteed. A stage waits for all its submitted tasks before the next stage starts.

#### Stage Validation and Retry Policy

KernelDiag validates generated artifacts both before and after an Agent task runs. Depending on the stage, validation checks include:

- the expected output directory exists;
- required `graph.txt` and `explanation.txt` files exist;
- required files are not empty;
- the thought-action log exists and is not empty;
- file-level output contains `[BUGGY_FILE]`;
- method-level output contains `[BUGGY_METHOD]`.

If some tasks remain incomplete after a round, only those tasks are submitted again. Cases that already passed validation are not rerun. The default retry settings in the shared pipeline helpers are:

```python
max_attempts = 5
retry_delay_seconds = 5.0
```

The same behavior applies to syscall, log, report, file-level diagnosis, method-level diagnosis, and final Top-1 diagnosis. Problem-construction stages also verify that every expected output file was actually created.

If any task is still incomplete after the final attempt, KernelDiag raises `StageIncompleteError` and stops the pipeline. The exception reports the failed stage, the remaining bug IDs or syscall tasks, and the corresponding validation reasons. Downstream stages are never run with incomplete upstream artifacts.

#### Outputs and Evaluation

Agent evidence and execution logs are stored under:

```text
data/kgym/multi_agent/<bug_id>/
├── graphs/
└── thought_action_log/
```

Parsed localization results and rankings are stored under:

```text
data/kgym/metric_results/
├── FILE_level_RCA/
│   ├── result_parsing/
│   └── show_ranking/
└── METHOD_level_RCA/
    ├── result_parsing/
    └── show_ranking/
```

The localization evaluation reports Top-1, Top-3, Top-5, Top-10, Mean Reciprocal Rank (MRR), and Mean First Rank (MFR).

#### Resuming an Interrupted Run

Before scheduling an Agent task, KernelDiag checks whether its existing artifacts are complete and valid. Therefore, restarting the same experiment automatically skips completed tasks and resumes from missing or invalid ones. The strict completion barriers and retry policy described above still apply after a restart.

> **Resource note:** A complete experiment may launch multiple concurrent Agent processes and incur substantial LLM usage. Validate the setup with a small bug subset and increase `max_workers` carefully.




### (6) Run Ablation Experiments

KernelDiag provides ablation experiments to measure the contribution of  (i) heterogeneous artifacts, (ii) the reasoning framework, and (iii) key architec-tural components. Every ablation preset inherits the dataset, bug subset, model, concurrency, and call-limit settings from the `full` preset unless the preset explicitly overrides a field. This keeps the evaluated cases and runtime settings aligned with the full experiment.

| Preset | Pipeline entry point | Change from `full` | Purpose |
|---|---|---|---|
| `wo-syscall` | `pipeline_wo_syscall.py` | Uses only log and crash-report artifacts. | Measures the contribution of syscall. |
| `wo-log` | `pipeline_wo_log.py` | Uses only syscall and crash-report artifacts. | Measures the contribution of log. |
| `wo-report` | `pipeline_wo_report.py` | Uses only syscall and log artifacts. | Measures the contribution of crash report. |
| `direct-query` | `pipeline_no_agent.py` | Directly queries the LLM in a single-pass manner. | Measures the contribution of repository-level exploration and intermediate evidence construction by agents. |
| `single-agent` | `pipeline_single_agent.py` | Merges all heterogeneous inputs into a single agent to force unified reasoning over mixed-format artifacts. | Measures the contribution of the artifact-specialized agents. |
| `no-log-mapping` | `pipeline_for_no_log_mapping.py` | Removes source-location information from structured logs. | Measures the contribution of mapping logs to kernel functions and source locations. |
| `no-introspection` | `pipeline_no_introspection.py` | Disables semantic function introspection. | Measures the contribution of extracted function metadata and source-code introspection. |
| `no-config` | `pipeline_for_no_config.py` | Removes the kernel `.config` from Agent inputs. | Measures the contribution of kernel configuration context. |
| `flat-text` | `pipeline_for_flat_text.py` | Changes `output_format` from an evidence graph to flat text. | Measures the contribution of the structured Root-Cause Evidence Graph representation. |




For example, run the experiment without log evidence with:

```bash
python RootCauseEvidenceGraph/pipeline_wo_log.py
```

Run the flat-text representation ablation with:

```bash
python RootCauseEvidenceGraph/pipeline_for_flat_text.py
```

The repository also includes the following comparison variants. They are configured through the same `ExperimentSpec` mechanism but change the model or Agent architecture rather than removing one individual component:

| Preset | Pipeline entry point | Description |
|---|---|---|
| `qwen` | `pipeline_qwen.py` | Runs the pipeline with Qwen3-Max instead of the default DeepSeek-V3 model. |
| `single-agent` | `pipeline_single_agent.py` | Replaces the multi-stage evidence-agent setup with a single-agent diagnosis workflow. |
| `direct-query` | `pipeline_no_agent.py` | Provides the no-agent/direct-query comparison and its evaluation entry point. |

All variants use distinct case names for their generated problems, graphs, logs, parsed predictions, and rankings. Consequently, their artifacts can coexist under the same `bug_id` directory without overwriting the full experiment. Existing valid artifacts are reused according to the stage validation and retry policy described below.

The effective scientific differences between two presets can also be inspected programmatically:

```python
from RootCauseEvidenceGraph.experiment_specs import PRESETS, diff_experiments

differences = diff_experiments(
    PRESETS["full"],
    PRESETS["wo-log"],
)
print(differences)
```

## Hint-Aware Ablation Results


To investigate how hint availability affects the contributions of KernelDiag's components, we further analyze the ablation results separately for M-Hint and M-NoHint cases. 
Due to space limitations, the paper reports the key findings of the hint-aware ablation analysis, while the complete per-metric results are provided here.

![Hint-Aware Ablation Study of KernelDiag](./assets/ablation_study.png)

The table above presents the ablation results on the full dataset (`M-All`) and the two hint-availability subsets: `M-Hint` and `M-NoHint`. 
Note that these subsets are defined post hoc based on ground-truth annotations indicating whether explicit location hints to the faulty method are available in the diagnostic artifacts. 
They are used exclusively for evaluation and are not provided to KernelDiag during diagnosis.
For each subset, we report the performance of the complete KernelDiag pipeline and all ablated variants across six localization metrics: Top@1, Top@3, Top@5, Top@10, MRR, and MFR. 
Overall, these results indeed demonstrate that KernelDiag's component contributions depend on hint availability.

**(I) Artifact-specific agents**. The contributions of individual agents vary considerably with hint availability.
**Syscall and Log Agents**: Removing either agent causes substantially greater relative performance degradation on M-NoHint than on M-Hint. For example, removing the Syscall Agent reduces Top@10 by 32.50% on M-NoHint, compared with 5.13% on M-Hint. Similarly, removing the Log Agent reduces Top@10 by 32.50% on M-NoHint, compared with only 0.64% on M-Hint. These findings suggest that syscall and log evidence are particularly valuable when explicit root-cause hints are unavailable.
**Report Agent**: In contrast, it contributes more substantially to M-Hint cases. Removing it reduces Top@10 from 95.12% to 20.12% on M-Hint, compared with 34.78% to 23.48% on M-NoHint. This suggests that report analysis is particularly effective at exploiting explicit diagnostic clues. Interestingly, removing the Report Agent slightly improves M-NoHint Top@1 (5.22% to 6.09%), potentially because reported crash locations do not always coincide with the underlying faulty methods. Nevertheless, its removal degrades Top@3–Top@10, MRR, and MFR, indicating an overall positive contribution.

**(II) Reasoning framework**. Replacing iterative agent execution with DirectQuery or merging artifact-specialized agents into a SingleAgent leads to greater relative performance degradation on M-NoHint. This highlights the importance of iterative exploration and artifact-specialized reasoning when root causes must be inferred from complementary diagnostic evidence rather than explicit hints.

**(III) Supporting mechanisms**. Removing Log-to-Code Mapping, Semantic Function Introspection, or Environment-Aware Semantic Pruning also causes greater relative degradation on M-NoHint, suggesting their importance in extracting and reasoning over implicit fault-related evidence. 
In comparison, removing the Evidence Graph affects both subsets, indicating its broader role in structuring and integrating diagnostic evidence.

These results provide a detailed quantitative comparison of individual component contributions under different hint conditions and support the analysis presented in Section V-C (RQ3: Component Contribution) of our paper.
