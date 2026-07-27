"""Shared helpers for full and ablation experiment pipelines.

This module contains mechanics that are independent from a specific experiment.
Experiment-specific prompt construction and agent selection stay in the
corresponding pipeline module.
"""
from __future__ import annotations

import concurrent.futures
import shutil
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from tqdm import tqdm


class StageIncompleteError(RuntimeError):
    """Raised when a stage cannot produce valid artifacts for every task."""

    def __init__(self, stage: str, attempts: int, pending: list[str]):
        self.stage = stage
        self.attempts = attempts
        self.pending = tuple(pending)
        preview = ", ".join(pending[:10])
        if len(pending) > 10:
            preview += f", ... and {len(pending) - 10} more"
        super().__init__(
            f"Stage {stage!r} is incomplete after {attempts} attempt(s); "
            f"{len(pending)} task(s) remain: {preview}"
        )


@dataclass(frozen=True)
class EvidencePolicy:
    """Artifact validation and execution differences for an evidence stage."""

    stage: Literal["syscall", "log", "report"]
    required_artifacts: tuple[str, ...]
    require_nonempty_graph: bool = True
    min_graph_lines: int | None = None
    required_graph_text: str | None = None
    require_log_file: bool = True
    require_nonempty_log: bool = True
    forbidden_log_text: str | None = None # 'bash-$DISCUSSION'
    catch_read_errors: bool = True
    worker_kwargs: dict[str, Any] = field(default_factory=dict)


def clear_directory(folder_path: str | Path) -> None:
    """Delete and recreate a directory when it exists."""
    path = Path(folder_path)

    if path.exists() and path.is_dir():
        shutil.rmtree(path)
        path.mkdir(parents=True, exist_ok=True)
        print(f"已清空文件夹: {path}")
    else:
        print(f"文件夹不存在或不是目录: {path}")


def clear_files(folder_path: str | Path) -> None:
    """Remove generated explanation and graph artifacts from a directory."""
    path = Path(folder_path)

    if path.exists() and path.is_dir():
        for filename in ("explanation.txt", "graph.txt"):
            generated_file = path / filename
            if generated_file.exists():
                generated_file.unlink()
                print(f"已删除文件: {generated_file}")
    else:
        print(f"文件夹不存在或不是目录: {path}")


def prepare_problems_in_parallel(
    bug_ids: Iterable[str],
    *,
    max_workers: int,
    prepare_one: Callable[..., Any],
    data_loader: Any,
    prepare_args: tuple[Any, ...] = (),
    prepare_kwargs: dict[str, Any] | None = None,
) -> None:
    """Run one problem-construction function for every bug in a thread pool."""
    kwargs = prepare_kwargs or {}
    bug_ids = list(bug_ids)

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        futures = [
            executor.submit(
                prepare_one,
                data_loader,
                bug_id,
                *prepare_args,
                **kwargs,
            )
            for bug_id in bug_ids
        ]
        print(f"Submitted {len(futures)} tasks to thread pool. Waiting for completion...")
        concurrent.futures.wait(futures)
        failures = []
        for future in futures:
            try:
                future.result()
            except Exception as exc:
                failures.append(exc)
        if failures:
            raise RuntimeError(
                f"{len(failures)} problem preparation task(s) failed"
            ) from failures[0]
        print("All combination processing tasks completed.")


