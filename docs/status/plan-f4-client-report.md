# F4: a client-ready report (logo, PDF, executive summary)

Status: in progress (planned 21 December 2026 by the planner agent). Item 4 of [plan-real-world-acceptance.md](plan-real-world-acceptance.md) §3b.

Goal: from any saved run, a tester can give the client a branded document. Page 1 is an executive summary a non-technical reader understands in a minute; page 2 has the supporting details. It comes as HTML that prints to PDF in any browser, and as a one-click PDF in local mode. The full technical HTML report gets the same logo and header. Projects without branding look exactly as before.

## What exists

- **Client summary (G5).** `analyzer/client_summary.py` is served by `GET /api/runs/{run_id}/summary?client=`.
  - It has its own policy, which allows `img-src data:` and the print script by hash.
  - It is laid out for A4 print and is deterministic.
  - It has no branding.
- **Full report:** `analyzer/report.py`, served by `/api/runs/{run_id}/report/download`.
- **Inputs:** evidence comes from `report_evidence()`, findings from `diagnostics.findings` and the release decision from `release_readiness()`.
- **Chrome** is found with `runner/browser_binary.find_browser()`.

## Decisions (v1)

- **Branding per project.** It is stored in `settings_json` under the reserved key `report_branding`, so the project form keeps it and project lists do not return it. Its shape:
  - `company_name`, `prepared_by`, `client_name` (each up to 80 characters);
  - `footer` (up to 200);
  - `accent` (`#rrggbb`, at least 4.5:1 contrast on white);
  - `logo`.
- **Logo.**
  - PNG or JPEG only. SVG, GIF and WebP are refused.
  - At most 100 KB, and 16–2000 px on each side.
  - Checked by hand: the PNG chunk CRCs and IHDR, with animated PNGs refused; the JPEG markers up to SOF and the end marker.
  - Metadata is removed: PNG text, EXIF and time chunks; JPEG APP1–APP15 and comments.
  - It is embedded only as a data URL, built from bytes that are checked again.
- **Routes:**
  - `GET /api/projects/{id}/report-branding` (viewer);
  - `PUT` on the same path (editor);
  - `POST` and `DELETE` on `…/logo` (editor).
  - Each change is audited. They work in hosted mode.
- **Executive summary.** `client_summary.py` grows into page 1 and page 2. Page 1 has:
  - the header with logo, company, "Prepared for" and "Prepared by";
  - the question;
  - the verdict, with a release line only when the decision is ready or blocked, and a caution when the load machine was the bottleneck;
  - up to 5 key numbers, each with its rule and Met or Not met;
  - up to 3 findings;
  - what was tested (hostname only, environment, release, run date, load, regions);
  - a recommendation.

  Page 2 has the details. It is deterministic, uses no AI and takes `generated_at` for tests.
- **Privacy.**
  - The page shows the hostname only, and endpoint names are cut at `?`.
  - It never shows headers, bodies, data values, logs or the script.
- **Full report:** `render_report_html(..., branding=None)` gives exactly today's output. With branding it adds a header bar and accent, and adds `img-src data:` to the policy only when there is a logo.
- **PDF:** headless Chrome, local mode only, at `GET /api/runs/{run_id}/summary.pdf`.
  - It renders the summary without its print script and runs `--print-to-pdf` in a temporary profile, never with `--no-sandbox`.
  - The process group is killed on timeout. Output must start with `%PDF-` and be at most 15 MB. One PDF is made at a time (429 when busy).
  - Hosted mode returns 403, and no Chrome returns 409, both pointing to the browser's Print or save as PDF. A Chrome failure returns 502.

## Batches

| # | Batch | Status |
| --- | --- | --- |
| 1 | Branding contract and logo checks (`analyzer/branding.py`) | Done |
| 2 | Storage and routes | Done |
| 3 | Executive summary page | Done |
| 4 | Branding in the full HTML report | Done |
| 5 | PDF (`analyzer/pdf.py`, `/summary.pdf`) | Done |
| 6 | UI (Project settings branding panel, Download menu), docs, build | Done |

## Out of scope

- An organization-wide brand.
- A PDF of the full technical report.
- PDFs made on the server in hosted mode.
- AI wording.
- Custom fonts or cover pages.
- Report snapshots: a later logo change shows on old runs.
- Share links (F7).

## Risks

- Chrome's flags change between versions; the real-Chrome test catches breakage.
- On Windows only the main Chrome process is killed on timeout.
- Page 1 can overflow A4. Text length caps keep it to one page, and the real-PDF test checks for two pages.
- A logo adds up to about 135 KB to project settings.

## Open questions for the owner (defaults used until answered)

1. Whose logo is it? Default: one logo per project, "Logo on client reports"; "Prepared for" names the client.
2. Should there be an organization-wide brand? Default: no.
3. Should hosted mode make PDFs on the server? Default: no, the browser prints.
4. Should the full technical report get a PDF button? Default: no.
5. Show "No release decision yet"? Default: hide it.
6. A default confidentiality footer? Default: empty, with a placeholder.
7. Are 100 KB and 2000 px the right logo limits? Default: yes.
