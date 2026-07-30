from __future__ import annotations

from itertools import permutations
import tempfile
import unittest
from pathlib import Path

from youpu_reckoner.estimate import (
    AnalystEstimate,
    AuditableRationale,
    EstimateKind,
    EstimateProvenance,
    EvidenceDependency,
    ReferenceClass,
    assess_analyst_estimate,
)
from youpu_reckoner.presentation import (
    RISK_PHRASE_BANDS,
    RISK_PHRASE_BANDS_EN,
    icon_array_counts,
    make_share_card,
    render_html_report,
    report_fingerprint,
    risk_phrase,
    write_html_report,
)
from youpu_reckoner.signals import (
    EvidenceChannel,
    EvidenceSignal,
    Indicator,
    MacroForecastReport,
    ScenarioPathway,
    SignalDirection,
    SignalStrength,
    render_macro_report,
)
from youpu_reckoner.targets import ForecastTarget, ScopeJudgment, TargetDefinition, TargetScope


def target(*, naked_range: bool = False) -> ForecastTarget:
    descriptions = {
        TargetScope.BROAD: "包含有限致命冲突" + ("，散文猜测 9–15%" if naked_range else ""),
        TargetScope.BASE: "持续的大规模军事冲突",
        TargetScope.NARROW: "持续多战区大国战争",
    }
    return ForecastTarget(
        target_id="taiwan-six-month-v1",
        question="未来六个月台海发生大规模军事冲突的风险？",
        horizon_start="2026-07-27T00:00:00Z",
        horizon_end="2027-01-27T00:00:00Z",
        definitions=tuple(
            TargetDefinition(
                scope,
                descriptions[scope],
                "最终官方冲突资料",
                ("单纯演习",),
                geography="台海",
                event_type="大规模军事冲突",
                threshold="直接武装交火持续至少72小时",
                occurrence_rule="观察期内至少发生一次",
            )
            for scope in (TargetScope.BROAD, TargetScope.BASE, TargetScope.NARROW)
        ),
        version="v1",
    )


def pathway() -> ScenarioPathway:
    return ScenarioPathway(
        pathway_id="blockade",
        description="封锁升级为直接冲突",
        parent_id=None,
        indicators=(
            Indicator("民船征用", "出现跨战区编组并持续72小时", "官方航行通告"),
            Indicator("强制登检商船", "出现重复且有武装护航", "海事公告"),
        ),
        falsifiers=("编组解除且兵力撤回",),
    )


def evidence() -> EvidenceSignal:
    return EvidenceSignal(
        signal_id="official-1",
        channel=EvidenceChannel.OFFICIAL_ASSESSMENT,
        source="https://example.test/official-assessment",
        observed_at="2026-07-27T00:00:00Z",
        pathway_ids=("blockade",),
        direction=SignalDirection.LOWERS,
        strength=SignalStrength.MODERATE,
        strength_rationale="未观察到跨战区动员",
        shared_factor="cross-strait-mobilization",
        rival_explanation="部分动员可能被隐蔽",
        falsifier="出现大规模后备动员",
    )


def analyst(forecast_target: ForecastTarget) -> AnalystEstimate:
    return AnalystEstimate(
        target_id=forecast_target,
        as_of="2026-07-27T00:00:00Z",
        plausible_lower=0.04,
        plausible_upper=0.08,
        central_probability=0.06,
        assumptions=("当前军事姿态延续",),
        sensitivity=("大规模动员会显著上调区间",),
        reference_class=ReferenceClass(
            "rc-1", 3, 77, "新的冲突阶段", "1949", "2025",
            "仅作描述性近似", 0.01, 0.11,
        ),
        evidence_dependencies=(
            EvidenceDependency(
                "official-1", "intent", "cross-strait-mobilization", "v1",
                "official assessment", "2026-07-27T00:00:00Z",
            ),
        ),
        rationale=AuditableRationale(
            inputs=("official-1",),
            transformations=("结构化判断",),
            judgment_calls=("保留宽尾部",),
            rival_explanations=("隐蔽准备",),
            falsifiers=("大规模动员",),
            signal_ids=("official-1",),
            pathway_ids=("blockade",),
        ),
        provenance=EstimateProvenance(EstimateKind.ANALYST_MODEL, "analyst", "v1"),
    )


