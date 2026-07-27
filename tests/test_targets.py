from __future__ import annotations

import unittest

from youpu_reckoner.targets import ForecastTarget, ScopeJudgment, TargetDefinition, TargetScope


def definition(scope: TargetScope) -> TargetDefinition:
    return TargetDefinition(
        scope=scope,
        definition=f"{scope.value} operational definition",
        resolution_basis="final official dataset",
        near_misses=("temporary disruption",),
        geography="global",
        event_type="specified macro event",
        threshold="meets the operational definition",
        occurrence_rule="at least once during the observation period",
    )


def target() -> ForecastTarget:
    return ForecastTarget(
        target_id="macro-1",
        question="Will the event happen?",
        horizon_start="2026-07-27T00:00:00Z",
        horizon_end="2027-01-27T00:00:00Z",
        definitions=(
            definition(TargetScope.BROAD),
            definition(TargetScope.BASE),
            definition(TargetScope.NARROW),
        ),
        version="v1",
    )


class ForecastTargetTests(unittest.TestCase):
    def test_requires_base_definition(self):
        with self.assertRaisesRegex(ValueError, "BASE"):
            ForecastTarget(
                **{
                    **target().__dict__,
                    "definitions": (definition(TargetScope.BROAD),),
                }
            )

    def test_requires_ordered_timezone_aware_horizon(self):
        with self.assertRaisesRegex(ValueError, "after"):
            ForecastTarget(
                **{
                    **target().__dict__,
                    "horizon_end": "2026-07-26T00:00:00Z",
                }
            )
        with self.assertRaisesRegex(ValueError, "timezone"):
            ForecastTarget(
                **{
                    **target().__dict__,
                    "horizon_start": "2026-07-27T00:00:00",
                }
            )

    def test_requires_resolution_basis_and_unique_scopes(self):
        with self.assertRaisesRegex(ValueError, "resolution_basis"):
            TargetDefinition(TargetScope.BASE, "event", "", ())
        with self.assertRaisesRegex(ValueError, "unique"):
            ForecastTarget(
                **{
                    **target().__dict__,
                    "definitions": (
                        definition(TargetScope.BASE),
                        definition(TargetScope.BASE),
                    ),
                }
            )

    def test_requires_complete_probability_criterion(self):
        complete = definition(TargetScope.BASE)
        for field in ("geography", "event_type", "threshold", "occurrence_rule"):
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, field):
                    TargetDefinition(**{**complete.__dict__, field: ""})

    def test_share_card_criterion_cannot_require_truncation(self):
        with self.assertRaisesRegex(ValueError, "120 characters"):
            TargetDefinition(
                **{
                    **definition(TargetScope.BASE).__dict__,
                    "threshold": "x" * 121,
                }
            )

    def test_scope_judgment_requires_range_assumptions_and_relationship(self):
        valid = ScopeJudgment(
            TargetScope.BROAD,
            0.09,
            0.15,
            ("includes limited clashes",),
            "superset of the base event",
        )
        self.assertEqual(valid.plausible_range, (0.09, 0.15))
        with self.assertRaisesRegex(ValueError, "assumptions"):
            ScopeJudgment(TargetScope.BROAD, 0.09, 0.15, (), "superset")
        with self.assertRaisesRegex(ValueError, "relationship"):
            ScopeJudgment(TargetScope.NARROW, 0.01, 0.03, ("major war only",), "")


if __name__ == "__main__":
    unittest.main()