def run_evidence_stage(
    bug_ids: Iterable[str],
    *,
    data_loader: Any,
    commit_data: dict[str, Any],
    run_agent: Callable[..., Any],
    case_name: str,
    max_workers: int,
    per_instance_call_limit: int,
    policy: EvidencePolicy,
    force_rerun: bool = False,
    artifact_case_name: str | None = None,
    force_artifact_case_name: str | None = None,
    max_attempts: int = 5,
    retry_delay_seconds: float = 5.0,
    _attempt: int = 1,
) -> None:
    """Run syscall, log, or report evidence collection with an explicit policy."""
    bug_ids = list(bug_ids)
    artifact_case_name = artifact_case_name or case_name
    force_artifact_case_name = force_artifact_case_name or artifact_case_name

    def artifact_paths(
        bug_id: str,
        task_id: str | None,
        current_case_name: str,
    ) -> tuple[Path, Path]:
        graph_root = data_loader.get_graph_for_multi_agent(bug_id) / current_case_name
        log_root = data_loader.get_thought_action_log_for_multi_agent(bug_id) / current_case_name
        if policy.stage == "syscall":
            assert task_id is not None
            return (
                graph_root / f"syscall_{task_id}" / "download_dir",
                log_root / f"output_syscall_{task_id}.log",
            )
        return (
            graph_root / policy.stage / "download_dir",
            log_root / f"output_{policy.stage}.log",
        )

    def should_rerun(
        bug_id: str,
        task_id: str | None,
    ) -> tuple[bool, str | None, Path | None]:
        download_dir, action_log = artifact_paths(
            bug_id, task_id, artifact_case_name
        )
        if not download_dir.exists():
            return True, f"不存在download_dir: {download_dir}", download_dir

        missing = [
            filename
            for filename in policy.required_artifacts
            if not (download_dir / filename).exists()
        ]
        if missing:
            return True, f"不存在{'或'.join(missing)}", download_dir

        graph_content: str | None = None
        if any(
            (
                policy.require_nonempty_graph,
                policy.min_graph_lines is not None,
                policy.required_graph_text is not None,
            )
        ):
            graph_file = download_dir / "graph.txt"
            if graph_file.exists():
                try:
                    graph_content = graph_file.read_text(encoding="utf-8")
                except Exception:
                    if not policy.catch_read_errors:
                        raise
                    graph_content = ""

        if policy.require_nonempty_graph and graph_content == "":
            return True, "graph.txt为空", download_dir
        if (
            policy.min_graph_lines is not None
            and graph_content is not None
            and len(graph_content.splitlines()) < policy.min_graph_lines
        ):
            return True, "graph.txt中行数不够", download_dir
        if (
            policy.required_graph_text is not None
            and graph_content
            and policy.required_graph_text not in graph_content
        ):
            return (
                True,
                f"graph.txt中不存在{policy.required_graph_text}",
                download_dir,
            )

        if policy.require_log_file and not action_log.exists():
            return True, f"不存在thought_action_log_file: {action_log}", download_dir

        log_content: str | None = None
        if policy.require_nonempty_log or policy.forbidden_log_text is not None:
            if action_log.exists():
                try:
                    log_content = action_log.read_text(encoding="utf-8")
                except Exception:
                    if not policy.catch_read_errors:
                        raise
                    log_content = ""
        if policy.require_nonempty_log and log_content == "":
            return True, "thought_action_log_file为空", download_dir
        if (
            policy.forbidden_log_text is not None
            and log_content is not None
            and policy.forbidden_log_text in log_content
        ):
            return (
                True,
                f"thought_action_log_file中包含{policy.forbidden_log_text}",
                download_dir,
            )
        return False, None, None

    task_candidates: list[tuple[str, str | None]] = []
    if policy.stage == "syscall":
        for bug_id in bug_ids:
            problem_dir = data_loader.get_problem_for_multi_agent(bug_id)
            syscall_numbers = sorted(
                {
                    item.stem.split("_")[2]
                    for item in problem_dir.iterdir()
                    if item.is_file() and "problem_syscall_" in item.stem
                }
            )
            task_candidates.extend((bug_id, number) for number in syscall_numbers)
    else:
        task_candidates.extend((bug_id, None) for bug_id in bug_ids)

    tasks: list[tuple[str, str | None]] = []
    print(f"开始检查 {len(task_candidates)} 个{policy.stage}任务...")
    with tqdm(task_candidates, desc=f"检查{policy.stage}任务", unit="task") as progress:
        for bug_id, task_id in progress:
            if force_rerun:
                download_dir, _ = artifact_paths(
                    bug_id, task_id, force_artifact_case_name
                )
                need_rerun, reason = True, "force rerun"
            else:
                need_rerun, reason, download_dir = should_rerun(bug_id, task_id)
            if not need_rerun:
                continue
            task_label = f", Syscall {task_id}" if task_id is not None else ""
            print(f"\nBug {bug_id}{task_label}: {reason}")
            if download_dir is not None and download_dir.exists():
                clear_files(download_dir)
            tasks.append((bug_id, task_id))

    if not tasks:
        print(f"\n没有需要处理的{policy.stage}任务")
        return

    print(f"\n开始处理 {len(tasks)} 个{policy.stage}任务...")
    failures: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_task: dict[
            concurrent.futures.Future[Any], tuple[str, str | None]
        ] = {}
        for bug_id, task_id in tasks:
            agent_args = [
                data_loader,
                bug_id,
                commit_data[bug_id]["commit_id"],
            ]
            if policy.stage == "syscall":
                agent_args.append(task_id)
            agent_args.extend((case_name, per_instance_call_limit))
            future = executor.submit(
                run_agent,
                *agent_args,
                **policy.worker_kwargs,
            )
            future_to_task[future] = (bug_id, task_id)

        with tqdm(
            total=len(future_to_task),
            desc=f"处理{policy.stage}进度",
            unit="task",
        ) as progress:
            for future in concurrent.futures.as_completed(future_to_task):
                bug_id, task_id = future_to_task[future]
                try:
                    future.result()
                except Exception as exc:
                    task_label = (
                        f", Syscall {task_id}" if task_id is not None else ""
                    )
                    error = f"Bug {bug_id}{task_label} 处理失败: {exc}"
                    failures.append(error)
                    print(f"\n{error}")
                finally:
                    progress.update(1)

    print(f"\n所有{policy.stage}任务处理完成")
    if failures:
        print(f"失败: {len(failures)} 个")

    remaining = [
        (bug_id, task_id, should_rerun(bug_id, task_id)[1])
        for bug_id, task_id in task_candidates
        if should_rerun(bug_id, task_id)[0]
    ]
    if not remaining:
        print(f"{policy.stage}阶段的全部任务均已通过产物校验")
        return

    pending_labels = [
        f"{bug_id}/syscall_{task_id}: {reason}"
        if task_id is not None
        else f"{bug_id}: {reason}"
        for bug_id, task_id, reason in remaining
    ]
    if _attempt >= max_attempts:
        raise StageIncompleteError(policy.stage, _attempt, pending_labels)

    print(
        f"{policy.stage}阶段仍有 {len(remaining)} 个任务不完整；"
        f"{retry_delay_seconds:g} 秒后进行第 {_attempt + 1}/{max_attempts} 次尝试"
    )
    if retry_delay_seconds > 0:
        time.sleep(retry_delay_seconds)
    return run_evidence_stage(
        bug_ids,
        data_loader=data_loader,
        commit_data=commit_data,
        run_agent=run_agent,
        case_name=case_name,
        max_workers=max_workers,
        per_instance_call_limit=per_instance_call_limit,
        policy=policy,
        force_rerun=False,
        artifact_case_name=artifact_case_name,
        force_artifact_case_name=force_artifact_case_name,
        max_attempts=max_attempts,
        retry_delay_seconds=retry_delay_seconds,
        _attempt=_attempt + 1,
    )


