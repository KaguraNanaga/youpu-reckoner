"""OFAC Sanctions List Service provider for current-list verification."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol
from xml.etree import ElementTree

from youpu_reckoner.http import CurlTextClient, TextHttpClient

from .base import ProviderParseError, SignalProvider

OFAC_EXPORT_BASE_URL = (
    "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports"
)
OFAC_EXPORTS = {
    "sdn": "SDN.XML",
    "consolidated": "CONSOLIDATED.XML",
}


class OfacHttpClient(TextHttpClient, Protocol):
    pass


@dataclass(frozen=True)
class OfacListQuery:
    list_name: str = "sdn"
    program: str | None = None
    search: str | None = None
    limit: int | None = None


@dataclass(frozen=True)
class OfacEntry:
    uid: str
    full_name: str
    entry_type: str | None
    programs: tuple[str, ...]
    remarks: str | None


@dataclass(frozen=True)
class OfacListResult:
    list_name: str
    published_date: str | None
    entries: tuple[OfacEntry, ...]


@dataclass(frozen=True)
class OfacProgramChange:
    uid: str
    full_name: str
    before_programs: tuple[str, ...]
    after_programs: tuple[str, ...]


@dataclass(frozen=True)
class OfacListChanges:
    list_name: str
    before_published_date: str | None
    after_published_date: str | None
    added: tuple[OfacEntry, ...]
    removed: tuple[OfacEntry, ...]
    program_changes: tuple[OfacProgramChange, ...]


def diff_ofac_lists(
    before: OfacListResult,
    after: OfacListResult,
) -> OfacListChanges:
    """Compare preserved current-list snapshots by OFAC's stable UID."""

    if before.list_name != after.list_name:
        raise ValueError("OFAC snapshots must use the same list_name")
    before_by_uid = {entry.uid: entry for entry in before.entries if entry.uid}
    after_by_uid = {entry.uid: entry for entry in after.entries if entry.uid}
    added = tuple(
        entry for uid, entry in after_by_uid.items() if uid not in before_by_uid
    )
    removed = tuple(
        entry for uid, entry in before_by_uid.items() if uid not in after_by_uid
    )
    program_changes = tuple(
        OfacProgramChange(
            uid=uid,
            full_name=after_by_uid[uid].full_name,
            before_programs=before_by_uid[uid].programs,
            after_programs=after_by_uid[uid].programs,
        )
        for uid in sorted(before_by_uid.keys() & after_by_uid.keys())
        if set(before_by_uid[uid].programs) != set(after_by_uid[uid].programs)
    )
    return OfacListChanges(
        list_name=before.list_name,
        before_published_date=before.published_date,
        after_published_date=after.published_date,
        added=added,
        removed=removed,
        program_changes=program_changes,
    )


def _element_text(parent: ElementTree.Element, path: str) -> str | None:
    element = parent.find(path)
    if element is None or element.text is None:
        return None
    value = element.text.strip()
    return value or None


class OfacProvider(SignalProvider):
    provider_id = "ofac"
    display_name = "U.S. Treasury OFAC Sanctions List Service"
    capabilities = ("sanctions_verification", "official_designations")

    def __init__(self, http_client: OfacHttpClient | None = None):
        # OFAC's SLS currently closes TLS handshakes from Python/OpenSSL clients in
        # some environments. curl succeeds against the same official endpoint.
        self.http_client = http_client or CurlTextClient()

    def get_list(self, query: OfacListQuery = OfacListQuery()) -> OfacListResult:
        list_name = query.list_name.strip().lower()
        if list_name not in OFAC_EXPORTS:
            raise ValueError("list_name must be 'sdn' or 'consolidated'")
        if query.limit is not None and query.limit <= 0:
            raise ValueError("limit must be positive")
        payload = self.http_client.get_text(
            f"{OFAC_EXPORT_BASE_URL}/{OFAC_EXPORTS[list_name]}"
        )
        return self._parse(list_name, payload, query=query)

    def _parse(
        self,
        list_name: str,
        payload: str,
        *,
        query: OfacListQuery,
    ) -> OfacListResult:
        try:
            root = ElementTree.fromstring(payload)
        except ElementTree.ParseError as exc:
            raise ProviderParseError("OFAC response is not valid XML") from exc

        published_date = _element_text(
            root, ".//{*}publshInformation/{*}Publish_Date"
        ) or _element_text(root, ".//{*}publishInformation/{*}Publish_Date")
        program_filter = (query.program or "").strip().casefold()
        search_filter = (query.search or "").strip().casefold()
        entries: list[OfacEntry] = []
        for raw in root.findall(".//{*}sdnEntry"):
            first_name = _element_text(raw, "{*}firstName") or ""
            last_name = _element_text(raw, "{*}lastName") or ""
            full_name = " ".join(part for part in (first_name, last_name) if part).strip()
            programs = tuple(
                element.text.strip()
                for element in raw.findall("./{*}programList/{*}program")
                if element.text and element.text.strip()
            )
            if program_filter and all(
                program.casefold() != program_filter for program in programs
            ):
                continue
            if search_filter and search_filter not in full_name.casefold():
                continue
            entries.append(
                OfacEntry(
                    uid=_element_text(raw, "{*}uid") or "",
                    full_name=full_name,
                    entry_type=_element_text(raw, "{*}sdnType"),
                    programs=programs,
                    remarks=_element_text(raw, "{*}remarks"),
                )
            )
            if query.limit is not None and len(entries) >= query.limit:
                break
        return OfacListResult(
            list_name=list_name,
            published_date=published_date,
            entries=tuple(entries),
        )
