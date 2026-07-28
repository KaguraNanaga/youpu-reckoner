"""Auditable evidence signals, qualitative pathways, and macro report rendering.

This module intentionally contains no API for combining pathway intervals into a target
probability. Pathways disclose an analyst judgment; they are not a probability calculator.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
import re
from typing import TYPE_CHECKING, Mapping

from .targets import ForecastTarget, ScopeJudgment, TargetScope

if TYPE_CHECKING:
    from .estimate import AnalystEstimate, AnalystPermit


class EvidenceChannel(str, Enum):
    REFERENCE_CLASS = "reference_class"
    OFFICIAL_ASSESSMENT = "official_assessment"
    PHYSICAL_ACTIVITY = "physical_activity"
    FINANCIAL_MARKET = "financial_market"
    PREDICTION_MARKET = "prediction_market"
    NEWS_EVENT = "news_event"
    STRUCTURAL = "structural"
    EXPERT_JUDGMENT = "expert_judgment"


class SignalDirection(str, Enum):
    RAISES = "raises"
    LOWERS = "lowers"
    AMBIGUOUS = "ambiguous"
    CONTEXT_ONLY = "context_only"


class SignalStrength(str, Enum):
    WEAK = "weak"
    MODERATE = "moderate"
    STRONG = "strong"


def _require_timestamp(value: str, name: str) -> None:
    if not value.strip():
        raise ValueError(f"{name} cannot be empty")
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError as exc:
        raise ValueError(f"{name} must be an ISO-8601 timestamp") from exc
    if parsed.tzinfo is None:
        raise ValueError(f"{name} must include a timezone")


@dataclass(frozen=True)
class EvidenceSignal:
    signal_id: str
    channel: EvidenceChannel
    source: str
    observed_at: str
    pathway_ids: tuple[str, ...]
    direction: SignalDirection
    strength: SignalStrength
    strength_rationale: str
    shared_factor: str
    rival_explanation: str
    falsifier: str
    snapshot_ids: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        for name in (
            "signal_id",
            "source",
            "strength_rationale",
            "shared_factor",
            "falsifier",
        ):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} cannot be empty")
        _require_timestamp(self.observed_at, "observed_at")
        if any(not item.strip() for item in self.pathway_ids):
            raise ValueError("pathway_ids cannot contain empty values")
        if any(not item.strip() for item in self.snapshot_ids):
            raise ValueError("snapshot_ids cannot contain empty values")
        if self.direction in {SignalDirection.RAISES, SignalDirection.LOWERS} and not (
            self.rival_explanation.strip()
        ):
            raise ValueError("directional signals require a rival_explanation")


@dataclass(frozen=True)
class Indicator:
    description: str
    trigger_note: str
    check_source: str

    def __post_init__(self) -> None:
        for name in ("description", "trigger_note", "check_source"):
            if not str(getattr(self, name)).strip():
                raise ValueError(f"{name} cannot be empty")


@dataclass(frozen=True)
class ScenarioPathway:
    pathway_id: str
    description: str
    parent_id: str | None
    indicators: tuple[Indicator, ...]
    falsifiers: tuple[str, ...]
    analyst_interval: tuple[float, float] | None = None
    interval_assumptions: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if not self.pathway_id.strip() or not self.description.strip():
            raise ValueError("pathway_id and description cannot be empty")
        if self.parent_id is not None and not self.parent_id.strip():
            raise ValueError("parent_id cannot be blank")
        if self.parent_id == self.pathway_id:
            raise ValueError("a pathway cannot be its own parent")
        if not self.indicators:
            raise ValueError("scenario pathway requires at least one indicator")
        if not self.falsifiers or any(not item.strip() for item in self.falsifiers):
            raise ValueError("scenario pathway requires non-empty falsifiers")
        if self.analyst_interval is not None:
            lower, upper = self.analyst_interval
            if not 0.0 <= lower < upper <= 1.0:
                raise ValueError("pathway interval must have positive width within [0, 1]")
            if not self.interval_assumptions:
                raise ValueError("pathway interval requires interval_assumptions")
        elif self.interval_assumptions:
            raise ValueError("interval_assumptions require an analyst_interval")


@dataclass(frozen=True)
class MacroForecastReport:
    target: ForecastTarget
    adopted_scope: TargetScope
    estimate: AnalystEstimate
    permit: AnalystPermit
    pathways: tuple[ScenarioPathway, ...]
    signals: tuple[EvidenceSignal, ...]
    coverage_note: str
    revision_note: str
    uncertainty_sources: tuple[str, ...]
    market_quote_comparison: str | None = None
    scope_judgments: tuple[ScopeJudgment, ...] = ()

    def __post_init__(self) -> None:
        self.target.definition_for(self.adopted_scope)
        if self.estimate.target_identifier != self.target.target_id:
            raise ValueError("estimate target does not match report target")
        if not self.pathways:
            raise ValueError("macro report requires scenario pathways")
        pathway_ids = {item.pathway_id for item in self.pathways}
        if len(pathway_ids) != len(self.pathways):
            raise ValueError("pathway IDs must be unique")
        for pathway in self.pathways:
            if pathway.parent_id is not None and pathway.parent_id not in pathway_ids:
                raise ValueError("pathway parent_id must identify another report pathway")
        signal_ids = {item.signal_id for item in self.signals}
        if len(signal_ids) != len(self.signals):
            raise ValueError("signal IDs must be unique")
        for signal in self.signals:
            if any(pathway_id not in pathway_ids for pathway_id in signal.pathway_ids):
                raise ValueError("signal pathway_ids must identify report pathways")
        if not self.coverage_note.strip():
            raise ValueError("coverage_note must disclose whether pathways are MECE")
        if not self.revision_note.strip():
            raise ValueError("revision_note cannot be empty")
        if not self.uncertainty_sources:
            raise ValueError("uncertainty_sources cannot be empty")
        ranges: dict[TargetScope, tuple[float, float]] = {
            self.adopted_scope: (
                self.estimate.plausible_lower,
                self.estimate.plausible_upper,
            )
        }
        for judgment in self.scope_judgments:
            self.target.definition_for(judgment.scope)
            if judgment.scope in ranges:
                raise ValueError("each target scope may have only one estimate object")
            ranges[judgment.scope] = judgment.plausible_range
        if TargetScope.BASE not in ranges:
            raise ValueError("macro report requires a numeric BASE estimate object")
        validate_scope_monotonicity(ranges)

    @property
    def scope_ranges(self) -> Mapping[TargetScope, tuple[float, float]]:
        ranges = {
            self.adopted_scope: (
                self.estimate.plausible_lower,
                self.estimate.plausible_upper,
            )
        }
        ranges.update({item.scope: item.plausible_range for item in self.scope_judgments})
        return ranges

    @property
    def base_range(self) -> tuple[float, float]:
        return self.scope_ranges[TargetScope.BASE]


def validate_scope_monotonicity(
    scope_ranges: Mapping[TargetScope, tuple[float, float]],
) -> None:
    """Enforce P(broad) >= P(base) >= P(narrow) on both interval bounds."""

    ordered = (TargetScope.BROAD, TargetScope.BASE, TargetScope.NARROW)
    for scope, value in scope_ranges.items():
        if scope not in ordered:
            raise ValueError(f"unsupported target scope: {scope}")
        if len(value) != 2 or not 0.0 <= value[0] < value[1] <= 1.0:
            raise ValueError(f"invalid probability range for {scope.value}")
    for superset, subset in zip(ordered, ordered[1:]):
        if superset not in scope_ranges or subset not in scope_ranges:
            continue
        outer = scope_ranges[superset]
        inner = scope_ranges[subset]
        if outer[0] < inner[0] or outer[1] < inner[1]:
            raise ValueError(
                f"scope monotonicity requires {superset.value} bounds >= "
                f"{subset.value} bounds"
            )


_NAKED_PROBABILITY_RANGE = re.compile(
    r"(?<![\d.])(?:100|\d{1,2})(?:\.\d+)?\s*(?:%|％)?\s*"
    r"(?:-|–|—|~|～|至|到)\s*(?:100|\d{1,2})(?:\.\d+)?\s*(?:%|％)"
)
_HAN_SCRIPT = re.compile(r"[\u3400-\u9fff]")


def sanitize_probability_ranges(value: str, *, locale: str = "zh-CN") -> str:
    """Remove prose probability ranges; renderers take numeric ranges only from objects."""

    replacement = (
        "[range disclosed by estimate object]"
        if locale == "en" else "[区间见估计对象]"
    )
    return _NAKED_PROBABILITY_RANGE.sub(replacement, value)


def _resolve_output_locale(report: MacroForecastReport, locale: str) -> str:
    normalized = locale.strip().lower().replace("_", "-")
    if normalized == "auto":
        return "zh-CN" if _HAN_SCRIPT.search(report.target.question) else "en"
    if normalized in {"zh", "zh-cn", "zh-hans"}:
        return "zh-CN"
    if normalized in {"en", "en-us", "en-gb"}:
        return "en"
    raise ValueError("locale must be one of: auto, zh-CN, en")


def _percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def _render_macro_report_zh(report: MacroForecastReport) -> str:
    """Render the Chinese forecast report without contract execution details."""

    definitions = "\n".join(
        f"- {item.scope.value}: {sanitize_probability_ranges(item.definition)}；"
        f"地区：{sanitize_probability_ranges(item.geography)}；"
        f"事件类型：{sanitize_probability_ranges(item.event_type)}；"
        f"判定阈值：{sanitize_probability_ranges(item.threshold)}；"
        f"发生规则：{sanitize_probability_ranges(item.occurrence_rule)}；"
        f"裁定依据：{sanitize_probability_ranges(item.resolution_basis)}"
        + (
            f"；不计入：{sanitize_probability_ranges('、'.join(item.near_misses))}"
            if item.near_misses else ""
        )
        for item in report.target.definitions
    )
    center = (
        f"，中心情景 {_percent(report.estimate.central_probability)}"
        if report.estimate.central_probability is not None
        else ""
    )
    pathways = "\n".join(
        f"- [{item.pathway_id}] {sanitize_probability_ranges(item.description)}；监测："
        + "；".join(
            f"{sanitize_probability_ranges(indicator.description)}（触发："
            f"{sanitize_probability_ranges(indicator.trigger_note)}；来源："
            f"{sanitize_probability_ranges(indicator.check_source)}）"
            for indicator in item.indicators
        )
        + f"；证伪：{sanitize_probability_ranges('；'.join(item.falsifiers))}"
        + (
            f"；单路径分析师区间 {_percent(item.analyst_interval[0])}–"
            f"{_percent(item.analyst_interval[1])}（不得合成为总概率）"
            if item.analyst_interval is not None
            else ""
        )
        for item in report.pathways
    )
    factors = sorted({item.shared_factor.strip().lower() for item in report.signals})
    signals = "\n".join(
        f"- [{item.signal_id}] {item.channel.value} / {item.direction.value} / "
        f"{item.strength.value}：{sanitize_probability_ranges(item.strength_rationale)}；"
        f"来源：{sanitize_probability_ranges(item.source)}；对立解释："
        f"{sanitize_probability_ranges(item.rival_explanation or '不适用')}；证伪："
        f"{sanitize_probability_ranges(item.falsifier)}"
        for item in report.signals
    ) or "- 没有取得可用信号。"
    triggers = "\n".join(
        f"- {sanitize_probability_ranges(indicator.description)}："
        f"{sanitize_probability_ranges(indicator.trigger_note)}（"
        f"{sanitize_probability_ranges(indicator.check_source)}）"
        for pathway in report.pathways
        for indicator in pathway.indicators
    )
    supplementary_ranges = "\n".join(
        f"- {item.scope.value}: {_percent(item.plausible_lower)}–"
        f"{_percent(item.plausible_upper)}；假设："
        f"{sanitize_probability_ranges('；'.join(item.assumptions))}；与基准关系："
        f"{sanitize_probability_ranges(item.relationship_to_base)}"
        for item in report.scope_judgments
    )
    sections = [
        "## 1. 目标口径\n"
        f"原始问题：{sanitize_probability_ranges(report.target.question)}\n\n"
        f"观察期：{report.target.horizon_start} → {report.target.horizon_end}\n\n"
        f"{definitions}\n\n"
        f"本次采用：{report.adopted_scope.value}。",
        "## 2. 基准区间\n"
        f"{_percent(report.estimate.plausible_lower)}–"
        f"{_percent(report.estimate.plausible_upper)}{center}；"
        f"许可：{report.permit.level.value}。"
        + (f"\n\n其他口径对象：\n{supplementary_ranges}" if supplementary_ranges else ""),
        "## 3. 情景路径与指标\n"
        f"{sanitize_probability_ranges(report.coverage_note)}\n\n{pathways}",
        "## 4. 证据清单\n"
        f"{signals}\n\n去重后因子族（{len(factors)}）："
        f"{', '.join(factors) if factors else '无'}。",
        f"## 5. 与上次预测相比\n"
        f"{sanitize_probability_ranges(report.revision_note)}",
        f"## 6. 改判触发条件\n{triggers}",
        "## 7. 不确定性主要来源\n"
        + "\n".join(
            f"- {sanitize_probability_ranges(item)}" for item in report.uncertainty_sources
        ),
    ]
    if report.market_quote_comparison is not None:
        sections.append(
            "## 8. 市场报价对照\n"
            f"{sanitize_probability_ranges(report.market_quote_comparison)}\n\n"
            "这里只比较报价与分析师区间；盘口、费用和收益属于合约审计模式。"
        )
    return "\n\n".join(sections) + "\n"


def _render_macro_report_en(report: MacroForecastReport) -> str:
    """Render the English forecast report without contract execution details."""

    def clean(value: str) -> str:
        return sanitize_probability_ranges(value, locale="en")
    definitions = "\n".join(
        f"- {item.scope.value}: {clean(item.definition)}; "
        f"geography: {clean(item.geography)}; "
        f"event type: {clean(item.event_type)}; "
        f"threshold: {clean(item.threshold)}; "
        f"occurrence rule: {clean(item.occurrence_rule)}; "
        f"resolution basis: {clean(item.resolution_basis)}"
        + (
            f"; excluded: {clean(', '.join(item.near_misses))}"
            if item.near_misses else ""
        )
        for item in report.target.definitions
    )
    center = (
        f", central scenario {_percent(report.estimate.central_probability)}"
        if report.estimate.central_probability is not None
        else ""
    )
    pathways = "\n".join(
        f"- [{item.pathway_id}] {clean(item.description)}; watch: "
        + "; ".join(
            f"{clean(indicator.description)} (trigger: {clean(indicator.trigger_note)}; "
            f"source: {clean(indicator.check_source)})"
            for indicator in item.indicators
        )
        + f"; falsifier: {clean('; '.join(item.falsifiers))}"
        + (
            f"; single-path analyst interval {_percent(item.analyst_interval[0])}–"
            f"{_percent(item.analyst_interval[1])} (must not be combined into the total probability)"
            if item.analyst_interval is not None
            else ""
        )
        for item in report.pathways
    )
    factors = sorted({item.shared_factor.strip().lower() for item in report.signals})
    signals = "\n".join(
        f"- [{item.signal_id}] {item.channel.value} / {item.direction.value} / "
        f"{item.strength.value}: {clean(item.strength_rationale)}; "
        f"source: {clean(item.source)}; rival explanation: "
        f"{clean(item.rival_explanation or 'Not applicable')}; falsifier: "
        f"{clean(item.falsifier)}"
        for item in report.signals
    ) or "- No usable signals were obtained."
    triggers = "\n".join(
        f"- {clean(indicator.description)}: {clean(indicator.trigger_note)} "
        f"({clean(indicator.check_source)})"
        for pathway in report.pathways
        for indicator in pathway.indicators
    )
    supplementary_ranges = "\n".join(
        f"- {item.scope.value}: {_percent(item.plausible_lower)}–"
        f"{_percent(item.plausible_upper)}; assumptions: "
        f"{clean('; '.join(item.assumptions))}; relationship to base: "
        f"{clean(item.relationship_to_base)}"
        for item in report.scope_judgments
    )
    sections = [
        "## 1. Target definition\n"
        f"Original question: {clean(report.target.question)}\n\n"
        f"Observation period: {report.target.horizon_start} → {report.target.horizon_end}\n\n"
        f"{definitions}\n\n"
        f"Adopted scope: {report.adopted_scope.value}.",
        "## 2. Base interval\n"
        f"{_percent(report.estimate.plausible_lower)}–"
        f"{_percent(report.estimate.plausible_upper)}{center}; "
        f"permit: {report.permit.level.value}."
        + (
            f"\n\nOther scope objects:\n{supplementary_ranges}"
            if supplementary_ranges else ""
        ),
        "## 3. Scenario pathways and indicators\n"
        f"{clean(report.coverage_note)}\n\n{pathways}",
        "## 4. Evidence ledger\n"
        f"{signals}\n\nDeduplicated factor families ({len(factors)}): "
        f"{', '.join(factors) if factors else 'none'}.",
        "## 5. Change since the previous forecast\n"
        f"{clean(report.revision_note)}",
        f"## 6. Revision triggers\n{triggers}",
        "## 7. Main sources of uncertainty\n"
        + "\n".join(f"- {clean(item)}" for item in report.uncertainty_sources),
    ]
    if report.market_quote_comparison is not None:
        sections.append(
            "## 8. Market quote comparison\n"
            f"{clean(report.market_quote_comparison)}\n\n"
            "This section only compares the quote with the analyst interval; order books, fees, "
            "and returns belong to contract-audit mode."
        )
    return "\n\n".join(sections) + "\n"


def render_macro_report(report: MacroForecastReport, *, locale: str = "auto") -> str:
    """Render a language-matched forecast report without execution details."""

    resolved = _resolve_output_locale(report, locale)
    if resolved == "en":
        return _render_macro_report_en(report)
    return _render_macro_report_zh(report)


__all__ = [
    "EvidenceChannel",
    "EvidenceSignal",
    "Indicator",
    "MacroForecastReport",
    "ScenarioPathway",
    "SignalDirection",
    "SignalStrength",
    "render_macro_report",
    "sanitize_probability_ranges",
    "validate_scope_monotonicity",
]