def report(
    *,
    naked_range: bool = False,
    judgments: tuple[ScopeJudgment, ...] = (),
) -> MacroForecastReport:
    forecast_target = target(naked_range=naked_range)
    estimate = analyst(forecast_target)
    permit = assess_analyst_estimate(
        estimate,
        target_defined=True,
        target_resolvable=True,
    )
    return MacroForecastReport(
        target=forecast_target,
        adopted_scope=TargetScope.BASE,
        estimate=estimate,
        permit=permit,
        pathways=(pathway(),),
        signals=(evidence(),),
        coverage_note="路径可能重叠且不保证穷尽。",
        revision_note="首次预测，没有可比较的历史版本。",
        uncertainty_sources=("领导层意图不可完全观测",),
        scope_judgments=judgments,
    )


def broad() -> ScopeJudgment:
    return ScopeJudgment(
        TargetScope.BROAD,
        0.09,
        0.15,
        ("包含有限致命冲突",),
        "宽口径包含基准口径",
    )


def narrow() -> ScopeJudgment:
    return ScopeJudgment(
        TargetScope.NARROW,
        0.01,
        0.03,
        ("只计算持续大国战争",),
        "窄口径是基准口径的子集",
    )


def english_report() -> MacroForecastReport:
    forecast_target = ForecastTarget(
        target_id="ukraine-two-year-demo-v1",
        question="A durable end to the Russia–Ukraine war within the next two years?",
        horizon_start="2026-07-28T00:00:00Z",
        horizon_end="2028-07-28T00:00:00Z",
        definitions=tuple(
            TargetDefinition(
                scope,
                {
                    TargetScope.BROAD: "A sustained nationwide ceasefire, including an interim arrangement",
                    TargetScope.BASE: "A durable negotiated end to major hostilities",
                    TargetScope.NARROW: "A ratified comprehensive peace agreement",
                }[scope],
                "Public texts and independent conflict-event records",
                ("A short unilateral pause", "Unverified local truces"),
                geography="Russia–Ukraine",
                event_type={
                    TargetScope.BROAD: "Sustained nationwide ceasefire",
                    TargetScope.BASE: "Durable end to major hostilities",
                    TargetScope.NARROW: "Comprehensive peace agreement",
                }[scope],
                threshold={
                    TargetScope.BROAD: "Nationwide ceasefire holds for 30 days",
                    TargetScope.BASE: "Formal ceasefire holds for 90 days",
                    TargetScope.NARROW: "Ratified agreement holds for 180 days",
                }[scope],
                occurrence_rule="Before period end",
            )
            for scope in (TargetScope.BROAD, TargetScope.BASE, TargetScope.NARROW)
        ),
        version="demo-v1",
    )
    demo_pathway = ScenarioPathway(
        pathway_id="negotiated-ceasefire",
        description="Negotiations produce a durable ceasefire",
        parent_id=None,
        indicators=(
            Indicator(
                "Formal talks",
                "A dated agenda covers enforcement and monitoring",
                "Joint statements and official documents",
            ),
            Indicator(
                "Verified reduction in hostilities",
                "Independent records show a sustained nationwide decline",
                "Conflict-event datasets",
            ),
        ),
        falsifiers=("Talks collapse without an enforcement mechanism",),
    )
    demo_signal = EvidenceSignal(
        signal_id="demo-diplomacy-1",
        channel=EvidenceChannel.OFFICIAL_ASSESSMENT,
        source="Illustrative source snapshot",
        observed_at="2026-07-28T00:00:00Z",
        pathway_ids=("negotiated-ceasefire",),
        direction=SignalDirection.RAISES,
        strength=SignalStrength.MODERATE,
        strength_rationale="Illustrative evidence only; no current-data claim",
        shared_factor="negotiation-viability",
        rival_explanation="Talks may be tactical rather than settlement-oriented",
        falsifier="No enforceable monitoring terms emerge",
    )
    estimate = AnalystEstimate(
        target_id=forecast_target,
        as_of="2026-07-28T00:00:00Z",
        plausible_lower=0.18,
        plausible_upper=0.32,
        central_probability=0.24,
        assumptions=("Illustrative interface fixture; not a current forecast",),
        sensitivity=("An enforceable agreement would materially raise the range",),
        reference_class=ReferenceClass(
            "demo-conflict-termination-class",
            6,
            24,
            "Illustrative coding rule",
            "1945",
            "2025",
            "Demonstration only; not validated for this conflict",
            0.10,
            0.40,
        ),
        evidence_dependencies=(
            EvidenceDependency(
                "demo-diplomacy-1",
                "diplomacy",
                "negotiation-viability",
                "v1",
                "Illustrative source snapshot",
                "2026-07-28T00:00:00Z",
            ),
        ),
        rationale=AuditableRationale(
            inputs=("demo-diplomacy-1",),
            transformations=("Structured illustrative judgment",),
            judgment_calls=("Retain a wide interval",),
            rival_explanations=("Negotiations may remain tactical",),
            falsifiers=("No enforceable monitoring terms emerge",),
            signal_ids=("demo-diplomacy-1",),
            pathway_ids=("negotiated-ceasefire",),
        ),
        provenance=EstimateProvenance(
            EstimateKind.ANALYST_MODEL,
            "README interface fixture",
            "demo-v1",
        ),
    )
    permit = assess_analyst_estimate(
        estimate,
        target_defined=True,
        target_resolvable=True,
    )
    return MacroForecastReport(
        target=forecast_target,
        adopted_scope=TargetScope.BASE,
        estimate=estimate,
        permit=permit,
        pathways=(demo_pathway,),
        signals=(demo_signal,),
        coverage_note="Illustrative pathways may overlap and are not exhaustive.",
        revision_note="Interface fixture; no historical forecast version.",
        uncertainty_sources=(
            "Leadership intent and bargaining constraints are only partially observable",
        ),
        scope_judgments=(
            ScopeJudgment(
                TargetScope.BROAD,
                0.26,
                0.43,
                ("Includes an interim nationwide ceasefire",),
                "A superset of the base event",
            ),
            ScopeJudgment(
                TargetScope.NARROW,
                0.10,
                0.20,
                ("Requires a ratified comprehensive settlement",),
                "A subset of the base event",
            ),
        ),
    )