def run_diagnosis_stage(
    bug_ids: Iterable[str],
    *,
    data_loader: Any,
    commit_data: dict[str, Any],
    run_agent: Callable[..., Any],
    diagnosis_case_name: str,
    syscall_case_name: str,
    log_case_name: str,
    report_case_name: str,
    max_workers: int,
    per_instance_call_limit: int,
    expected_marker: str,
    force_rerun_all: bool = False,
    parent_case_name: str | None = None,
    combined_name: str | None = None,
    force_combined_name: str | None = None,
    run_agent_kwargs: dict[str, Any] | None = None,
    max_attempts: int = 5,
    retry_delay_seconds: float = 5.0,
    _attempt: int = 1,
) -> None:
    """Run a file- or method-level diagnosis stage.

    ``parent_case_name`` distinguishes method-level output layout from the
    file-level layout.  Naming and agent keyword arguments remain explicit so
    model and ablation variants do not need their own orchestration loops.
    """
    bug_ids = list(bug_ids)
    run_agent_kwargs = run_agent_kwargs or {}
    combined_name = combined_name or (
        f"{syscall_case_name}_{log_case_name}_{report_case_name}"
    )
    force_combined_name = force_combined_name or combined_name

    graph_root_parts = [diagnosis_case_name]
    log_root_parts = [diagnosis_case_name]
    if parent_case_name is not None:
        graph_root_parts.append(parent_case_name)
        log_root_parts.append(parent_case_name)

    def artifact_paths(bug_id: str, current_combined_name: str) -> tuple[Path, Path]:
        graph_root = data_loader.get_graph_for_multi_agent(bug_id)
        log_root = data_loader.get_thought_action_log_for_multi_agent(bug_id)
        download_dir = graph_root.joinpath(
            *graph_root_parts, current_combined_name, "download_dir"
        )
        thought_action_log = log_root.joinpath(
            *log_root_parts, f"output_{current_combined_name}.log"
        )
        return download_dir, thought_action_log

    def should_rerun(bug_id: str) -> tuple[bool, str | None, Path | None]:
        download_dir, thought_action_log = artifact_paths(bug_id, combined_name)
        explanation_file = download_dir / "explanation.txt"

        explanation_content = ""
        log_content = ""
        if explanation_file.exists():
            try:
                explanation_content = explanation_file.read_text(encoding="utf-8")
            except Exception as exc:
                print(f"读取explanation.txt失败: {exc}")
        if thought_action_log.exists():
            try:
                log_content = thought_action_log.read_text(encoding="utf-8")
            except Exception as exc:
                print(f"读取日志文件失败: {exc}")

        conditions = [
            (not download_dir.exists(), f"不存在download_dir: {download_dir}"),
            (not explanation_file.exists(), "不存在explanation.txt"),
            (explanation_file.exists() and not explanation_content.strip(), "explanation.txt为空"),
            (
                bool(explanation_content) and expected_marker not in explanation_content,
                f"explanation.txt中不存在{expected_marker}",
            ),
            (
                not thought_action_log.exists(),
                f"不存在thought_action_log_file: {thought_action_log}",
            ),
            (
                thought_action_log.exists() and not log_content.strip(),
                "thought_action_log_file为空",
            ),
            (
                bool(log_content) and "bash-$DISCUSSION" in log_content,
                "thought_action_log_file中包含bash-$DISCUSSION",
            ),
        ]
        for condition, reason in conditions:
            if condition:
                return True, reason, download_dir
        return False, None, None

    tasks: list[tuple[str, str]] = []
    print(f"开始检查 {len(bug_ids)} 个bug的diagnosis...")

    if force_rerun_all:
        for bug_id in bug_ids:
            download_dir, _ = artifact_paths(bug_id, force_combined_name)
            if download_dir.exists():
                clear_files(download_dir)
            tasks.append((bug_id, commit_data[bug_id]["commit_id"]))
    else:
        with tqdm(bug_ids, desc="检查bugs的diagnosis", unit="bug") as progress:
            for bug_id in progress:
                need_rerun, reason, download_dir = should_rerun(bug_id)
                if not need_rerun:
                    continue
                print(f"\nBug {bug_id}: {reason}")
                if download_dir is not None and download_dir.exists():
                    clear_files(download_dir)
                tasks.append((bug_id, commit_data[bug_id]["commit_id"]))

    if not tasks:
        print("\n所有bug的diagnosis都已完整，无需处理")
        return

    print(f"\n开始处理 {len(tasks)} 个diagnosis任务...")
    failures: list[str] = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_bug: dict[concurrent.futures.Future[Any], str] = {}
        for bug_id, base_commit in tasks:
            agent_args = [
                data_loader,
                bug_id,
                base_commit,
                diagnosis_case_name,
            ]
            if parent_case_name is not None:
                agent_args.append(parent_case_name)
            agent_args.extend(
                [
                    syscall_case_name,
                    log_case_name,
                    report_case_name,
                    per_instance_call_limit,
                ]
            )
            future = executor.submit(run_agent, *agent_args, **run_agent_kwargs)
            future_to_bug[future] = bug_id

        with tqdm(total=len(future_to_bug), desc="处理diagnosis任务", unit="task") as progress:
            for future in concurrent.futures.as_completed(future_to_bug):
                bug_id = future_to_bug[future]
                try:
                    future.result()
                except Exception as exc:
                    error = f"Bug {bug_id} 处理失败: {exc}"
                    failures.append(error)
                    print(f"\n{error}")
                finally:
                    progress.update(1)

    print(f"\n{'=' * 60}")
    print("诊断任务完成统计:")
    print(f"  成功: {len(tasks) - len(failures)} 个")
    print(f"  失败: {len(failures)} 个")
    if failures:
        print("\n失败的bug列表:")
        for failure in failures[:10]:
            print(f"  {failure}")
        if len(failures) > 10:
            print(f"  ... 还有 {len(failures) - 10} 个失败")
    print(f"{'=' * 60}")

    remaining = [
        (bug_id, should_rerun(bug_id)[1])
        for bug_id in bug_ids
        if should_rerun(bug_id)[0]
    ]
    if not remaining:
        print(f"{diagnosis_case_name}阶段的全部case均已通过产物校验")
        return

    pending_labels = [f"{bug_id}: {reason}" for bug_id, reason in remaining]
    if _attempt >= max_attempts:
        raise StageIncompleteError(
            diagnosis_case_name,
            _attempt,
            pending_labels,
        )

    print(
        f"{diagnosis_case_name}阶段仍有 {len(remaining)} 个case不完整；"
        f"{retry_delay_seconds:g} 秒后进行第 {_attempt + 1}/{max_attempts} 次尝试"
    )
    if retry_delay_seconds > 0:
        time.sleep(retry_delay_seconds)
    return run_diagnosis_stage(
        bug_ids,
        data_loader=data_loader,
        commit_data=commit_data,
        run_agent=run_agent,
        diagnosis_case_name=diagnosis_case_name,
        syscall_case_name=syscall_case_name,
        log_case_name=log_case_name,
        report_case_name=report_case_name,
        max_workers=max_workers,
        per_instance_call_limit=per_instance_call_limit,
        expected_marker=expected_marker,
        force_rerun_all=False,
        parent_case_name=parent_case_name,
        combined_name=combined_name,
        force_combined_name=force_combined_name,
        run_agent_kwargs=run_agent_kwargs,
        max_attempts=max_attempts,
        retry_delay_seconds=retry_delay_seconds,
        _attempt=_attempt + 1,
    )
