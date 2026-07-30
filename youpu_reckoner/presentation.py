"""Zero-dependency HTML, SVG, and file rendering for macro forecast reports."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
from string import Template
import sys
import textwrap
import webbrowser

from .estimate import AnalystPermitLevel
from .signals import (
    MacroForecastReport,
    SignalDirection,
    SignalStrength,
    sanitize_probability_ranges,
)
from .targets import TargetScope


RISK_PHRASE_BANDS: tuple[tuple[float, str], ...] = (
    (0.01, "极低概率"),
    (0.10, "低概率，但不可忽略"),
    (0.33, "明显存在可能"),
    (0.66, "胜负未分"),
    (0.90, "很可能发生"),
    (1.00, "极可能发生"),
)

RISK_PHRASE_BANDS_EN: tuple[tuple[float, str], ...] = (
    (0.01, "Extremely unlikely"),
    (0.10, "Unlikely, but not negligible"),
    (0.33, "A meaningful possibility"),
    (0.66, "Roughly even odds"),
    (0.90, "Likely"),
    (1.00, "Extremely likely"),
)

_BAND_FLOORS = (0.0, 0.01, 0.10, 0.33, 0.66, 0.90)
_URL_SCHEME = re.compile(r"https?://", re.IGNORECASE)
_HAN_SCRIPT = re.compile(r"[\u3400-\u9fff]")
SKILL_BRAND = "有谱 Reckoner"
SKILL_TAGLINE = "有依据的判断，白纸黑字的验证（Forecast on the record）"
SKILL_BRAND_EN = "Youpu Reckoner"
SKILL_TAGLINE_EN = "Evidence-backed judgments, forecasts on the record"
SHARE_CARD_DISCLAIMER = (
    "本图为结构化研判输出，不代表本 Skill 及其开发者的个人观点；"
    "不构成投资或决策建议。"
)
SHARE_CARD_DISCLAIMER_EN = (
    "This image is a structured forecast output, not the personal view of the Skill "
    "or its developers; it is not investment or decision advice."
)


def _normalize_locale(locale: str) -> str:
    normalized = locale.strip().lower().replace("_", "-")
    if normalized in {"zh", "zh-cn", "zh-hans"}:
        return "zh-CN"
    if normalized in {"en", "en-us", "en-gb"}:
        return "en"
    raise ValueError("locale must be one of: zh-CN, en")


def _is_english(locale: str) -> bool:
    return _normalize_locale(locale) == "en"


def _resolve_report_locale(report: MacroForecastReport, locale: str) -> str:
    normalized = locale.strip().lower().replace("_", "-")
    if normalized == "auto":
        return "zh-CN" if _HAN_SCRIPT.search(report.target.question) else "en"
    return _normalize_locale(locale)


def _brand_copy(locale: str) -> tuple[str, str]:
    if _is_english(locale):
        return SKILL_BRAND_EN, SKILL_TAGLINE_EN
    return SKILL_BRAND, SKILL_TAGLINE


@dataclass(frozen=True)
class IconArrayCounts:
    solid: int
    halftone: int
    quiet: int
    quarter: int = 0
    below_one_unit: bool = False
    worlds: int = 100

    def __post_init__(self) -> None:
        if self.worlds <= 0:
            raise ValueError("icon array worlds must be positive")
        values = (self.solid, self.halftone, self.quiet, self.quarter)
        if any(value < 0 for value in values):
            raise ValueError("icon counts cannot be negative")
        if sum(values) != self.worlds:
            raise ValueError("icon array must contain exactly worlds positions")

    @property
    def below_one_in_hundred(self) -> bool:
        """Compatibility name for the canonical 100-world presentation."""

        return self.worlds == 100 and self.below_one_unit


def _round_worlds(value: float, worlds: int) -> int:
    return min(worlds, max(0, int(value * worlds + 0.5)))


def icon_array_counts(lower: float, upper: float, *, worlds: int = 100) -> IconArrayCounts:
    if not 0.0 <= lower < upper <= 1.0:
        raise ValueError("icon array range must have positive width within [0, 1]")
    if worlds <= 0:
        raise ValueError("worlds must be positive")
    solid = _round_worlds(lower, worlds)
    upper_count = _round_worlds(upper, worlds)
    if solid == 0 and upper_count == 0:
        return IconArrayCounts(
            solid=0,
            halftone=0,
            quarter=1,
            quiet=worlds - 1,
            below_one_unit=True,
            worlds=worlds,
        )
    halftone = max(0, upper_count - solid)
    return IconArrayCounts(
        solid=solid,
        halftone=halftone,
        quiet=worlds - solid - halftone,
        worlds=worlds,
    )


def _risk_band_index(value: float) -> int:
    if not 0.0 <= value <= 1.0:
        raise ValueError("probability must be within [0, 1]")
    for index, (ceiling, _) in enumerate(RISK_PHRASE_BANDS):
        if index == 0 and value < ceiling:
            return index
        if index > 0 and value <= ceiling:
            return index
    return len(RISK_PHRASE_BANDS) - 1


def risk_phrase(lower: float, upper: float, *, locale: str = "zh-CN") -> str:
    """Map a base interval to the checked-in phrase dictionary."""

    if not 0.0 <= lower < upper <= 1.0:
        raise ValueError("risk phrase range must have positive width within [0, 1]")
    english = _is_english(locale)
    bands = RISK_PHRASE_BANDS_EN if english else RISK_PHRASE_BANDS
    lower_band = _risk_band_index(lower)
    upper_band = _risk_band_index(upper)
    phrase = bands[upper_band][1]
    if lower_band == upper_band:
        return phrase
    floor = _BAND_FLOORS[upper_band]
    portion_above = max(0.0, upper - floor)
    portion_below = max(0.0, floor - lower)
    if english:
        suffix = "higher side" if portion_above > portion_below else "lower side"
    else:
        suffix = "偏高" if portion_above > portion_below else "偏低"
    return f"{phrase} · {suffix}"


def _percent(value: float) -> str:
    return f"{value * 100:.1f}%"


def _compact_percent(value: float) -> str:
    number = value * 100
    return f"{number:.0f}" if abs(number - round(number)) < 1e-9 else f"{number:.1f}"


def _offline_text(value: str) -> str:
    return _URL_SCHEME.sub("", sanitize_probability_ranges(value))


def _safe(value: str) -> str:
    return escape(_offline_text(value), quote=True)


def _truncate(value: str, limit: int) -> str:
    clean = " ".join(_offline_text(value).split())
    return clean if len(clean) <= limit else clean[: max(1, limit - 1)].rstrip() + "…"


def _horizon_label(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    start = datetime.fromisoformat(report.target.horizon_start.replace("Z", "+00:00"))
    end = datetime.fromisoformat(report.target.horizon_end.replace("Z", "+00:00"))
    days = max(1, round((end - start).total_seconds() / 86_400))
    if _is_english(locale):
        if 80 <= days <= 100:
            return "Next three months"
        if 170 <= days <= 195:
            return "Next six months"
        if 350 <= days <= 380:
            return "Next twelve months"
        if 710 <= days <= 750:
            return "Next two years"
        return f"Next {days} days"
    if 80 <= days <= 100:
        return "未来三个月"
    if 170 <= days <= 195:
        return "未来六个月"
    if 350 <= days <= 380:
        return "未来十二个月"
    if 710 <= days <= 750:
        return "未来两年"
    return f"未来{days}天"


def _observation_period_label(report: MacroForecastReport) -> str:
    start = datetime.fromisoformat(report.target.horizon_start.replace("Z", "+00:00"))
    end = datetime.fromisoformat(report.target.horizon_end.replace("Z", "+00:00"))
    return f"{start:%Y.%m.%d}—{end:%Y.%m.%d}"


def _subject_label(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    """Shorten the question for the card eyebrow without inventing wording."""

    subject = report.target.question.strip().rstrip("？?。")
    for prefix in ("未来六个月", "未来6个月"):
        if subject.startswith(prefix):
            subject = subject[len(prefix):].lstrip("，,：: ·")
            break
    for suffix in ("的风险", "的可能性", "风险", "可能性"):
        if subject.endswith(suffix):
            subject = subject[:-len(suffix)].rstrip("，,：: ·")
            break
    if _is_english(locale):
        subject = re.sub(r"^(will|could|can)\s+", "", subject, flags=re.IGNORECASE)
        subject = re.sub(
            r"\s+(within|in)\s+the\s+next\s+(two\s+years|\d+\s+(?:days?|months?|years?))$",
            "",
            subject,
            flags=re.IGNORECASE,
        )
        return _truncate(subject or report.target.question, 68)
    return _truncate(subject or report.target.question, 38)


def report_fingerprint(report: MacroForecastReport) -> str:
    base_definition = report.target.base_definition
    payload = {
        "target_id": report.target.target_id,
        "target_version": report.target.version,
        "horizon_start": report.target.horizon_start,
        "horizon_end": report.target.horizon_end,
        "base_definition": {
            "definition": base_definition.definition,
            "geography": base_definition.geography,
            "event_type": base_definition.event_type,
            "threshold": base_definition.threshold,
            "occurrence_rule": base_definition.occurrence_rule,
            "resolution_basis": base_definition.resolution_basis,
        },
        "base_range": report.base_range,
        "permit": report.permit.level.value,
        "as_of": report.estimate.as_of,
        "signals": sorted(item.signal_id for item in report.signals),
        "pathways": sorted(item.pathway_id for item in report.pathways),
    }
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return sha256(canonical.encode("utf-8")).hexdigest()


def _top_triggers(
    report: MacroForecastReport,
    limit: int = 3,
    *,
    locale: str = "zh-CN",
) -> tuple[str, ...]:
    separator = ": " if _is_english(locale) else "："
    values: list[str] = []
    for pathway in report.pathways:
        for indicator in pathway.indicators:
            value = f"{indicator.description}{separator}{indicator.trigger_note}"
            if value not in values:
                values.append(value)
            if len(values) == limit:
                return tuple(values)
    return tuple(values)


def _icon_states(counts: IconArrayCounts) -> tuple[str, ...]:
    return (
        ("solid",) * counts.solid
        + ("halftone",) * counts.halftone
        + ("quarter",) * counts.quarter
        + ("quiet",) * counts.quiet
    )


def _wrap_card_title(
    value: str,
    *,
    line_limit: int = 2,
    chars_per_line: int = 15,
    locale: str = "zh-CN",
) -> tuple[str, ...]:
    clean = " ".join(_offline_text(value).split())
    if not clean:
        return ("Untitled forecast" if _is_english(locale) else "未命名目标",)
    if _is_english(locale):
        wrapped = textwrap.wrap(
            clean,
            width=chars_per_line,
            break_long_words=False,
            break_on_hyphens=False,
        )
        if not wrapped:
            return ("Untitled forecast",)
        lines = wrapped[:line_limit]
        if len(wrapped) > line_limit:
            lines[-1] = lines[-1].rstrip(" .") + "…"
        return tuple(lines)
    lines: list[str] = []
    remaining = clean
    while remaining and len(lines) < line_limit:
        if len(remaining) <= chars_per_line:
            lines.append(remaining)
            remaining = ""
        else:
            lines.append(remaining[:chars_per_line])
            remaining = remaining[chars_per_line:]
    if remaining:
        lines[-1] = lines[-1][:-1].rstrip() + "…"
    return tuple(lines)


def _wrap_card_detail(
    value: str,
    *,
    chars_per_line: int = 43,
    locale: str = "zh-CN",
) -> tuple[str, ...]:
    """Wrap complete criterion text without the ellipsis used for decorative titles."""

    clean = " ".join(_offline_text(value).split())
    if not clean:
        raise ValueError("share-card detail cannot be empty")
    if _is_english(locale):
        return tuple(textwrap.wrap(
            clean,
            width=chars_per_line,
            break_long_words=False,
            break_on_hyphens=False,
        ))
    return tuple(
        clean[index:index + chars_per_line]
        for index in range(0, len(clean), chars_per_line)
    )


def make_share_card(report: MacroForecastReport, *, locale: str = "auto") -> str:
    """Return a 1080x1440 SVG containing the complete, honest share card."""

    locale = _resolve_report_locale(report, locale)
    english = locale == "en"
    brand, tagline = _brand_copy(locale)
    lower, upper = report.base_range
    worlds = 100
    counts = icon_array_counts(lower, upper, worlds=worlds)
    phrase = risk_phrase(lower, upper, locale=locale)
    lower_count = _round_worlds(lower, worlds)
    upper_count = _round_worlds(upper, worlds)
    if english:
        if counts.below_one_unit:
            reading = "Of 100 comparable observation windows, fewer than 1 crosses the threshold · below 1/100"
        elif lower_count == upper_count:
            reading = f"Of 100 comparable observation windows, about {lower_count} cross the threshold"
        else:
            reading = (
                f"Of 100 comparable observation windows, about {lower_count}–{upper_count} cross the threshold"
                f" · about {worlds - upper_count} do not"
            )
    elif counts.below_one_unit:
        reading = "100 个平行的观察期里，不足 1 个会越过门槛 · 不足 1/100"
    elif lower_count == upper_count:
        reading = f"100 个平行的观察期里，约 {lower_count} 个会越过门槛"
    else:
        reading = (
            f"100 个平行的观察期里，约 {lower_count}–{upper_count} 个会越过门槛"
            f" · 其余约 {worlds - upper_count} 个不会"
        )
    circles: list[str] = []
    colors = {
        "solid": ("#B64A35", "1"),
        "halftone": ("#B64A35", "0.40"),
        "quarter": ("#B64A35", "0.25"),
        "quiet": ("#DDD9D1", "1"),
    }
    for index, state in enumerate(_icon_states(counts)):
        row, column = divmod(index, 10)
        x = 157 + column * 85
        y = 780 + row * 33
        color, opacity = colors[state]
        circles.append(
            f'<circle class="icon-{state}" cx="{x}" cy="{y}" r="13" '
            f'fill="{color}" opacity="{opacity}" />'
        )
    title = _subject_label(report, locale=locale)
    title_lines = _wrap_card_title(
        title,
        chars_per_line=29 if english else 15,
        locale=locale,
    )
    title_svg = "\n".join(
        f'<text x="112" y="{206 + index * 68}" font-family="Georgia, Songti SC, serif" '
        f'font-size="{46 if english else 54}" font-weight="600" fill="#1F1E1B">{_safe(line)}</text>'
        for index, line in enumerate(title_lines)
    )
    eyebrow = _horizon_label(report, locale=locale)
    observation_period = _observation_period_label(report)
    criterion = report.target.base_definition.card_criterion
    criterion_label = "Event criterion | " if english else "事件口径｜"
    criterion_lines = _wrap_card_detail(
        f"{criterion_label}{criterion}",
        chars_per_line=76 if english else 43,
        locale=locale,
    )
    if len(criterion_lines) > 3:
        raise ValueError("share-card event criterion must fit within three complete lines")
    criterion_svg = "\n".join(
        f'<text x="112" y="{456 + index * 27}" '
        f'font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" '
        f'font-size="17" fill="#5F5C55">{_safe(line)}</text>'
        for index, line in enumerate(criterion_lines)
    )
    if english:
        permit_note = (
            "Out-of-sample calibrated"
            if report.permit.level is AnalystPermitLevel.PERMITTED_CALIBRATED
            else "Analyst judgment · uncalibrated"
        )
    else:
        permit_note = (
            "已通过样本外校准"
            if report.permit.level is AnalystPermitLevel.PERMITTED_CALIBRATED
            else "分析师判断 · 未经校准"
        )
    badge = f"△ {permit_note} · {report.permit.level.value}"
    fingerprint = report_fingerprint(report)[:10]
    phrase_width = min(740, 56 + (15 if english else 27) * len(phrase))
    phrase_center = 112 + phrase_width / 2
    band_x = 112 + 856 * lower
    band_width = max(2.0, 856 * (upper - lower))
    range_label = f"{_compact_percent(lower)}–{_compact_percent(upper)}%"
    tick_marks = "".join(
        f'<line x1="{112 + 856 * fraction}" y1="692" x2="{112 + 856 * fraction}" '
        f'y2="706" stroke="#C9C4B8" stroke-width="2" />'
        for fraction in (0.0, 0.25, 0.5, 0.75, 1.0)
    )
    observation_prefix = "Observation period | " if english else "观察期｜"
    range_heading = "Base scope · probability range" if english else "基准口径 · 概率区间"
    icon_label = "100-world probability icon array" if english else "百世界风险点阵"
    disclaimer = SHARE_CARD_DISCLAIMER_EN if english else SHARE_CARD_DISCLAIMER
    card_description = (
        f"Observation period {observation_period}; event criterion {criterion}; base range "
        f"{_percent(lower)} to {_percent(upper)}, {permit_note}. {disclaimer}"
        if english else
        f"观察期 {observation_period}；事件口径 {criterion}；基准区间 "
        f"{_percent(lower)} 至 {_percent(upper)}，{permit_note}。{disclaimer}"
    )
    reading_lines = _wrap_card_detail(
        reading,
        chars_per_line=76 if english else 43,
        locale=locale,
    )
    reading_svg = "\n".join(
        f'<text x="112" y="{1110 + index * 34}" font-family="Georgia, Songti SC, serif" '
        f'font-size="{24 if english else 29}" fill="#292825">{_safe(line)}</text>'
        for index, line in enumerate(reading_lines)
    )
    disclaimer_lines = _wrap_card_detail(
        disclaimer,
        chars_per_line=112 if english else 57,
        locale=locale,
    )
    disclaimer_svg = "\n".join(
        f'<text x="116" y="{1327 + index * 20}" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" '
        f'font-size="{13 if english else 15}" fill="#77736B">{_safe(line)}</text>'
        for index, line in enumerate(disclaimer_lines)
    )
    title_separator = ": " if english else "："
    return f'''<svg id="share-card" xmlns="http://www.w3.org/2000/svg" width="1080" height="1440" viewBox="0 0 1080 1440" role="img" aria-labelledby="card-title card-desc">
  <title id="card-title">{_safe(title)}{title_separator}{_safe(phrase)}</title>
  <desc id="card-desc">{_safe(card_description)}</desc>
  <rect width="1080" height="1440" fill="#F1EEE7" />
  <rect x="40" y="40" width="1000" height="1360" rx="28" fill="#FCFBF7" />
  <text x="112" y="112" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="24" letter-spacing="2" fill="#69665F">{_safe(eyebrow)}</text>
  <text x="968" y="94" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="21" font-weight="650" letter-spacing="0.8" fill="#45433E">{_safe(brand)}</text>
  <text x="968" y="123" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="13" fill="#8A867C">{_safe(tagline)}</text>
  {title_svg}
  <rect x="112" y="320" width="{phrase_width}" height="58" rx="29" fill="#F6E4DE" />
  <text x="{phrase_center}" y="358" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="26" font-weight="600" fill="#B64A35">{_safe(phrase)}</text>
  <text x="112" y="418" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="19" font-weight="600" fill="#4F4C46">{observation_prefix}{_safe(observation_period)}</text>
  {criterion_svg}
  <text x="112" y="558" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="22" letter-spacing="1" fill="#77736B">{range_heading}</text>
  <text x="112" y="642" font-family="Georgia, Songti SC, serif" font-size="88" font-weight="600" fill="#1F1E1B">{escape(range_label, quote=True)}</text>
  <rect x="112" y="672" width="856" height="16" rx="8" fill="#E7E3DA" />
  <rect x="{band_x:.1f}" y="672" width="{band_width:.1f}" height="16" rx="8" fill="#B64A35" />
  {tick_marks}
  <text x="112" y="734" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="18" fill="#8A867C">0%</text>
  <text x="326" y="734" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="18" fill="#8A867C">25%</text>
  <text x="540" y="734" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="18" fill="#8A867C">50%</text>
  <text x="754" y="734" text-anchor="middle" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="18" fill="#8A867C">75%</text>
  <text x="968" y="734" text-anchor="end" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="18" fill="#8A867C">100%</text>
  <g aria-label="{icon_label}">
    {''.join(circles)}
  </g>
  {reading_svg}
  <rect x="92" y="1232" width="896" height="136" rx="25" fill="#EEEAE2" />
  <text x="116" y="1277" font-family="-apple-system, BlinkMacSystemFont, Segoe UI, sans-serif" font-size="17" fill="#514F49">{_safe(badge)}</text>
  <text x="962" y="1277" text-anchor="end" font-family="ui-monospace, SFMono-Regular, Menlo, monospace" font-size="17" fill="#77736B">{fingerprint}</text>
  <line x1="116" y1="1300" x2="964" y2="1300" stroke="#D8D3C9" stroke-width="1" />
  {disclaimer_svg}
</svg>'''


_SCOPE_NAMES = {
    TargetScope.BROAD: "宽口径",
    TargetScope.BASE: "基准口径",
    TargetScope.NARROW: "窄口径",
}

_SCOPE_NAMES_EN = {
    TargetScope.BROAD: "Broad scope",
    TargetScope.BASE: "Base scope",
    TargetScope.NARROW: "Narrow scope",
}

_DIRECTION_GLYPHS = {
    SignalDirection.RAISES: ("▲ 推高", "raise"),
    SignalDirection.LOWERS: ("▼ 拉低", "lower"),
    SignalDirection.AMBIGUOUS: ("◆ 混合", "ambig"),
    SignalDirection.CONTEXT_ONLY: ("◇ 背景", "ambig"),
}

_DIRECTION_GLYPHS_EN = {
    SignalDirection.RAISES: ("▲ Raises", "raise"),
    SignalDirection.LOWERS: ("▼ Lowers", "lower"),
    SignalDirection.AMBIGUOUS: ("◆ Mixed", "ambig"),
    SignalDirection.CONTEXT_ONLY: ("◇ Context", "ambig"),
}

_STRENGTH_DOTS = {
    SignalStrength.WEAK: "●○○",
    SignalStrength.MODERATE: "●●○",
    SignalStrength.STRONG: "●●●",
}


def _permit_line(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    level = report.permit.level
    if _is_english(locale):
        if level is AnalystPermitLevel.PERMITTED_CALIBRATED:
            return "✓ Out-of-sample calibrated (permitted_calibrated)"
        if level is AnalystPermitLevel.DENIED:
            return "✕ Analyst permit denied (denied)"
        return (
            "△ Structured analyst judgment · not out-of-sample calibrated "
            "(permitted_unvalidated) · not a statistical confidence interval"
        )
    if level is AnalystPermitLevel.PERMITTED_CALIBRATED:
        return "✓ 已通过样本外校准（permitted_calibrated）"
    if level is AnalystPermitLevel.DENIED:
        return "✕ 分析师许可被拒绝（denied）"
    return "△ 结构化分析师判断 · 未经样本外校准（permitted_unvalidated）· 非统计置信区间"


def _scope_instrument(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    """Nested-interval instrument for every disclosed scope, on one shared axis."""

    locale = _normalize_locale(locale)
    english = locale == "en"
    scope_names = _SCOPE_NAMES_EN if english else _SCOPE_NAMES
    ranges = report.scope_ranges
    rows = tuple(scope for scope in scope_names if scope in ranges)
    if not rows:
        return ""
    max_upper = max(ranges[scope][1] for scope in rows)
    if max_upper <= 0.20:
        axis_max, ticks = 0.20, (0.0, 0.05, 0.10, 0.15, 0.20)
    elif max_upper <= 0.50:
        axis_max, ticks = 0.50, (0.0, 0.10, 0.20, 0.30, 0.40, 0.50)
    else:
        axis_max, ticks = 1.0, (0.0, 0.25, 0.50, 0.75, 1.0)
    if english:
        axis_note = (
            f"Axis shown: 0–{axis_max * 100:.0f}% (full scale: 0–100%)"
            if axis_max < 1.0 else "Full scale: 0–100%"
        )
    else:
        axis_note = (
            f"刻度截取 0–{axis_max * 100:.0f}%（完整量程为 0–100%）"
            if axis_max < 1.0 else "完整量程 0–100%"
        )

    def px(value: float) -> float:
        return 90 + 680 * (value / axis_max)

    bottom = 56 + (len(rows) - 1) * 64 + 34
    grid = "".join(
        f'<line x1="{px(tick):.1f}" y1="20" x2="{px(tick):.1f}" y2="{bottom}" '
        f'stroke="#DEE3E0" stroke-width="1"/>'
        f'<text x="{px(tick):.1f}" y="{bottom + 20}" text-anchor="middle" '
        f'font-family="ui-monospace,Menlo,monospace" font-size="11" fill="#5C6368">'
        f'{tick * 100:.0f}%</text>'
        for tick in ticks
    )
    body: list[str] = []
    for index, scope in enumerate(rows):
        lower, upper = ranges[scope]
        center_y = 56 + index * 64
        adopted = scope is report.adopted_scope
        height = 28 if adopted else 20
        opacity = "0.62" if adopted else "0.28"
        stroke = "2.5" if adopted else "2"
        band_x, band_end = px(lower), px(upper)
        label_x, anchor = band_end + 10, "start"
        if band_end > 640:
            label_x, anchor = band_x - 10, "end"
        marker = ""
        if adopted and report.estimate.central_probability is not None:
            center = report.estimate.central_probability
            marker = (
                f'<line x1="{px(center):.1f}" y1="{center_y - 22}" x2="{px(center):.1f}" '
                f'y2="{center_y + 22}" stroke="#17191B" stroke-width="1.5" '
                f'stroke-dasharray="3 3"/>'
                f'<path d="M {px(center):.1f} {center_y - 30} l 5 6 l -5 6 l -5 -6 z" '
                f'fill="#17191B"/>'
                f'<text x="{px(center):.1f}" y="{center_y + 40}" text-anchor="middle" '
                f'font-family="ui-monospace,Menlo,monospace" font-size="11" fill="#5C6368">'
                f'{"Central scenario" if english else "中心情景"} ≈{center * 100:.0f}%</text>'
            )
        body.append(
            f'<text x="78" y="{center_y + 5}" text-anchor="end" font-size="13" '
            f'font-weight="{"600" if adopted else "400"}" fill="#17191B">'
            f'{scope_names[scope]}</text>'
            f'<rect x="{band_x:.1f}" y="{center_y - height / 2:.1f}" '
            f'width="{band_end - band_x:.1f}" height="{height}" fill="#1E4B5F" '
            f'opacity="{opacity}"/>'
            f'<line x1="{band_x:.1f}" y1="{center_y - height / 2 - 4:.1f}" '
            f'x2="{band_x:.1f}" y2="{center_y + height / 2 + 4:.1f}" stroke="#1E4B5F" '
            f'stroke-width="{stroke}" opacity="0.75"/>'
            f'<line x1="{band_end:.1f}" y1="{center_y - height / 2 - 4:.1f}" '
            f'x2="{band_end:.1f}" y2="{center_y + height / 2 + 4:.1f}" stroke="#1E4B5F" '
            f'stroke-width="{stroke}" opacity="0.75"/>'
            f'<text x="{label_x:.1f}" y="{center_y + 5}" text-anchor="{anchor}" '
            f'font-family="ui-monospace,Menlo,monospace" font-size="12" '
            f'font-weight="{"600" if adopted else "400"}" fill="#1E4B5F">'
            f'{_percent(lower)}–{_percent(upper)}</text>'
            f'{marker}'
        )
    svg = (
        f'<svg viewBox="0 0 800 {bottom + 40}" width="100%" role="img" '
        f'aria-label="{"Multi-scope judgment ranges" if english else "多口径判断区间"}">'
        f'{grid}{"".join(body)}</svg>'
    )
    title = "Multi-scope judgment ranges" if english else "多口径判断区间"
    foot = (
        "Each interval is disclosed separately. The scopes are nested "
        "(broad ⊇ base ⊇ narrow); monotonic ordering is a logical consistency rule, "
        "not a calculated result. <b>The interval is the judgment.</b>"
        if english else
        "各区间分别披露，口径为包含关系（宽 ⊇ 基准 ⊇ 窄），"
        "单调排列是逻辑一致性要求，不是计算结果。<b>区间本身才是判断。</b>"
    )
    return (
        f'<div class="instrument"><div class="cap"><span class="t">{title}</span>'
        f'<span class="axis-note">{axis_note}</span></div>{svg}'
        f'<div class="inst-foot">{foot}</div></div>'
    )


def _page_header(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    locale = _normalize_locale(locale)
    english = locale == "en"
    scope_names = _SCOPE_NAMES_EN if english else _SCOPE_NAMES
    brand, tagline = _brand_copy(locale)
    title = _truncate(report.target.question.rstrip("？?。"), 80)
    target = report.target
    lower, upper = report.base_range
    phrase = risk_phrase(lower, upper, locale=locale)
    range_label = escape(
        f"{_compact_percent(lower)}–{_compact_percent(upper)}%",
        quote=True,
    )
    watch_items = _top_triggers(report, 2, locale=locale)
    watch = "".join(f'<li>{_safe(item)}</li>' for item in watch_items)
    if not watch:
        watch = (
            "<li>No actionable revision indicators are available</li>"
            if english else "<li>暂无可操作的改判指标</li>"
        )
    base_definition = target.base_definition
    observation_period = _observation_period_label(report)
    archive_label = "FORECAST RECORD" if english else "研判档案 · FORECAST RECORD"
    range_note = (
        "Analyst judgment range for the base scope"
        if english else "基准口径的分析师判断区间"
    )
    if english:
        dek = (
            f'<b>Observation period:</b> {_safe(observation_period)}; '
            f'<b>Event criterion:</b> {_safe(base_definition.card_criterion)}. '
            "The interval is the judgment; the central scenario is not presented as a precise forecast. "
            "The card can be saved and shared independently; full definitions, evidence, and falsifiers follow below."
        )
        watch_label = "PRIORITY CHECKS"
        meta = (
            f'<span>Target <b>{_safe(target.target_id)} · {_safe(target.version)}</b></span>'
            f'<span>Window <b>{_safe(target.horizon_start[:10])} → {_safe(target.horizon_end[:10])}</b></span>'
            f'<span>As of <b>{_safe(report.estimate.as_of[:10])}</b></span>'
            f'<span>Adopted scope <b>{scope_names[report.adopted_scope]}</b></span>'
        )
    else:
        dek = (
            f'<b>观察期：</b>{_safe(observation_period)}；'
            f'<b>事件口径：</b>{_safe(base_definition.card_criterion)}。'
            f'区间本身才是判断，不把中心情景包装成精确预测。'
            f'配套卡片可独立保存和分享；完整口径、证据与证伪条件在下方档案中。'
        )
        watch_label = "优先观察"
        meta = (
            f'<span>目标 <b>{_safe(target.target_id)} · {_safe(target.version)}</b></span>'
            f'<span>窗口 <b>{_safe(target.horizon_start[:10])} → {_safe(target.horizon_end[:10])}</b></span>'
            f'<span>判断时点 <b>{_safe(report.estimate.as_of[:10])}</b></span>'
            f'<span>采用口径 <b>{scope_names[report.adopted_scope]}</b></span>'
        )
    return (
        f'<header class="hero-copy"><div class="eyebrow"><span>{archive_label}</span>'
        f'<span class="brand-lockup"><b>{_safe(brand)}</b>'
        f'<small>{_safe(tagline)}</small></span></div>'
        f'<h1>{_safe(title)}</h1>'
        f'<div class="hero-phrase">{_safe(phrase)}</div>'
        f'<div class="hero-range"><strong>{range_label}</strong>'
        f'<span>{range_note}</span></div>'
        f'<p class="hero-dek">{dek}</p>'
        f'<div class="hero-watch"><span>{watch_label}</span><ul>{watch}</ul></div>'
        f'<div class="meta">{meta}</div>'
        f'<div class="permit">{_safe(_permit_line(report, locale=locale))}</div></header>'
    )


def _targets_section(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    locale = _normalize_locale(locale)
    english = locale == "en"
    scope_names = _SCOPE_NAMES_EN if english else _SCOPE_NAMES
    ranges = report.scope_ranges
    judgments = {item.scope: item for item in report.scope_judgments}
    cards: list[str] = []
    for definition in report.target.definitions:
        range_html = ""
        if definition.scope in ranges:
            lower, upper = ranges[definition.scope]
            range_html = (
                f'<span class="range">{_safe(_percent(lower))}–'
                f'{_safe(_percent(upper))}</span>'
            )
        adopted = definition.scope is report.adopted_scope
        adopted_text = "ADOPTED" if english else "本报告采用"
        tag = f'<span class="tag-adopted">{adopted_text}</span>' if adopted else ""
        relation = ""
        judgment = judgments.get(definition.scope)
        if judgment is not None:
            if english:
                relation = (
                    f'<div class="ex">Assumptions: {_safe("; ".join(judgment.assumptions))}; '
                    f'relation to base: {_safe(judgment.relationship_to_base)}</div>'
                )
            else:
                relation = (
                    f'<div class="ex">假设：{_safe("；".join(judgment.assumptions))}；'
                    f'与基准关系：{_safe(judgment.relationship_to_base)}</div>'
                )
        near_misses = (
            ", ".join(definition.near_misses) or "None"
            if english else "、".join(definition.near_misses) or "无"
        )
        definition_details = (
            f'<div class="ex">Geography: {_safe(definition.geography)} · '
            f'Event type: {_safe(definition.event_type)} · '
            f'Threshold: {_safe(definition.threshold)} · '
            f'Occurrence rule: {_safe(definition.occurrence_rule)}</div>'
            f'<div class="ex">Resolution basis: {_safe(definition.resolution_basis)} · '
            f'Excluded: {_safe(near_misses)}</div>'
            if english else
            f'<div class="ex">地区：{_safe(definition.geography)} · '
            f'事件类型：{_safe(definition.event_type)} · '
            f'判定阈值：{_safe(definition.threshold)} · '
            f'发生规则：{_safe(definition.occurrence_rule)}</div>'
            f'<div class="ex">裁定依据：{_safe(definition.resolution_basis)} · '
            f'不计入：{_safe(near_misses)}</div>'
        )
        cards.append(
            f'<div class="scope{" adopted" if adopted else ""}"><div class="row1">'
            f'<span class="name">{scope_names[definition.scope]}{tag}</span>{range_html}'
            f'</div><p>{_safe(definition.definition)}</p>'
            f'{definition_details}{relation}</div>'
        )
    estimate = report.estimate
    rationale = estimate.rationale
    rationale_sections = (
        ("Inputs" if english else "输入", rationale.inputs),
        ("Transformations" if english else "转换", rationale.transformations),
        ("Judgment calls" if english else "判断调用", rationale.judgment_calls),
        ("Rival explanations" if english else "对立解释", rationale.rival_explanations),
        ("Falsifiers" if english else "证伪条件", rationale.falsifiers),
    )
    rationale_html = "".join(
        f'<h3>{_safe(label)}</h3><ul class="flat">'
        f'{"".join(f"<li>{_safe(item)}</li>" for item in items)}</ul>'
        for label, items in rationale_sections
    )
    reference = estimate.reference_class
    reference_uncertainty = ""
    if reference.uncertainty_lower is not None:
        reference_uncertainty = (
            f'; object interval {_safe(_percent(reference.uncertainty_lower))}–'
            f'{_safe(_percent(reference.uncertainty_upper))}'
            if english else
            f'；对象区间 {_safe(_percent(reference.uncertainty_lower))}–'
            f'{_safe(_percent(reference.uncertainty_upper))}'
        )
    permit_reasons = "".join(f'<li>{_safe(item)}</li>' for item in report.permit.reasons)
    if english:
        disclosure = (
            '<details class="disclosure"><summary>Analyst estimate disclosure '
            '(assumptions / sensitivity / reference class / rationale chain)</summary>'
            f'<h3>Assumptions</h3><ul class="flat">'
            f'{"".join(f"<li>{_safe(item)}</li>" for item in estimate.assumptions)}</ul>'
            f'<h3>Sensitivity</h3><ul class="flat">'
            f'{"".join(f"<li>{_safe(item)}</li>" for item in estimate.sensitivity)}</ul>'
            f'<h3>Reference class</h3><p>{_safe(reference.reference_class_id)}: '
            f'{reference.numerator}/{reference.denominator}; inclusion rule '
            f'{_safe(reference.inclusion_rule)}; period {_safe(reference.period_start)}–'
            f'{_safe(reference.period_end)}; applicability {_safe(reference.applicability)}'
            f'{reference_uncertainty}</p>'
            f'<h3>Provenance</h3><p>{_safe(estimate.provenance.kind.value)} · '
            f'{_safe(estimate.provenance.source)} · {_safe(estimate.provenance.version)}</p>'
            f'<h3>Permit reasons</h3><ul class="flat">{permit_reasons}</ul>'
            f'{rationale_html}</details>'
        )
    else:
        disclosure = (
            '<details class="disclosure"><summary>分析师估计披露（假设 / 敏感性 / 参考类 / 理由链）</summary>'
            f'<h3>假设</h3><ul class="flat">'
            f'{"".join(f"<li>{_safe(item)}</li>" for item in estimate.assumptions)}</ul>'
            f'<h3>敏感性</h3><ul class="flat">'
            f'{"".join(f"<li>{_safe(item)}</li>" for item in estimate.sensitivity)}</ul>'
            f'<h3>参考类</h3><p>{_safe(reference.reference_class_id)}：'
            f'{reference.numerator}/{reference.denominator}；纳入规则 '
            f'{_safe(reference.inclusion_rule)}；时期 {_safe(reference.period_start)}–'
            f'{_safe(reference.period_end)}；适用性 {_safe(reference.applicability)}'
            f'{reference_uncertainty}</p>'
            f'<h3>出处</h3><p>{_safe(estimate.provenance.kind.value)} · '
            f'{_safe(estimate.provenance.source)} · {_safe(estimate.provenance.version)}</p>'
            f'<h3>许可理由</h3><ul class="flat">{permit_reasons}</ul>'
            f'{rationale_html}</details>'
        )
    section_title = (
        "Target definition — what exactly are we forecasting?"
        if english else "目标口径 —— 我们到底在预测什么"
    )
    return (
        '<section><div class="sec-head"><span class="no">01</span>'
        f'<h2>{section_title}</h2></div>'
        f'<div class="scopes">{"".join(cards)}</div>{disclosure}</section>'
    )


def _evidence_section(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    english = _is_english(locale)
    glyphs = _DIRECTION_GLYPHS_EN if english else _DIRECTION_GLYPHS
    rows: list[str] = []
    for signal in report.signals:
        glyph, tone = glyphs[signal.direction]
        why = (
            f'{_safe(signal.channel.value)} · Source: {_safe(signal.source)} · '
            f'Factor: {_safe(signal.shared_factor)} · Observed: {_safe(signal.observed_at[:10])}'
            if english else
            f'{_safe(signal.channel.value)} · 来源：{_safe(signal.source)} · '
            f'因子：{_safe(signal.shared_factor)} · 观测：{_safe(signal.observed_at[:10])}'
        )
        details = (
            f'<details><summary>Rival explanation / falsifier</summary><p>Rival explanation: '
            f'{_safe(signal.rival_explanation or "Not applicable")}<br>Falsifier: '
            f'{_safe(signal.falsifier)}</p></details>'
            if english else
            f'<details><summary>对立解释 / 证伪条件</summary><p>对立解释：'
            f'{_safe(signal.rival_explanation or "不适用")}<br>证伪：'
            f'{_safe(signal.falsifier)}</p></details>'
        )
        rows.append(
            f'<div class="sig"><div class="sig-row">'
            f'<span class="sig-id">{_safe(signal.signal_id)}</span>'
            f'<span class="dir {tone}">{glyph}</span>'
            f'<span class="strength">{_STRENGTH_DOTS[signal.strength]}</span>'
            f'<div class="sig-body"><div class="src">'
            f'{_safe(signal.strength_rationale)}</div>'
            f'<div class="why">{why}</div>{details}</div></div></div>'
        )
    factors = sorted({item.shared_factor.strip().lower() for item in report.signals})
    if english:
        dedup = (
            f'<div class="dedup">{len(report.signals)} observations deduplicate into '
            f'<b>{len(factors)} independent factor families</b>: '
            f'{_safe(", ".join(factors) or "none")}. Correlated sources do not count as separate votes.</div>'
        )
        section_title = "Evidence ledger — every signal shows its working"
    else:
        dedup = (
            f'<div class="dedup">{len(report.signals)} 项观察去重后归并为 '
            f'<b>{len(factors)} 个独立因子族</b>：{_safe("、".join(factors) or "无")}——'
            f'同类来源不算多张独立选票。</div>'
        )
        section_title = "证据清单 —— 每条证据都交出家底"
    return (
        '<section><div class="sec-head"><span class="no">02</span>'
        f'<h2>{section_title}</h2></div>'
        f'{"".join(rows)}{dedup}</section>'
    )


def _pathways_section(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    english = _is_english(locale)
    cards: list[str] = []
    for pathway in report.pathways:
        if english:
            indicators = "".join(
                f'<dd>{_safe(item.description)}: {_safe(item.trigger_note)} '
                f'<span class="src-note">({_safe(item.check_source)})</span></dd>'
                for item in pathway.indicators
            )
        else:
            indicators = "".join(
                f'<dd>{_safe(item.description)}：{_safe(item.trigger_note)} '
                f'<span class="src-note">（{_safe(item.check_source)}）</span></dd>'
                for item in pathway.indicators
            )
        interval = ""
        if pathway.analyst_interval is not None:
            if english:
                interval = (
                    f'<div class="mece">Single-path judgment '
                    f'{_safe(_percent(pathway.analyst_interval[0]))}–'
                    f'{_safe(_percent(pathway.analyst_interval[1]))} '
                    f'({_safe("; ".join(pathway.interval_assumptions))}); '
                    f'must not be combined into a total probability.</div>'
                )
            else:
                interval = (
                    f'<div class="mece">单路径判断 '
                    f'{_safe(_percent(pathway.analyst_interval[0]))}–'
                    f'{_safe(_percent(pathway.analyst_interval[1]))}'
                    f'（{_safe("；".join(pathway.interval_assumptions))}）；不得合成为总概率。</div>'
                )
        watch_label = "Watch" if english else "盯什么"
        falsifier_label = "Falsifier" if english else "证伪"
        falsifiers = (
            "; ".join(pathway.falsifiers)
            if english else "；".join(pathway.falsifiers)
        )
        cards.append(
            f'<div class="path"><div class="pid">{_safe(pathway.pathway_id)}</div>'
            f'<h3>{_safe(pathway.description)}</h3>'
            f'<dl><dt>{watch_label}</dt>{indicators}<dt>{falsifier_label}</dt>'
            f'<dd>{_safe(falsifiers)}</dd></dl>{interval}</div>'
        )
    if english:
        section_title = "Scenario pathways — how the event could unfold"
        coverage = (
            f'{_safe(report.coverage_note)} <b>Pathways are not multiplied, added, or combined '
            f'into the total probability.</b> The analyst signs the overall interval directly; '
            f'pathways expose the reasoning behind it.'
        )
    else:
        section_title = "情景路径 —— 它可能怎样发生"
        coverage = (
            f'{_safe(report.coverage_note)} <b>路径没有相乘、相加或合成为'
            f'总概率</b>——总区间由分析师直接签署，路径是其摊开的思考过程。'
        )
    return (
        '<section><div class="sec-head"><span class="no">03</span>'
        f'<h2>{section_title}</h2></div>'
        f'<div class="paths">{"".join(cards)}</div>'
        f'<div class="mece">{coverage}</div></section>'
    )


def _triggers_section(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    english = _is_english(locale)
    rows = "".join(
        f'<div class="trig"><span class="to">{_safe(item.description)}</span>'
        f'<p>{_safe(item.trigger_note)} <span class="src-note">(Check: '
        f'{_safe(item.check_source)})</span></p></div>'
        if english else
        f'<div class="trig"><span class="to">{_safe(item.description)}</span>'
        f'<p>{_safe(item.trigger_note)} <span class="src-note">（核对来源：'
        f'{_safe(item.check_source)}）</span></p></div>'
        for pathway in report.pathways
        for item in pathway.indicators
    )
    section_title = (
        "Revision triggers — what would change the judgment"
        if english else "改判触发条件 —— 看到什么就换判断"
    )
    return (
        '<section><div class="sec-head"><span class="no">04</span>'
        f'<h2>{section_title}</h2></div>'
        f'<p class="note">{_safe(report.revision_note)}</p>{rows}</section>'
    )


def _uncertainty_section(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    english = _is_english(locale)
    items = "".join(f'<li>{_safe(item)}</li>' for item in report.uncertainty_sources)
    market = ""
    if report.market_quote_comparison is not None:
        prefix = "Market quote comparison: " if english else "市场报价对照："
        market = (
            f'<p class="note" style="margin-top:12px">{prefix}'
            f'{_safe(report.market_quote_comparison)}</p>'
        )
    section_title = "Main sources of uncertainty" if english else "不确定性主要来自哪里"
    return (
        '<section><div class="sec-head"><span class="no">05</span>'
        f'<h2>{section_title}</h2></div>'
        f'<ul class="flat">{items}</ul>{market}</section>'
    )


def _hero_share(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    english = _is_english(locale)
    if english:
        return (
            '<aside class="hero-share" aria-label="Shareable forecast card">'
            '<div class="share-kicker">FORECAST SUMMARY · SHARE CARD</div>'
            '<div class="share-card-frame">'
            f'{make_share_card(report, locale=locale)}'
            '<img id="share-card-image" alt="Shareable forecast card as a saveable image" hidden>'
            '</div>'
            '<div class="actions"><button id="save-image" type="button">Save as image</button>'
            '<span class="save-note">2× PNG · or press and hold the image</span></div>'
            '<p class="hero-share-note">The card keeps only the event definition, interval, '
            '100-world array, permit state, report fingerprint, and embedded disclaimer. '
            'Monitoring details remain in the full dossier below.</p></aside>'
        )
    return (
        '<aside class="hero-share" aria-label="可分享风险卡">'
        '<div class="share-kicker">研判摘要 · SHARE CARD</div>'
        '<div class="share-card-frame">'
        f'{make_share_card(report, locale=locale)}'
        '<img id="share-card-image" alt="可长按保存的研判分享图片" hidden>'
        '</div>'
        '<div class="actions"><button id="save-image" type="button">保存为图片</button>'
        '<span class="save-note">2× PNG · 也可长按图片保存</span></div>'
        '<p class="hero-share-note">卡片只保留事件、区间、100 世界点阵、许可状态、报告指纹和'
        '随图免责声明；监测指标留在下方完整档案中。</p></aside>'
    )


def _page_footer(report: MacroForecastReport, *, locale: str = "zh-CN") -> str:
    english = _is_english(locale)
    brand, _ = _brand_copy(locale)
    fingerprint = report_fingerprint(report)[:10]
    if english:
        return (
            f'<footer><div class="ledger-line">'
            f'<span>Rendered by <b>{_safe(brand)} · presentation</b></span>'
            f'<span>Report fingerprint <b>{fingerprint}</b></span>'
            f'<span>Permit <b>{_safe(report.permit.level.value)}</b></span></div>'
            f'<p class="disclaim">This dossier is a structured analyst judgment, not a statistical '
            f'confidence interval or investment or decision advice. The page and share image are '
            f'system-generated forecast outputs, not the personal view of the Skill or its developers.</p></footer>'
        )
    return (
        f'<footer><div class="ledger-line">'
        f'<span>研判渲染 <b>{_safe(brand)} · presentation</b></span>'
        f'<span>报告指纹 <b>{fingerprint}</b></span>'
        f'<span>许可 <b>{_safe(report.permit.level.value)}</b></span></div>'
        f'<p class="disclaim">本档案为结构化分析师判断，非统计置信区间，不构成投资或决策建议。'
        f'页面及分享图片为系统生成的研判输出，不代表本 Skill 及其开发者的个人观点。</p></footer>'
    )


_HTML_TEMPLATE = Template(r'''<!doctype html>
<html lang="$html_lang">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="light">
  <meta name="youpu-reckoner-title" content="$meta_title">
  <meta name="youpu-reckoner-phrase" content="$meta_phrase">
  <meta name="youpu-reckoner-range" content="$meta_range">
  <title>$title</title>
  <style>
    :root { --bg:#F3F5F4; --panel:#FFFFFF; --ink:#17191B; --sub:#5C6368;
      --line:#DEE3E0; --band:#1E4B5F; --raise:#9A3826; --lower:#28654F;
      --ambig:#8A6C1E; --chip:#ECF0EE;
      --serif:Georgia,"Songti SC","Noto Serif SC","Source Han Serif SC",serif;
      --sans:-apple-system,BlinkMacSystemFont,"PingFang SC","Segoe UI",sans-serif;
      --mono:ui-monospace,"SF Mono",SFMono-Regular,Menlo,Consolas,monospace; }
    * { box-sizing:border-box; margin:0; padding:0; }
    html, body { max-width:100%; overflow-x:hidden; }
    body { background:var(--bg); color:var(--ink); font-family:var(--sans);
      font-size:15px; line-height:1.75; -webkit-font-smoothing:antialiased; }
    .hero-shell { min-height:100svh; margin:0; display:grid; align-items:center;
      padding:24px clamp(24px,4vw,64px); background:#EEF1EF; border-bottom:1px solid var(--line); }
    .hero-grid { width:min(1240px,100%); margin:0 auto; display:grid;
      grid-template-columns:minmax(0,1.08fr) minmax(360px,.92fr);
      gap:clamp(42px,6vw,86px); align-items:center; }
    .hero-copy { min-width:0; }
    .hero-copy h1 { max-width:720px; }
    .page { max-width:880px; margin:0 auto; padding:56px 28px 80px; }
    .eyebrow { font-family:var(--mono); font-size:11px; letter-spacing:.22em;
      color:var(--sub); text-transform:uppercase; }
    header .eyebrow { display:flex; justify-content:space-between; gap:12px;
      border-bottom:1px solid var(--ink); padding-bottom:10px; }
    .brand-lockup { display:flex; flex-direction:column; align-items:flex-end;
      gap:2px; text-align:right; text-transform:none; letter-spacing:normal; }
    .brand-lockup b { color:var(--ink); font-family:var(--sans); font-size:13px;
      font-weight:650; }
    .brand-lockup small { max-width:330px; font-family:var(--sans); font-size:10px;
      line-height:1.35; color:var(--sub); }
    h1 { font-family:var(--serif); font-weight:600; font-size:clamp(26px,4.6vw,40px);
      line-height:1.35; margin:26px 0 6px; text-wrap:balance; }
    .hero-phrase { display:inline-block; margin:18px 0 16px; padding:6px 14px;
      border-radius:999px; background:#F6E4DE; color:var(--raise); font-weight:650; }
    .hero-range { display:flex; align-items:baseline; gap:14px; margin:0 0 12px; flex-wrap:wrap; }
    .hero-range strong { font-family:var(--serif); font-size:clamp(38px,4.2vw,52px);
      line-height:1; font-weight:600; letter-spacing:-.025em; }
    .hero-range span { color:var(--sub); font-size:13px; }
    .hero-dek { max-width:650px; color:#33383C; font-family:var(--serif);
      font-size:16px; line-height:1.9; margin:0 0 18px; }
    .hero-watch { border-top:1px solid var(--line); padding-top:14px; margin-bottom:18px; }
    .hero-watch > span, .share-kicker { font-family:var(--mono); font-size:10.5px;
      letter-spacing:.18em; color:var(--sub); text-transform:uppercase; }
    .hero-watch ul { list-style:none; margin-top:6px; }
    .hero-watch li { color:#33383C; font-size:13px; padding:2px 0; }
    .hero-watch li::before { content:"·"; color:var(--raise); margin-right:8px; }
    .meta { display:flex; flex-wrap:wrap; gap:8px 26px; font-family:var(--mono);
      font-size:12px; color:var(--sub); border-top:1px solid var(--line);
      border-bottom:1px solid var(--line); padding:12px 0; }
    .meta b { color:var(--ink); font-weight:500; }
    .permit { display:inline-block; margin-top:16px; padding:5px 12px;
      border:1.5px solid var(--ambig); color:var(--ambig); font-family:var(--mono);
      font-size:12px; letter-spacing:.08em; }
    .instrument { background:var(--panel); border:1px solid var(--line);
      padding:30px 30px 18px; margin:34px 0 8px; }
    .instrument .cap { display:flex; justify-content:space-between; align-items:baseline;
      gap:12px; flex-wrap:wrap; margin-bottom:6px; }
    .instrument .cap .t { font-family:var(--serif); font-size:17px; font-weight:600; }
    .instrument .cap .axis-note { font-family:var(--mono); font-size:11px; color:var(--sub); }
    .inst-foot { font-size:12.5px; color:var(--sub); margin-top:10px; line-height:1.7; }
    .dossier-body > section { margin-top:52px; }
    .sec-head { display:flex; align-items:baseline; gap:14px;
      border-bottom:1px solid var(--ink); padding-bottom:8px; margin-bottom:20px; }
    .sec-head .no { font-family:var(--mono); font-size:12px; color:var(--sub); }
    .sec-head h2 { font-family:var(--serif); font-size:20px; font-weight:600; }
    .note { font-size:13px; color:var(--sub); }
    .scopes { display:grid; grid-template-columns:1fr; gap:12px; }
    .scope { background:var(--panel); border:1px solid var(--line); padding:18px 20px; }
    .scope.adopted { border-left:4px solid var(--band); }
    .scope .row1 { display:flex; justify-content:space-between; align-items:baseline;
      gap:12px; margin-bottom:6px; }
    .scope .name { font-family:var(--serif); font-weight:600; font-size:16px; }
    .scope .range { font-family:var(--mono); font-size:14px; color:var(--band);
      white-space:nowrap; }
    .scope p { font-size:13.5px; color:#33383C; }
    .scope .ex { font-size:12.5px; color:var(--sub); margin-top:8px; }
    .tag-adopted { font-family:var(--mono); font-size:10.5px; color:var(--band);
      letter-spacing:.15em; margin-left:8px; }
    .disclosure { margin-top:14px; }
    .disclosure summary { font-family:var(--mono); font-size:12px; color:var(--sub);
      cursor:pointer; }
    .disclosure h3 { margin:18px 0 6px; font-size:.95rem; }
    .disclosure p { font-size:13px; color:#33383C; }
    .sig { background:var(--panel); border:1px solid var(--line); border-bottom:none; }
    .sig:last-of-type { border-bottom:1px solid var(--line); }
    .sig-row { display:grid; grid-template-columns:88px 66px 60px 1fr; gap:14px;
      padding:13px 18px; align-items:baseline; }
    .sig-row > *, .sig-body { min-width:0; }
    .sig-id { font-family:var(--mono); font-size:11.5px; color:var(--sub); }
    .dir { font-family:var(--mono); font-size:12.5px; white-space:nowrap; }
    .dir.raise { color:var(--raise); } .dir.lower { color:var(--lower); }
    .dir.ambig { color:var(--ambig); }
    .strength { font-family:var(--mono); font-size:12px; letter-spacing:2px; }
    .sig-body .src { font-size:13px; font-weight:500; overflow-wrap:anywhere; }
    .sig-body .why { font-size:13px; color:#3A4045; margin-top:2px; }
    .sig details { margin-top:6px; }
    .sig summary { font-size:12px; color:var(--sub); cursor:pointer; font-family:var(--mono); }
    .sig details p { font-size:12.5px; color:var(--sub); border-left:2px solid var(--line);
      padding:6px 0 2px 10px; margin-top:6px; overflow-wrap:anywhere; }
    .dedup { font-size:13px; color:var(--sub); background:var(--chip);
      padding:12px 16px; margin-top:14px; border:1px solid var(--line); }
    .dedup b { color:var(--ink); }
    .paths { display:grid; grid-template-columns:1fr 1fr; gap:12px; }
    .path { background:var(--panel); border:1px solid var(--line); padding:18px 20px; }
    .path .pid { font-family:var(--mono); font-size:11px; color:var(--sub);
      letter-spacing:.1em; }
    .path h3 { font-family:var(--serif); font-size:15.5px; font-weight:600; margin:6px 0 10px; }
    .path dl { font-size:12.8px; display:grid; grid-template-columns:52px 1fr; gap:4px 10px; }
    .path dt { grid-column:1; color:var(--sub); font-family:var(--mono); font-size:11px; padding-top:2px; }
    .path dd { grid-column:2; color:#33383C; }
    .src-note { color:var(--sub); font-size:.92em; }
    .mece { font-size:12.5px; color:var(--sub); margin-top:12px; }
    .trig { background:var(--panel); border:1px solid var(--line); border-bottom:none;
      display:grid; grid-template-columns:150px 1fr; gap:16px; padding:14px 18px;
      align-items:baseline; }
    .trig:last-of-type { border-bottom:1px solid var(--line); }
    .trig .to { font-family:var(--mono); font-size:13px; color:var(--band); }
    .trig p { font-size:13.5px; }
    ul.flat { list-style:none; }
    ul.flat li { font-size:13.5px; padding:9px 0; border-bottom:1px solid var(--line); }
    ul.flat li:last-child { border-bottom:none; }
    .hero-share { min-width:0; text-align:center; }
    .share-card-frame { min-width:0; position:relative; }
    .share-kicker { margin:0 0 8px; text-align:center; }
    #share-card, #share-card-image { width:auto; height:min(72svh,720px); max-width:100%;
      display:block; margin:0 auto;
      filter:drop-shadow(0 20px 50px rgba(23,25,27,.10)); }
    #share-card-image { -webkit-touch-callout:default; -webkit-user-select:auto;
      user-select:auto; touch-action:auto; }
    #share-card-image[hidden], #share-card.share-card-source-hidden { display:none !important; }
    .actions { display:flex; justify-content:center; align-items:center; gap:12px;
      flex-wrap:wrap; margin:14px 0 10px; }
    button { border:0; border-radius:999px; background:var(--ink); color:white;
      padding:12px 20px; font:inherit; cursor:pointer; }
    .save-note { color:var(--sub); font-size:.88rem; }
    .hero-share-note { max-width:460px; margin:0 auto; color:var(--sub);
      font-size:12px; line-height:1.7; }
    footer { margin-top:64px; border-top:1px solid var(--ink); padding-top:16px; }
    .ledger-line { display:flex; flex-wrap:wrap; gap:8px 24px; font-family:var(--mono);
      font-size:11.5px; color:var(--sub); }
    .ledger-line b { color:var(--ink); font-weight:500; }
    .disclaim { font-size:12px; color:var(--sub); margin-top:14px; line-height:1.8; }
    @media (max-width:920px) {
      .hero-shell { min-height:auto; padding:38px 24px 54px; }
      .hero-grid { grid-template-columns:1fr; gap:34px; }
      .hero-copy { max-width:720px; margin:0 auto; }
      #share-card, #share-card-image { width:min(100%,440px); height:auto; }
    }
    @media (max-width:600px) {
      .hero-shell { padding:28px 12px 44px; }
      .hero-copy { padding:0 4px; }
      header .eyebrow { align-items:flex-start; }
      .brand-lockup small { display:none; }
      .hero-range strong { font-size:40px; }
      .hero-dek { font-size:15px; }
      .hero-watch, .hero-copy .meta { display:none; }
      .page { padding:32px 16px 56px; }
      h1, h2, p, li, dd, summary, .note, .scope, .path, .trig {
        overflow-wrap:anywhere; word-break:break-word; }
      .instrument { padding:22px 14px 14px; overflow:hidden; }
      .scope .row1 { align-items:flex-start; flex-wrap:wrap; }
      .paths { grid-template-columns:1fr; }
      .sig-row { grid-template-columns:max-content max-content 1fr; gap:8px 12px;
        padding:14px 12px; align-items:center; }
      .sig-body { grid-column:1 / -1; padding-top:4px; overflow-wrap:anywhere;
        word-break:break-word; }
      .strength { justify-self:start; }
      .trig { grid-template-columns:1fr; gap:4px; }
    }
    @media print {
      body { background:#fff; }
      .hero-shell { min-height:auto; padding:0 0 24px; background:#fff; }
      .hero-grid { grid-template-columns:1fr 320px; gap:28px; }
      .page { padding:0; max-width:none; }
      .actions { display:none !important; }
      .hero-share-note, .share-kicker { display:none; }
      .dossier-body > section, .instrument { break-inside:avoid; }
      #share-card, #share-card-image { filter:none; width:320px; height:auto; }
    }
  </style>
</head>
<body>
  <main>
    <section class="hero-shell">
      <div class="hero-grid">
        $header
        $hero_share
      </div>
    </section>
    <div class="page dossier-body">
      $instrument
      $targets_section
      $evidence_section
      $pathways_section
      $triggers_section
      $uncertainty_section
      $footer
    </div>
  </main>
  <script>
    const saveButton = document.getElementById("save-image");
    const shareCard = document.getElementById("share-card");
    const shareCardImage = document.getElementById("share-card-image");
    function setExportState(state, label) {
      saveButton.dataset.exportState = state;
      saveButton.textContent = label;
      saveButton.disabled = state === "working";
    }
    function renderShareCardCanvas(width, height, onReady, onError) {
      const xml = new XMLSerializer().serializeToString(shareCard);
      const source = new Blob([xml], {type: "image/svg+xml;charset=utf-8"});
      const objectUrl = URL.createObjectURL(source);
      const image = new Image();
      image.onload = function () {
        const canvas = document.createElement("canvas");
        canvas.width = width; canvas.height = height;
        const context = canvas.getContext("2d");
        context.drawImage(image, 0, 0, width, height);
        URL.revokeObjectURL(objectUrl);
        onReady(canvas);
      };
      image.onerror = function () {
        URL.revokeObjectURL(objectUrl);
        onError();
      };
      image.src = objectUrl;
    }
    function prepareLongPressImage() {
      renderShareCardCanvas(1080, 1440, function (canvas) {
        shareCardImage.onload = function () {
          shareCardImage.hidden = false;
          shareCard.classList.add("share-card-source-hidden");
        };
        shareCardImage.src = canvas.toDataURL("image/png");
      }, function () {
        shareCardImage.hidden = true;
      });
    }
    saveButton.addEventListener("click", function () {
      setExportState("working", "$export_working");
      renderShareCardCanvas(2160, 2880, function (canvas) {
        canvas.toBlob(function (blob) {
          if (!blob) {
            setExportState("failed", "$export_failed");
            return;
          }
          const link = document.createElement("a");
          link.id = "image-download";
          link.href = URL.createObjectURL(blob);
          link.download = "youpu-reckoner-card.png";
          link.hidden = true;
          document.body.appendChild(link);
          link.click();
          saveButton.dataset.exportBytes = String(blob.size);
          setExportState("complete", "$export_complete");
          setTimeout(function () {
            link.remove();
            URL.revokeObjectURL(link.href);
            setExportState("idle", "$export_idle");
          }, 5000);
        }, "image/png");
      }, function () {
        setExportState("failed", "$export_failed");
      });
    });
    prepareLongPressImage();
  </script>
</body>
</html>''')


def render_html_report(report: MacroForecastReport, *, locale: str = "auto") -> str:
    """Render a standalone dossier-style report with an exportable share card."""

    locale = _resolve_report_locale(report, locale)
    english = locale == "en"
    brand, _ = _brand_copy(locale)
    lower, upper = report.base_range
    phrase = risk_phrase(lower, upper, locale=locale)
    title = _truncate(report.target.question.rstrip("？?。"), 80)
    export_labels = (
        {
            "export_working": "Generating…",
            "export_failed": "Export failed — press and hold the image to save",
            "export_complete": "Image ready",
            "export_idle": "Save as image",
        }
        if english else
        {
            "export_working": "正在生成…",
            "export_failed": "生成失败，可长按图片保存",
            "export_complete": "图片已生成",
            "export_idle": "保存为图片",
        }
    )
    return _HTML_TEMPLATE.substitute(
        html_lang=locale,
        meta_title=_safe(title),
        meta_phrase=_safe(phrase),
        # The interval is object-derived; escape it without the prose range scrubber.
        meta_range=escape(f"{_percent(lower)}–{_percent(upper)}", quote=True),
        title=_safe(f"{'Forecast record' if english else '研判档案'} · {title} · {brand}"),
        header=_page_header(report, locale=locale),
        hero_share=_hero_share(report, locale=locale),
        instrument=_scope_instrument(report, locale=locale),
        targets_section=_targets_section(report, locale=locale),
        evidence_section=_evidence_section(report, locale=locale),
        pathways_section=_pathways_section(report, locale=locale),
        triggers_section=_triggers_section(report, locale=locale),
        uncertainty_section=_uncertainty_section(report, locale=locale),
        footer=_page_footer(report, locale=locale),
        **export_labels,
    )


def _graphics_available() -> bool:
    if os.environ.get("CI"):
        return False
    if sys.platform in {"darwin", "win32"}:
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def write_html_report(
    report: MacroForecastReport,
    markdown_path: str | Path,
    *,
    open_browser: bool = True,
    locale: str = "auto",
) -> Path:
    """Write a same-name HTML sibling for an existing or planned Markdown report."""

    markdown = Path(markdown_path).expanduser()
    html_path = markdown.with_suffix(".html")
    html_path.parent.mkdir(parents=True, exist_ok=True)
    html_path.write_text(render_html_report(report, locale=locale), encoding="utf-8")
    print(f"HTML report: {html_path}")
    if open_browser and _graphics_available():
        try:
            webbrowser.open(html_path.resolve().as_uri())
        except (OSError, webbrowser.Error):
            pass
    return html_path


__all__ = [
    "IconArrayCounts",
    "RISK_PHRASE_BANDS",
    "RISK_PHRASE_BANDS_EN",
    "icon_array_counts",
    "make_share_card",
    "render_html_report",
    "report_fingerprint",
    "risk_phrase",
    "write_html_report",
]
