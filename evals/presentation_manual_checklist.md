# Presentation manual checks

- Open a rendered report in current Chrome and Safari.
- At a desktop viewport, confirm the first screen is a two-column hero: conclusion and reading
  guide on the left; complete share card and save control on the right.
- Confirm the share card contains the event title, dictionary phrase, interval, 10×10 (100-dot)
  array, interval reading, permit/calibration label, report hash, and image-contained disclaimer.
  It must not contain “该盯什么”, revision indicators, or truncated monitoring prose. It must also
  retain the **有谱 Reckoner** lockup and
  **有依据的判断，白纸黑字的验证（Forecast on the record）** subtitle. It must not show a
  center-only probability.
- At 380 CSS pixels, confirm there is no horizontal overflow and the card appears immediately
  after the conclusion, before the multi-scope instrument and evidence dossier.
- Confirm target definitions, pathways, evidence, rival explanations, revision triggers, and
  uncertainty remain inline below the first screen; analyst disclosure stays in `<details>`.
- Click **保存为图片**. Confirm a 2160×2880 PNG downloads in both browsers.
- Open the PNG and confirm every card element, including the permit label, hash, and disclaimer,
  remains inside the image.
- Print or save as PDF and confirm the split hero and dossier are legible without action controls.
- Start `scripts/serve_reports.py`; confirm the index is newest-first, traversal requests return
  404, and the listener is `127.0.0.1`, never `0.0.0.0`.

## Current run record

- PASS — 1280×800 in-app Chromium: true two-column hero, complete card and save control above
  the dossier, no horizontal overflow, and no overlap between copy and card.
- PASS — 380×844 in-app Chromium: `scrollWidth == 380`; duplicate watch/meta content is hidden,
  the card begins at pixel 520, and the order is conclusion → share card → dossier.
- PASS — Card semantics: 4 solid + 4 half-tone + 92 quiet dots, permit state, report hash, and
  disclaimer retained; no monitoring list and no center-only probability.
- PASS — PNG rasterization produced a non-empty 440,866-byte Blob and constructed the
  `youpu-reckoner-card.png` download link.
- PENDING — Stable Chrome/Safari file download and print/PDF checks.
