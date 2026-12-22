# F7: a read-only share link for the client

Status: built 22 December 2026 (planned the same day by the planner agent); owner check P waits. Item 7 of [plan-real-world-acceptance.md](plan-real-world-acceptance.md) §3b; also item 10 of [plan-ui-refinement.md](plan-ui-refinement.md) ("Share a report link").

Goal: a tester makes a link to a run's client report, or to a release comparison, and sends it to the client. The client opens it in any browser without a PerfAgent account. The link shows only what the F4 client report shows. It expires, can be revoked, and every create, revoke and open is recorded in the activity log.

## What exists

- **Client report (F4).** `GET /api/runs/{run_id}/summary?client=` serves `analyzer/client_summary.py` through `_client_report_inputs()` and `_client_report_html()` in `api/app.py`, with its own policy `SUMMARY_POLICY`. Hostname only; no headers, bodies, data, logs or script. It does put the run id in a `title` attribute.
- **Full report** `/api/runs/{run_id}/report/download` takes `logs` and `samples`, so it is not safe to share.
- **Release comparison.** `GET /api/projects/{id}/release-timeline` returns `analyzer/release_timeline.build_timeline()`, which includes `plan_id` and `run_id`.
- **Access.** `WorkspaceAccess` (`api/access.py`) refuses every hosted request without gateway headers except `PUBLIC_PAGES` and assets. `enforce_project_access` checks only `/api/` routes.
- **Tenancy trap.** `tenancy._request_org()` gives an anonymous request the `local` organization even in managed mode.
- **Token precedent.** Invitations and CI publishers use `secrets.token_urlsafe(32)`, store only sha256 hex, compare with `compare_digest`.
- **Headers.** `BrowserWriteProtection` always overwrites `Referrer-Policy` with `same-origin`; sets the default CSP only when none is set.
- **Rate limits** (`api/rate_limits.py`) count only non-GET `/api/` requests, per person, in-process.
- **Deletion.** No route deletes one run. Project delete removes child rows explicitly. Organization purge deletes every `TenantMixin` table. `OrganizationRow.deletion_after` marks a scheduled deletion.
- **Latest migration:** `0027_data_file_stats`. RLS policy as in `0019_approved_targets`.

## Decisions (v1)

