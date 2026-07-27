from __future__ import annotations

import unittest

from youpu_reckoner.estimate import (
    AnalystEstimate,
    AnalystPermitLevel,
    AuditableRationale,
    EstimateKind,
    EstimateProvenance,
    EvidenceDependency,
    ReferenceClass,
    assess_analyst_estimate,
)
from youpu_reckoner.targets import ForecastTarget, TargetDefinition, TargetScope


def estimate(*, central=0.4, kind=EstimateKind.USER_SUPPLIED) -> AnalystEstimate:
    return AnalystEstimate(
        target_id="event-1",
        as_of="2026-07-27T00:00:00Z",
        plausible_lower=0.30,
        plausible_upper=0.50,
        central_probability=central,
        assumptions=("official schedule remains unchanged",),
        sensitivity=("new official evidence could widen the range",),
        reference_class=ReferenceClass(
            "class-1", 15, 100, "comparable named events", "2000", "2025",
            "partially applicable to the current regime", 0.10, 0.22,
        ),
        evidence_dependencies=(
            EvidenceDependency(
                "quote-1", "direct_contract", "direct_event_pricing", "v1",
                "market", "2026-07-27T00:00:00Z",
            ),
        ),
        rationale=AuditableRationale(
            inputs=("reference class", "market quote"),
            transformations=("compare odds",),
            judgment_calls=("regime applicability is partial",),
            rival_explanations=("liquidity premium",),
            falsifiers=("official cancellation",),
        ),
        provenance=EstimateProvenance(kind, "user", "v1"),
    )


class EstimateTests(unittest.TestCase):
    def test_requires_nonzero_range_and_disclosures(self):
        with self.assertRaises(ValueError):
            AnalystEstimate(
                **{
                    **estimate().__dict__,
                    "plausible_lower": 0.4,
                    "plausible_upper": 0.4,
                }
            )

    def test_user_estimate_is_permitted_but_not_validated(self):
        permit = assess_analyst_estimate(
            estimate(), target_defined=True, target_resolvable=True
        )
        self.assertEqual(permit.level, AnalystPermitLevel.PERMITTED_UNVALIDATED)
        self.assertFalse(permit.epistemically_validated)

    def test_undefined_target_is_denied(self):
        permit = assess_analyst_estimate(
            estimate(), target_defined=False, target_resolvable=True
        )
        self.assertEqual(permit.level, AnalystPermitLevel.DENIED)

    def test_legacy_target_id_is_compatible_with_warning(self):
        legacy = estimate()
        self.assertEqual(legacy.target_identifier, "event-1")
        self.assertTrue(legacy.compatibility_warnings)

    def test_forecast_target_requires_signal_and_pathway_rationale_links(self):
        target = ForecastTarget(
            target_id="event-1",
            question="Will it happen?",
            horizon_start="2026-07-27T00:00:00Z",
            horizon_end="2027-01-27T00:00:00Z",
            definitions=(TargetDefinition(
                TargetScope.BASE,
                "defined event",
                "official source",
                (),
                geography="global",
                event_type="defined event",
                threshold="meets the operational definition",
                occurrence_rule="at least once during the observation period",
            ),),
            version="v1",
        )
        with self.assertRaisesRegex(ValueError, "signal_ids and pathway_ids"):
            AnalystEstimate(**{**estimate().__dict__, "target_id": target})


if __name__ == "__main__":
    unittest.main()
