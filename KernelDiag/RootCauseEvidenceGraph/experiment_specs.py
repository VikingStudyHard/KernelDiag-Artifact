"""Declarative definitions for full and ablation experiments."""

from __future__ import annotations

from dataclasses import dataclass, fields
from typing import Literal


EvidenceSource = Literal["syscall", "log", "report"]
AgentBackend = Literal["multi-agent", "single-agent", "direct-query"]


@dataclass(frozen=True)
class ExperimentSpec:
    name: str
    baseline: str | None
    reproducer_type: str
    bug_id_range_file: str
    evidence_sources: frozenset[EvidenceSource]
    model: str
    agent_backend: AgentBackend
    output_format: Literal["graph", "flat-text"]
    include_kernel_config: bool
    include_log_location: bool
    enable_introspection: bool
    syscall_case: str
    log_case: str
    report_case: str
    file_diagnosis_case: str
    method_diagnosis_case: str
    top1_case: str
    per_instance_call_limit: int = 30
    max_workers: int = 10
    suffix_evidence_case_with_llm: bool = False

    @property
    def llm_name(self) -> str:
        """Return the artifact/model suffix derived from the configured model."""
        if self.model == "deepseek-v3":
            return "" 
        elif self.model == "qwen3-max":
            return "qwen3" 
        else:
            return self.model

    def evidence_case(self, source: EvidenceSource) -> str:
        case_name = getattr(self, f"{source}_case")
        if self.suffix_evidence_case_with_llm:
            return f"{case_name}{self.llm_name}"
        return case_name

    @property
    def combined_case(self) -> str:
        return "_".join(
            self.evidence_case(source)
            for source in ("syscall", "log", "report")
        )


FULL = ExperimentSpec(
    name="full",
    baseline=None,
    reproducer_type="kgym",
    # bug_id_range_file="kgym_repro_all_279.txt",
    bug_id_range_file="test_1.txt",
    evidence_sources=frozenset({"syscall", "log", "report"}),
    model="deepseek-v3",
    agent_backend="multi-agent",
    output_format="graph",
    include_kernel_config=True,
    include_log_location=True,
    enable_introspection=True,
    syscall_case="testcase",
    log_case="log",
    report_case="report",
    file_diagnosis_case="diagnosis-FILE",
    method_diagnosis_case="diagnosis-METHOD",
    top1_case="diagnosis_top_1",
)


PRESETS: dict[str, ExperimentSpec] = {
    "full": FULL,
    "flat-text": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "flat-text",
            "baseline": "full",
            "output_format": "flat-text",
            "syscall_case": "testcase-text-output",
            "log_case": "log-text-output",
            "report_case": "report-text-output",
        }
    ),
    "no-config": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "no-config",
            "baseline": "full",
            "include_kernel_config": False,
            "syscall_case": "testcase-no-config",
            "log_case": "log-no-config",
            "report_case": "report-no-config",
            "file_diagnosis_case": "diagnosis-FILE-no-config",
            "method_diagnosis_case": "diagnosis-METHOD-no-config",
            "top1_case": "diagnosis_top_1-no-config",
        }
    ),
    "no-log-mapping": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "no-log-mapping",
            "baseline": "full",
            "include_log_location": False,
            "log_case": "log-no-location",
        }
    ),
    "no-introspection": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "no-introspection",
            "baseline": "full",
            "enable_introspection": False,
            "syscall_case": "testcase-no-introspection",
            "log_case": "log-no-introspection",
            "report_case": "report-no-introspection",
            "file_diagnosis_case": "diagnosis-FILE-no-introspection",
            "method_diagnosis_case": "diagnosis-METHOD-no-introspection",
            "top1_case": "diagnosis_top_1-no-introspection",
        }
    ),
    "qwen": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "qwen",
            "baseline": "full",
            "model": "qwen3-max",
            "suffix_evidence_case_with_llm": True,
        }
    ),
    "single-agent": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "single-agent",
            "baseline": "full",
            "evidence_sources": frozenset(),
            "agent_backend": "single-agent",
            "syscall_case": "none",
            "log_case": "none",
            "report_case": "none",
            "file_diagnosis_case": "diagnosis-single-FILE",
            "method_diagnosis_case": "diagnosis-single-METHOD",
        }
    ),
    "wo-log": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "wo-log",
            "baseline": "full",
            "evidence_sources": frozenset({"syscall", "report"}),
            "log_case": "none",
            "file_diagnosis_case": "diagnosis-no-log-FILE",
            "method_diagnosis_case": "diagnosis-no-log-METHOD",
        }
    ),
    "wo-report": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "wo-report",
            "baseline": "full",
            "evidence_sources": frozenset({"syscall", "log"}),
            "report_case": "none",
            "file_diagnosis_case": "diagnosis-no-report-FILE",
            "method_diagnosis_case": "diagnosis-no-report-METHOD",
        }
    ),
    "wo-syscall": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "wo-syscall",
            "baseline": "full",
            "evidence_sources": frozenset({"log", "report"}),
            "syscall_case": "none",
            "log_case": "log-wo-syscall",
            "report_case": "report-wo-syscall",
            "file_diagnosis_case": "diagnosis-no-syscall-FILE",
            "method_diagnosis_case": "diagnosis-no-syscall-METHOD",
        }
    ),
    "direct-query": ExperimentSpec(
        **{
            **FULL.__dict__,
            "name": "direct-query",
            "baseline": "full",
            "evidence_sources": frozenset(),
            "agent_backend": "direct-query",
            "syscall_case": "syscall_no_agent",
            "log_case": "log_no_agent",
            "report_case": "report_no_agent",
            "file_diagnosis_case": "diag-FILE_no_agent",
            "method_diagnosis_case": "diag-METHOD_no_agent",
            "top1_case": "diag_no_agent",
        }
    ),
}


COMPARISON_METADATA_FIELDS = {
    "name",
    "baseline",
    "syscall_case",
    "log_case",
    "report_case",
    "file_diagnosis_case",
    "method_diagnosis_case",
    "top1_case",
}


def diff_experiments(
    baseline: ExperimentSpec,
    candidate: ExperimentSpec,
) -> dict[str, tuple[object, object]]:
    """Return scientific/configuration differences, excluding identifiers."""
    differences: dict[str, tuple[object, object]] = {}
    for item in fields(ExperimentSpec):
        if item.name in COMPARISON_METADATA_FIELDS:
            continue
        before = getattr(baseline, item.name)
        after = getattr(candidate, item.name)
        if before != after:
            differences[item.name] = (before, after)
    return differences
