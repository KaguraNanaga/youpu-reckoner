from __future__ import annotations

import unittest

from youpu_reckoner.providers.newyorkfed import (
    NewYorkFedProvider,
    NewYorkFedRateQuery,
    NewYorkFedRepoQuery,
)


RATE_PAYLOAD = {
    "refRates": [{
        "effectiveDate": "2026-07-23",
        "type": "SOFR",
        "percentRate": 3.64,
        "volumeInBillions": 2971,
        "percentPercentile1": 3.58,
        "percentPercentile25": 3.62,
        "percentPercentile75": 3.70,
        "percentPercentile99": 3.72,
        "revisionIndicator": "",
    }]
}
REPO_PAYLOAD = {
    "repo": {"operations": [{
        "operationId": "RP 072426 26",
        "operationDate": "2026-07-24",
        "operationType": "Reverse Repo",
        "operationMethod": "Fixed Rate",
        "totalAmtSubmitted": 675000000,
        "totalAmtAccepted": 675000000,
        "participatingCpty": 2,
        "acceptedCpty": 2,
        "lastUpdated": "2026-07-24 13:15:45",
        "details": [{"securityType": "Treasury", "percentAwardRate": 3.50}],
    }]}
}


class FakeJsonClient:
    def __init__(self, payload):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_json(self, url: str, *, params=None):
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class NewYorkFedProviderTests(unittest.TestCase):
    def test_parses_sofr_rate(self):
        fake = FakeJsonClient(RATE_PAYLOAD)
        result = NewYorkFedProvider(http_client=fake).get_reference_rates(
            NewYorkFedRateQuery("sofr", count=2)
        )
        self.assertAlmostEqual(result.rates[0].percent_rate or 0.0, 3.64)
        self.assertEqual(result.rates[0].volume_billions, 2971)
        self.assertTrue(fake.calls[0][0].endswith("/secured/sofr/last/2.json"))

    def test_builds_date_search(self):
        fake = FakeJsonClient(RATE_PAYLOAD)
        NewYorkFedProvider(http_client=fake).get_reference_rates(NewYorkFedRateQuery(
            "effr", start_date="2026-01-01", end_date="2026-01-31"
        ))
        url, params = fake.calls[0]
        self.assertTrue(url.endswith("/unsecured/effr/search.json"))
        assert params is not None
        self.assertEqual(params["startDate"], "2026-01-01")

    def test_parses_repo_operations(self):
        fake = FakeJsonClient(REPO_PAYLOAD)
        result = NewYorkFedProvider(http_client=fake).get_repo_operations(
            NewYorkFedRepoQuery("reverserepo", "fixed", 3)
        )
        operation = result.operations[0]
        self.assertEqual(operation.accepted_counterparties, 2)
        self.assertEqual(operation.details[0]["securityType"], "Treasury")
        self.assertTrue(fake.calls[0][0].endswith(
            "/rp/reverserepo/fixed/results/last/3.json"
        ))


if __name__ == "__main__":
    unittest.main()
