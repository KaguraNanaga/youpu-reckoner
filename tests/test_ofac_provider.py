from __future__ import annotations

import unittest

from youpu_reckoner.providers.ofac import (
    OfacEntry,
    OfacListQuery,
    OfacListResult,
    OfacProvider,
    diff_ofac_lists,
)


SAMPLE_XML = """<?xml version="1.0" encoding="utf-8"?>
<sdnList xmlns="https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/XML">
  <publshInformation><Publish_Date>07/24/2026</Publish_Date></publshInformation>
  <sdnEntry>
    <uid>100</uid><firstName>ALPHA</firstName><lastName>ENTITY</lastName>
    <sdnType>Entity</sdnType>
    <programList><program>TEST</program><program>SECOND</program></programList>
    <remarks>Example only</remarks>
  </sdnEntry>
  <sdnEntry>
    <uid>101</uid><lastName>BETA BANK</lastName><sdnType>Entity</sdnType>
    <programList><program>OTHER</program></programList>
  </sdnEntry>
</sdnList>
"""


class FakeTextClient:
    def __init__(self, payload: str = SAMPLE_XML):
        self.payload = payload
        self.calls: list[tuple[str, dict | None]] = []

    def get_text(self, url: str, *, params=None) -> str:
        self.calls.append((url, dict(params) if params else None))
        return self.payload


class OfacProviderTests(unittest.TestCase):
    def test_parses_namespaced_current_list(self):
        result = OfacProvider(http_client=FakeTextClient()).get_list()
        self.assertEqual(result.published_date, "07/24/2026")
        self.assertEqual(len(result.entries), 2)
        self.assertEqual(result.entries[0].full_name, "ALPHA ENTITY")
        self.assertEqual(result.entries[0].programs, ("TEST", "SECOND"))

    def test_filters_program_and_search(self):
        fake = FakeTextClient()
        result = OfacProvider(http_client=fake).get_list(OfacListQuery(
            list_name="consolidated",
            program="OTHER",
            search="bank",
            limit=1,
        ))
        self.assertEqual(result.entries[0].uid, "101")
        self.assertTrue(fake.calls[0][0].endswith("/CONSOLIDATED.XML"))

    def test_rejects_invalid_xml(self):
        with self.assertRaises(Exception):
            OfacProvider(http_client=FakeTextClient("not xml")).get_list()

    def test_diffs_preserved_snapshots_by_uid_and_program(self):
        old_a = OfacEntry("100", "ALPHA", "Entity", ("OLD",), None)
        removed = OfacEntry("101", "REMOVED", "Entity", ("OTHER",), None)
        new_a = OfacEntry("100", "ALPHA", "Entity", ("NEW",), None)
        added = OfacEntry("102", "ADDED", "Entity", ("OTHER",), None)
        changes = diff_ofac_lists(
            OfacListResult("sdn", "07/01/2026", (old_a, removed)),
            OfacListResult("sdn", "07/24/2026", (new_a, added)),
        )
        self.assertEqual(changes.added, (added,))
        self.assertEqual(changes.removed, (removed,))
        self.assertEqual(changes.program_changes[0].before_programs, ("OLD",))
        self.assertEqual(changes.program_changes[0].after_programs, ("NEW",))


if __name__ == "__main__":
    unittest.main()