class ScopeMonotonicityTests(unittest.TestCase):
    def test_valid_scope_objects_work_in_any_order(self):
        for ordering in permutations((broad(), narrow())):
            candidate = report(judgments=ordering)
            self.assertEqual(candidate.base_range, (0.04, 0.08))

    def test_broad_must_not_be_below_base_on_either_bound(self):
        bad = (
            ScopeJudgment(TargetScope.BROAD, 0.03, 0.12, ("x",), "superset"),
            ScopeJudgment(TargetScope.BROAD, 0.05, 0.07, ("x",), "superset"),
        )
        for judgment in bad:
            with self.assertRaisesRegex(ValueError, "broad bounds >= base"):
                report(judgments=(judgment,))

    def test_base_must_not_be_below_narrow_on_either_bound(self):
        bad = (
            ScopeJudgment(TargetScope.NARROW, 0.05, 0.07, ("x",), "subset"),
            ScopeJudgment(TargetScope.NARROW, 0.03, 0.09, ("x",), "subset"),
        )
        for judgment in bad:
            with self.assertRaisesRegex(ValueError, "base bounds >= narrow"):
                report(judgments=(judgment,))

    def test_duplicate_base_object_is_rejected(self):
        duplicate = ScopeJudgment(TargetScope.BASE, 0.04, 0.08, ("x",), "same")
        with self.assertRaisesRegex(ValueError, "only one"):
            report(judgments=(duplicate,))