- **Two kinds of link.** `run`: the F4 client report. `releases`: a new client page, "Release comparison", for one project and environment. The full technical report, logs, JSON and PDF are never shared; the client can print to PDF.
- **Privacy (F4 rules plus).** No run, plan, project or org ids in the page; neutral `<title>` ("Performance report"); no Open Graph tags; `noindex`.
- **Snapshot, not live.** The page is rendered once at creation and stored on the link row (≤1.5 MB). Branding is frozen. A `render_version` column lets a later privacy fix turn old snapshots off. For newer results, make a new link.
- **Token.** `secrets.token_urlsafe(32)` (43 characters). Only sha256 hex is stored, unique index. The link is shown once. Anything not matching `[A-Za-z0-9_-]{43}` is a 404 before the database.
- **Expiry.** 1, 7, 30 or 90 days; default 30; no "never".
- **Revocation** sets `revoked_at` and clears the stored HTML. Expired HTML is cleared when the link is next listed or opened.
- **Limits.** At most 50 active links per project.
- **Who.** Create and revoke: project editor. List: viewer. Org admins can turn sharing off with `limits_json["share_links"] = false`. The demo hides the Share button. Only finished runs can be shared (409 otherwise).
- **Audit.** `share.created`, `share.revoked`; `share.opened` at most once per link per hour, actor "client link", no IP stored. Never the token.
- **Open counts.** `view_count` and `last_opened_at`, written at most once a minute per link; approximate because link scanners open links too.
- **Public route `GET /share/{token}`**, outside `/api/`:
  - `WorkspaceAccess` lets GET and HEAD on exactly `^/share/[A-Za-z0-9_-]{43}$` through.
  - Lookup in `unscoped()`, then checks: organization exists, not scheduled for deletion, sharing on; source run (or project) still exists. Writes run inside `organization(link.org_id)`.
  - Headers: `Cache-Control: no-store, private`; `X-Robots-Tag: noindex, nofollow, noarchive`; `Referrer-Policy: no-referrer` (`BrowserWriteProtection` keeps a route's own policy); CSP = `SUMMARY_POLICY` + `frame-ancestors 'none'`.
  - **Uniform 404** for unknown, malformed, expired, revoked, source deleted, organization being deleted, sharing off and local mode: same body and headers.
  - Rate limit by client IP: 30 a minute per IP, 120 a minute per link; 429 with Retry-After.
  - The token is redacted as `/share/…` in access logs.
- **Hosted only.** Local mode answers only on localhost, so a link cannot reach a client. Create returns 403 with "Share links work in hosted PerfAgent. Here, send the Client report (HTML or PDF) file."; `/share/*` is the uniform 404; the UI explains this.
- **API** (`api/share_links.py`): `POST /api/projects/{project_id}/share-links` (editor; `{kind, run_id?, environment?, client_name? ≤80, expires_days}`, returns `path` once); `GET …/share-links?run_id=` (viewer, metadata only); `DELETE …/share-links/{link_id}` (editor).
- **Release comparison page** (`analyzer/release_comparison.py`): deterministic, no AI; one environment, latest 6 releases; per test p95, error rate, throughput and change from the previous release; same branding header, print styles and policy as the client report.

## Batches

| # | Batch | Status |
| --- | --- | --- |
| 1 | Storage and snapshot: migration `0028_share_links`, `ShareLinkRow`, token and expiry rules, share-mode render (neutral title, no ids), shared client-report helpers, project delete removes links | Done |
| 2 | Management API: create, list, revoke; roles; local-mode 403; the demo hides the button; 50-link cap; org switch; audit; docs entries | Done |
| 3 | Public route `/share/{token}`: public path, IP rate limit, headers, uniform 404, org-scoped writes, throttled counter and open audit, token redacted in logs | Done |
| 4 | Release comparison page and the `releases` kind | Done |
| 5 | UI (Share with client dialog in the report header and on the release timeline, Client links panel in project settings), docs, smoke check, build | Done |

### Security tests (batch 3 is the gate)

- Byte-identical 404 for every refusal reason.
- The public path stays narrow: `/share/<token>/x`, encoded traversal, POST, and 42 or 44 characters are not public; `/api/` without gateway headers is still 401.
- Organization isolation: counters and audit land in the link's organization, never `local`; another org cannot list or revoke.
- Roles: viewer cannot create or revoke.
- Headers present; neutral title; 429 after 30 a minute; the token is not in logs; expiry 0 or 91 refused.

## Out of scope

- Sharing the full technical report, logs, JSON or the dashboard.
- Live links.
- Password-, PIN- or email-restricted links.
- Copying a link again later (needs the F8 secret store).
- Notifying the tester on open.
- Links in local mode, through tunnels or LAN exposure.
- A rate-limit store shared across processes.
- Custom domains, QR codes, server-made PDF.

## Risks

- First public data route in hosted mode: exact regex, GET/HEAD only, outside `/api/`, bypass tests.
- Anonymous default organization is `local`: every write runs in an explicit organization context, with a test.
- Token in the URL: log redaction, `no-referrer`, neutral title, short expiry, revoke, org off switch.
- Snapshots keep HTML: `render_version` can retire them.
- Gateway must pass `/share/*` without sign-in (documented in operations; owner check).
- Behind a proxy without forwarded IPs, all clients share one rate bucket (documented).

## Open questions (defaults used)

1. Local mode links? No, hosted only.
2. Expiry? 30 days default, 90 max.
3. Who creates? Project editors.
4. Show once or copy later? Once.
5. Snapshot or live? Snapshot.
6. Full report shareable? No.
7. Org-wide off switch? Yes, on by default.
8. Release comparison scope? One environment, latest 6 releases.
9. Creator leaves? Links stay; editors can revoke.
10. Notify on open? No; counts in the list.
11. Limits? 50 links per project; 30 opens/min per IP, 120 per link.
