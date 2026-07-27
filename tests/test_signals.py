from __future__ import annotations

import inspect
import unittest

import youpu_reckoner.signals as signal_module
from youpu_reckoner.assessment import ClaimLevel, count_independent_factors, decide_claim_level
from youpu_reckoner.estimate import (
    AnalystEstimate,
    AuditableRationale,
    EstimateKind,
    EstimateProvenance,
    EvidenceDependency,
    ReferenceClass,
    assess_analyst_estimate,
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
from youpu_reckoner.targets import ForecastTarget, TargetDefinition, TargetScope


def forecast_target() -> ForecastTarget:
    return ForecastTarget(
        target_id="taiwan-risk-v1",
        question="未来六个月台海发生大规模冲突的风险？",
        horizon_start="2026-07-27T00:00:00Z",
        horizon_end="2027-01-27T00:00:00Z",
        definitions=tuple(
            TargetDefinition(
                scope,
                f"{scope.value} conflict definition",
                "official conflict records",
                ("exercise only",),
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
        description="coercive blockade escalates",
        parent_id=None,
        indicators=(Indicator("shipping exclusion zone", "sustained for 72h", "official notices"),),
        falsifiers=("verified stand-down",),
    )


def signal(signal_id="official-1", shared_factor="cross-strait-intent") -> EvidenceSignal:
    return EvidenceSignal(
        signal_id=signal_id,
        channel=EvidenceChannel.OFFICIAL_ASSESSMENT,
        source="official assessment",
        observed_at="2026-07-27T00:00:00Z",
        pathway_ids=("blockade",),
        direction=SignalDirection.LOWERS,
        strength=SignalStrength.MODERATE,
        strength_rationale="no observed mobilization",
        shared_factor=shared_factor,
        rival_explanation="mobilization may be concealed",
        falsifier="verified reserve activation",
    )


def estimate(target: ForecastTarget) -> AnalystEstimate:
    return AnalystEstimate(
        target_id=target,
        as_of="2026-07-27T00:00:00Z",
        plausible_lower=0.02,
        plausible_upper=0.08,
        central_probability=0.04,
        assumptions=("current posture persists",),
        sensitivity=("mobilization widens the range",),
        reference_class=ReferenceClass(
            "rc-1", 3, 77, "new conflict onsets", "1949", "2025",
            "descriptive near-reference only", 0.01, 0.11,
        ),
        evidence_dependencies=(
            EvidenceDependency(
                "official-1", "intent", "cross-strait-intent", "v1",
                "official assessment", "2026-07-27T00:00:00Z",
            ),
        ),
        rationale=AuditableRationale(
            inputs=("official-1",),
            transformations=("structured judgment",),
            judgment_calls=("wide range",),
            rival_explanations=("concealed preparation",),
            falsifiers=("reserve activation",),
            signal_ids=("official-1",),
            pathway_ids=("blockade",),
        ),
        provenance=EstimateProvenance(EstimateKind.ANALYST_MODEL, "analyst", "v1"),
    )


class EvidenceSignalTests(unittest.TestCase):
    def test_directional_signal_requires_rival_and_falsifier(self):
        with self.assertRaisesRegex(ValueError, "rival"):
            EvidenceSignal(**{**signal().__dict__, "rival_explanation": ""})
        with self.assertRaisesRegex(ValueError, "falsifier"):
            EvidenceSignal(**{**signal().__dict__, "falsifier": ""})

    def test_pathway_requires_indicator_and_interval_assumptions(self):
        with self.assertRaisesRegex(ValueError, "indicator"):
            ScenarioPathway(**{**pathway().__dict__, "indicators": ()})
        with self.assertRaisesRegex(ValueError, "interval_assumptions"):
            ScenarioPathway(**{**pathway().__dict__, "analyst_interval": (0.1, 0.2)})

    def test_no_pathway_probability_combiner_is_public(self):
        forbidden = ("combine", "propagate", "aggregate")
        public_functions = {
            name
            for name, value in inspect.getmembers(signal_module, inspect.isfunction)
            if not name.startswith("_")
        }
        self.assertFalse(any(token in name for name in public_functions for token in forbidden))

    def test_factor_counter_consumes_signals(self):
        self.assertEqual(
            count_independent_factors((signal(), signal("official-2"), "market-risk")),
            2,
        )
        decision = decide_claim_level(
            target_defined=True,
            target_resolvable=True,
            evidence_signals=(signal(),),
        )
        self.assertEqual(decision.level, ClaimLevel.DIRECTIONAL_ONLY)

    def test_default_report_omits_contract_execution_sections(self):
        target = forecast_target()
        analyst = estimate(target)
        permit = assess_analyst_estimate(
            analyst, target_defined=True, target_resolvable=True
        )
        rendered = render_macro_report(MacroForecastReport(
            target=target,
            adopted_scope=TargetScope.BASE,
            estimate=analyst,
            permit=permit,
            pathways=(pathway(),),
            signals=(signal(),),
            coverage_note="路径可能重叠且不保证穷尽。",
            revision_note="首次预测，没有可比较的历史版本。",
            uncertainty_sources=("领导层意图不可完全观测",),
        ))
        self.assertIn("## 1. 目标口径", rendered)
        self.assertIn("## 7. 不确定性主要来源", rendered)
        self.assertNotIn("## 8. 市场报价对照", rendered)
        for forbidden in ("订单簿", "手续费", "资金成本", "稳健收益"):
            self.assertNotIn(forbidden, rendered)


if __name__ == "__main__":
    unittest.main()