class PresentationTests(unittest.TestCase):
    def test_naked_prose_range_is_not_rendered_without_object(self):
        candidate = report(naked_range=True)
        markdown = render_macro_report(candidate)
        html = render_html_report(candidate)
        self.assertNotIn("9–15%", markdown)
        self.assertNotIn("9–15%", html)
        self.assertIn("[区间见估计对象]", markdown)

    def test_scope_judgment_is_the_numeric_source(self):
        candidate = report(naked_range=True, judgments=(broad(), narrow()))
        markdown = render_macro_report(candidate)
        html = render_html_report(candidate)
        self.assertIn("9.0%–15.0%", markdown)
        self.assertIn("9.0%–15.0%", html)

    def test_icon_array_counts(self):
        regular = icon_array_counts(0.04, 0.08)
        self.assertEqual((regular.solid, regular.halftone, regular.quiet), (4, 4, 92))
        self.assertEqual(regular.worlds, 100)
        compact = icon_array_counts(0.04, 0.08, worlds=25)
        self.assertEqual((compact.solid, compact.halftone, compact.quiet), (1, 1, 23))
        tiny = icon_array_counts(0.001, 0.004)
        self.assertEqual((tiny.quarter, tiny.quiet), (1, 99))
        self.assertTrue(tiny.below_one_unit)
        self.assertTrue(tiny.below_one_in_hundred)

    def test_phrase_dictionary_all_bands_and_cross_band_suffix(self):
        cases = (
            ((0.001, 0.009), "极低概率"),
            ((0.01, 0.08), "低概率，但不可忽略"),
            ((0.11, 0.30), "明显存在可能"),
            ((0.35, 0.60), "胜负未分"),
            ((0.70, 0.85), "很可能发生"),
            ((0.91, 0.95), "极可能发生"),
        )
        self.assertEqual(tuple(item[1] for item in RISK_PHRASE_BANDS), tuple(x[1] for x in cases))
        for interval, expected in cases:
            self.assertEqual(risk_phrase(*interval), expected)
        crossed = risk_phrase(0.08, 0.12)
        self.assertIn(crossed.split(" · ")[0], {item[1] for item in RISK_PHRASE_BANDS})
        self.assertIn(crossed.split(" · ")[1], {"偏高", "偏低"})

    def test_english_phrase_dictionary_and_locale_validation(self):
        cases = (
            ((0.001, 0.009), "Extremely unlikely"),
            ((0.01, 0.08), "Unlikely, but not negligible"),
            ((0.11, 0.30), "A meaningful possibility"),
            ((0.35, 0.60), "Roughly even odds"),
            ((0.70, 0.85), "Likely"),
            ((0.91, 0.95), "Extremely likely"),
        )
        self.assertEqual(
            tuple(item[1] for item in RISK_PHRASE_BANDS_EN),
            tuple(expected for _, expected in cases),
        )
        for interval, expected in cases:
            self.assertEqual(risk_phrase(*interval, locale="en"), expected)
        self.assertIn(
            risk_phrase(0.08, 0.12, locale="en").split(" · ")[1],
            {"higher side", "lower side"},
        )
        with self.assertRaisesRegex(ValueError, "locale must be one of"):
            risk_phrase(0.10, 0.20, locale="fr")

    def test_share_card_has_exact_dots_badge_and_no_center(self):
        candidate = report()
        svg = make_share_card(candidate)
        self.assertEqual(svg.count('class="icon-solid"'), 4)
        self.assertEqual(svg.count('class="icon-halftone"'), 4)
        self.assertEqual(svg.count('class="icon-quiet"'), 92)
        self.assertIn("台海发生大规模军事冲突", svg)
        self.assertIn("4–8%", svg)
        self.assertIn("分析师判断 · 未经校准", svg)
        self.assertIn("permitted_unvalidated", svg)
        self.assertIn(report_fingerprint(candidate)[:10], svg)
        self.assertIn("有谱 Reckoner", svg)
        self.assertIn("有依据的判断，白纸黑字的验证（Forecast on the record）", svg)
        self.assertIn("观察期｜2026.07.27—2027.01.27", svg)
        self.assertIn("事件口径｜台海 · 大规模军事冲突 · 直接武装交火持续至少72小时 ·", svg)
        self.assertIn("观察期内至少发生一次", svg)
        self.assertNotIn("该盯什么", svg)
        self.assertNotIn("民船征用", svg)
        self.assertNotIn("强制登检商船", svg)
        self.assertIn(
            "本图为结构化研判输出，不代表本 Skill 及其开发者的个人观点；"
            "不构成投资或决策建议。",
            svg,
        )
        self.assertNotIn("6.0%", svg)
        self.assertNotIn("foreignObject", svg)
        self.assertIn('width="1080" height="1440"', svg)

    def test_extreme_weather_card_names_period_type_threshold_and_rule(self):
        candidate = report()
        weather_target = ForecastTarget(
            **{
                **candidate.target.__dict__,
                "question": "未来六个月长江中下游发生极端高温的可能性？",
                "definitions": tuple(
                    TargetDefinition(
                        **{
                            **definition.__dict__,
                            "definition": "达到明确阈值的区域性极端高温过程",
                            "geography": "长江中下游",
                            "event_type": "极端高温过程",
                            "threshold": "至少一个省级行政区连续3天日最高气温≥40°C",
                            "occurrence_rule": "观察期内至少发生一次",
                        }
                    )
                    for definition in candidate.target.definitions
                ),
            }
        )
        weather_estimate = analyst(weather_target)
        weather_report = MacroForecastReport(
            **{
                **candidate.__dict__,
                "target": weather_target,
                "estimate": weather_estimate,
                "permit": assess_analyst_estimate(
                    weather_estimate,
                    target_defined=True,
                    target_resolvable=True,
                ),
            }
        )
        svg = make_share_card(weather_report)
        self.assertIn("2026.07.27—2027.01.27", svg)
        self.assertIn("长江中下游 · 极端高温过程", svg)
        self.assertIn("连续3天日最高气温≥40°C", svg)
        self.assertIn("观察期内至少发生一次", svg)
        self.assertNotIn("事件口径｜长江中下游 · 极端高温过程 · 至少一个省级行政区连续3天日最高气温≥4…", svg)

    def test_tiny_share_card_uses_quarter_dot_and_note(self):
        candidate = report()
        tiny_estimate = AnalystEstimate(**{
            **candidate.estimate.__dict__,
            "plausible_lower": 0.001,
            "plausible_upper": 0.004,
            "central_probability": 0.002,
        })
        tiny_report = MacroForecastReport(**{**candidate.__dict__, "estimate": tiny_estimate})
        svg = make_share_card(tiny_report)
        self.assertEqual(svg.count('class="icon-quarter"'), 1)
        self.assertEqual(svg.count('class="icon-quiet"'), 99)
        self.assertIn("不足 1/100", svg)

    def test_html_is_self_contained_and_first_screen_is_focused(self):
        candidate = report()
        html = render_html_report(candidate)
        self.assertNotRegex(html, r'<(?:script|img|link)[^>]+(?:src|href)="https?://')
        self.assertNotIn("@import", html)
        self.assertIn("XMLSerializer", html)
        self.assertIn("canvas.toBlob", html)
        self.assertIn('canvas.toDataURL("image/png")', html)
        self.assertIn("document.body.appendChild(link)", html)
        self.assertIn("dataset.exportBytes", html)
        self.assertIn('id="share-card-image"', html)
        self.assertIn("prepareLongPressImage", html)
        self.assertIn("-webkit-touch-callout:default", html)
        self.assertIn("生成失败，可长按图片保存", html)
        self.assertIn("@media (max-width:600px)", html)
        self.assertIn("grid-column:1 / -1", html)
        self.assertIn("overflow-wrap:anywhere", html)
        self.assertIn("@media print", html)
        self.assertIn('name="youpu-reckoner-range" content="4.0%–8.0%"', html)
        self.assertIn("研判档案", html)
        self.assertIn("多口径判断区间", html)
        self.assertIn("保存为图片", html)
        self.assertIn('id="share-card"', html)
        self.assertIn("100 世界点阵", html)
        self.assertIn("有谱 Reckoner", html)
        self.assertIn("有依据的判断，白纸黑字的验证（Forecast on the record）", html)
        self.assertIn("观察期：</b>2026.07.27—2027.01.27", html)
        self.assertIn("事件口径：</b>台海 · 大规模军事冲突", html)
        self.assertIn("判定阈值：直接武装交火持续至少72小时", html)
        self.assertIn('link.download = "youpu-reckoner-card.png"', html)
        self.assertIn(
            "页面及分享图片为系统生成的研判输出，不代表本 Skill 及其开发者的个人观点",
            html,
        )
        self.assertNotIn("判断可被证据推翻", html)
        self.assertNotIn("推翻它", html)
        self.assertNotIn('<details class="archive"', html)
        hero, dossier = html.split('<div class="page dossier-body">', 1)
        self.assertIn('id="share-card"', hero)
        self.assertIn("保存为图片", hero)
        self.assertNotIn("该盯什么", hero)
        self.assertNotIn("改判信号、许可状态", hero)
        self.assertNotIn("证据清单", hero)
        self.assertNotIn("多口径判断区间", hero)
        self.assertIn("证据清单", dossier)
        self.assertIn("持续的大规模军事冲突", dossier)
        self.assertIn("分析师估计披露", dossier)
        self.assertIn("当前军事姿态延续", dossier)
        self.assertIn("rc-1：3/77", dossier)
        self.assertIn("保留宽尾部", dossier)
        self.assertNotIn("分享卡 —— 保存为图片传播", html)
        self.assertNotIn("https://example.test", html)

    def test_english_card_and_report_use_english_interface_copy(self):
        candidate = english_report()
        markdown = render_macro_report(candidate)
        self.assertIn("## 1. Target definition", markdown)
        self.assertIn("## 7. Main sources of uncertainty", markdown)
        self.assertNotRegex(markdown, r"[\u3400-\u9fff]")

        svg = make_share_card(candidate)
        self.assertEqual(svg.count('class="icon-solid"'), 18)
        self.assertEqual(svg.count('class="icon-halftone"'), 14)
        self.assertEqual(svg.count('class="icon-quiet"'), 68)
        self.assertIn("Next two years", svg)
        self.assertIn("A durable end to the", svg)
        self.assertIn("Russia–Ukraine war", svg)
        self.assertIn("Observation period | 2026.07.28—2028.07.28", svg)
        self.assertIn("Event criterion | Russia–Ukraine · Durable end", svg)
        self.assertIn("Base scope · probability range", svg)
        self.assertIn("18–32%", svg)
        self.assertIn("A meaningful possibility", svg)
        self.assertIn("Analyst judgment · uncalibrated", svg)
        self.assertIn("Youpu Reckoner", svg)
        self.assertIn("Evidence-backed judgments, forecasts on the record", svg)
        self.assertIn("not the personal view of the Skill or its developers", svg)
        self.assertNotRegex(svg, r"[\u3400-\u9fff]")

        html = render_html_report(candidate)
        self.assertIn('<html lang="en">', html)
        self.assertIn("FORECAST RECORD", html)
        self.assertIn("Save as image", html)
        self.assertIn("Generating…", html)
        self.assertIn("Multi-scope judgment ranges", html)
        self.assertIn("Target definition — what exactly are we forecasting?", html)
        self.assertIn("Evidence ledger — every signal shows its working", html)
        self.assertIn("Scenario pathways — how the event could unfold", html)
        self.assertIn("Revision triggers — what would change the judgment", html)
        self.assertIn("Main sources of uncertainty", html)
        self.assertIn("Youpu Reckoner", html)
        self.assertNotRegex(html, r"[\u3400-\u9fff]")

        explicit_english = render_html_report(candidate, locale="en-US")
        self.assertEqual(html, explicit_english)
        explicit_chinese = render_html_report(candidate, locale="zh")
        self.assertIn('<html lang="zh-CN">', explicit_chinese)
        self.assertIn("有谱 Reckoner", explicit_chinese)
        chinese_markdown = render_macro_report(candidate, locale="zh-CN")
        self.assertIn("## 1. 目标口径", chinese_markdown)

    def test_write_html_report_creates_same_name_sibling(self):
        with tempfile.TemporaryDirectory() as directory:
            markdown = Path(directory) / "taiwan.md"
            output = write_html_report(report(), markdown, open_browser=False)
            self.assertEqual(output, markdown.with_suffix(".html"))
            self.assertIn("<!doctype html>", output.read_text(encoding="utf-8"))

    def test_write_html_report_auto_detects_english_question(self):
        with tempfile.TemporaryDirectory() as directory:
            markdown = Path(directory) / "ukraine-demo.md"
            output = write_html_report(
                english_report(),
                markdown,
                open_browser=False,
            )
            html = output.read_text(encoding="utf-8")
            self.assertIn('<html lang="en">', html)
            self.assertNotRegex(html, r"[\u3400-\u9fff]")


if __name__ == "__main__":
    unittest.main()
