# Data-source registry

Use this registry to choose independent evidence, not to maximize provider count. Verify terms,
rate limits, schema versions, and timestamps before production use.

## Integrated

| Source | Access | Primary role | Main limitation |
|---|---|---|---|
| FRED graph CSV | Free, no key | Credit spreads, financial conditions, macro and common EIA energy series | Less metadata and API stability than keyed FRED web services |
| BLS Public Data API v1 | Free, no key with lower limits | CPI, employment, wages, producer prices | 25 daily queries; releases are revised |
| Eurostat Statistics API | Free, no key | EU inflation, labor, GDP, trade | Latest database only; save vintages for backtests |
| UCDP public CSV downloads | Free, no key | Versioned conflict reference classes | Full archive is downloaded and filtered locally; reporting thresholds, source bias, and publication lag |
| UCDP JSON API | Optional free token | Server-side filtering of the same versioned conflict history | Registration may be unavailable; do not block on it |
| World Bank Indicators API | Free, no key | Cross-country structural base rates | Annual and often substantially lagged |
| BIS Data API | Free, no key | Policy rates and credit gaps | Monthly/quarterly and revised |
| U.S. Treasury Fiscal Data | Free, no key | Yield curves and official exchange rates | Interpretation still requires term/risk-premium caveats |
| SEC EDGAR | Free, identifying User-Agent required | Public filings and reported insider transactions | Disclosure lag and non-informational transaction motives |
| CFTC COT | Free, no key | Reportable futures positioning | Weekly lag; categories are not expertise labels |
| U.S. EIA bulk downloads | Free, no key | Detailed petroleum, gas, production, and electricity datasets | Archives can be large; default 100 MB safety cap, streaming cache, explicit opt-in above cap; preserve vintages |
| U.S. EIA Open Data v2 | Optional free registration key | Small filtered energy queries | Revisions; JSON queries cap at 5,000 rows; preserve release vintages |
| OFAC Sanctions List Service | Free, no key; identifying User-Agent required | Verify current official designations and program tags | Current files are not history; a designation is an event, not a probability |
| ECB Data Portal API | Free, no key | Euro-area rates, money, credit, and bank balance sheets | SDMX keys are dataset-specific; releases can be revised |
| New York Fed Markets Data | Free, no key | SOFR, reference-rate distributions, repo and reverse-repo operations | Funding observations have policy/calendar effects and do not uniquely diagnose stress |
| UN Comtrade public preview | Free, no key, limited | Bilateral goods trade and concentration | Preview is restricted; classifications, estimates, revisions, and long reporting lags matter |
| UNHCR Refugee Data Finder API | Free, no key | Refugee, asylum-seeker, statelessness, and displacement observations | Administrative definitions, missingness, revisions, and reporting lag |
| HDX CKAN catalogue API | Free, no key | Discover public humanitarian datasets and resource metadata | Dataset quality, license, update cadence, and geographic coverage vary by publisher |
| ReliefWeb API v2 | Optional, pre-approved `appname` | Curated humanitarian reports and disaster context | Approval can be inaccessible; editorial/source selection bias; never make it a hard dependency |
| GDELT DOC 2.0 | Free, no key | Near-real-time media discovery and coverage intensity | Media volume and tone are not event incidence; rate limits and source composition vary |
| NOAA HMS daily fire points | Free, no key | Fire and thermal-anomaly context in the Americas | Regional coverage only (approximately 170°W–50°W, 14.6°N–72°N); no causal attribution |
| NASA FIRMS Area API | Optional free MAP_KEY | Global satellite fire and thermal-anomaly observations | Cloud/overpass/detection limits, false positives, and no causal attribution |

## Vetted next integrations

| Source | Access | Information gain | Integration priority |
|---|---|---|---|
| NOAA/NCEI and Open-Meteo | Free or free-token access | Weather and climate observations/forecasts | Medium for commodity and disaster questions |
| Metaculus API | Free crowd forecasts | Non-market comparison forecast | Medium; requires separate calibration |

## Selection rules

1. Add a source only when it supplies a new evidence role or latent factor.
2. Prefer official measurements and versioned historical datasets over scraped summaries.
3. Preserve release timestamps and vintages to prevent look-ahead bias.
4. Distinguish revised observations from information available at forecast time.
5. Treat media, satellite, sanctions, and humanitarian feeds as observations or context, not
   automatic probability inputs.
6. Require an out-of-sample gain over the current baseline before giving a new provider weight in
   a forecast model.
7. Prefer a no-key source when it supplies the same evidence role; ask for credentials only when
   the requested geography, granularity, latency, or server-side filtering requires them.
