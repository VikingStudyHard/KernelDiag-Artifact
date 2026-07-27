"""Canonical orchestration for full and ablation experiments."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from RootCauseEvidenceGraph.experiment_specs import ExperimentSpec
from RootCauseEvidenceGraph.pipeline_common import StageIncompleteError


BugIds = list[str]


@dataclass(frozen=True)
class ExperimentHooks:
    evidence: Mapping[str, Callable[[], Any]]
    prepare_file_problems: Callable[[BugIds], Any]
    run_file_diagnosis: Callable[[], Any]
    prepare_method_problems: Callable[[BugIds], Any]
    run_method_diagnosis: Callable[[], Any]
    prepare_inputs: Callable[[BugIds], Any] | None = None


class ArtifactIndex:
    def __init__(self, data_loader: Any, spec: ExperimentSpec):
        self.data_loader = data_loader
        self.spec = spec

    def missing_file_problems(self, bug_ids: Iterable[str]) -> BugIds:
        filename = f"{self.spec.combined_case}.txt"
        return [
            bug_id
            for bug_id in bug_ids
            if not (
                self.data_loader.get_problem_for_multi_agent(bug_id)
                / "problem_combination"
                / filename
            ).exists()
        ]

    def missing_method_problems(self, bug_ids: Iterable[str]) -> BugIds:
        filename = f"{self.spec.file_diagnosis_case}_{self.spec.combined_case}.txt"
        return [
            bug_id
            for bug_id in bug_ids
            if not (
                self.data_loader.get_problem_for_multi_agent(bug_id)
                / "problem_combination_for_method_level"
                / filename
            ).exists()
        ]


class ExperimentRunner:
    """Run every experiment through the same ordered stage protocol."""

    def __init__(
        self,
        spec: ExperimentSpec,
        hooks: ExperimentHooks,
        bug_ids: Iterable[str],
        data_loader: Any,
    ) -> None:
        self.spec = spec
        self.hooks = hooks
        self.bug_ids = list(bug_ids)
        self.data_loader = data_loader
        self.artifacts = ArtifactIndex(data_loader, spec)

    def plan(self) -> tuple[str, ...]:
        stages = ["prepare-inputs"] if self.hooks.prepare_inputs else []
        stages.extend(
            f"evidence:{source}"
            for source in ("syscall", "log", "report")
            if source in self.spec.evidence_sources and source in self.hooks.evidence
        )
        stages.extend(
            (
                "prepare-file",
                "diagnose-file",
                "evaluate-file",
                "prepare-method",
                "diagnose-method",
                "evaluate-method",
                "diagnose-top1",
                "auto-evaluate",
            )
        )
        # if self.spec.run_top1:
        #     stages.append("diagnose-top1")
        # if self.spec.run_auto_evaluation:
        #     stages.append("auto-evaluate")
        return tuple(stages)

    def run(self) -> None:
        # Imported lazily so the declarative model and comparison tools stay pure.
        from RootCauseEvidenceGraph.diagnosis_top_1 import (
            create_problem_for_top_1,
            main_run_diagnosis_for_top_1,
        )
        from RootCauseEvidenceGraph.parsing_agent_output import (
            main_parsing_for_file_level,
            main_parsing_for_method_level,
        )
        from Utils.auto_LLM_evaluation import run_auto_evaluation
        from evaluation.get_metrics import print_metrics, record_rankings

        spec = self.spec
        if self.hooks.prepare_inputs:
            self.hooks.prepare_inputs(self.bug_ids)

        for source in ("syscall", "log", "report"):
            if source not in spec.evidence_sources:
                continue
            hook = self.hooks.evidence.get(source)
            if hook is not None:
                hook()

        self.hooks.prepare_file_problems(
            self.artifacts.missing_file_problems(self.bug_ids)
        )
        missing_file_problems = self.artifacts.missing_file_problems(self.bug_ids)
        if missing_file_problems:
            raise StageIncompleteError(
                "prepare-file",
                1,
                missing_file_problems,
            )
        self.hooks.run_file_diagnosis()
        main_parsing_for_file_level(
            spec.file_diagnosis_case,
            spec.syscall_case,
            spec.log_case,
            spec.report_case,
            self.bug_ids,
            spec.llm_name,
        )
        file_case = f"{spec.file_diagnosis_case}_{spec.combined_case}"
        print_metrics(file_case, "FILE", self.bug_ids)
        record_rankings(file_case, "FILE", self.bug_ids)

        self.hooks.prepare_method_problems(
            self.artifacts.missing_method_problems(self.bug_ids)
        )
        missing_method_problems = self.artifacts.missing_method_problems(
            self.bug_ids
        )
        if missing_method_problems:
            raise StageIncompleteError(
                "prepare-method",
                1,
                missing_method_problems,
            )
        self.hooks.run_method_diagnosis()
        main_parsing_for_method_level(
            spec.method_diagnosis_case,
            spec.file_diagnosis_case,
            spec.syscall_case,
            spec.log_case,
            spec.report_case,
            self.bug_ids,
            spec.llm_name,
        )
        method_case = (
            f"{spec.method_diagnosis_case}_{spec.file_diagnosis_case}_"
            f"{spec.combined_case}"
        )
        print_metrics(method_case, "METHOD", self.bug_ids)
        record_rankings(method_case, "METHOD", self.bug_ids)

        
        create_problem_for_top_1(
            self.bug_ids,
            spec.syscall_case,
            spec.log_case,
            spec.report_case,
            spec.file_diagnosis_case,
            spec.method_diagnosis_case,
            spec.top1_case,
            spec.llm_name,
            spec.max_workers,
        )
        main_run_diagnosis_for_top_1(
            self.bug_ids,
            spec.syscall_case,
            spec.log_case,
            spec.report_case,
            spec.file_diagnosis_case,
            spec.method_diagnosis_case,
            spec.top1_case,
            spec.llm_name,
            spec.max_workers,
            spec.per_instance_call_limit,
            force_reran_all=False,
        )


        run_auto_evaluation(
            spec.name,
            spec.syscall_case,
            spec.log_case,
            spec.report_case,
            spec.file_diagnosis_case,
            spec.method_diagnosis_case,
            spec.top1_case,
            spec.llm_name,
        )
