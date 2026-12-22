# QA-E: security, API contract and negative tests, hosted mode and F7 share links

Date: 2026-12-22. Tester: QA-E agent. Build: `develop` at 1d1e7db.
Local mode: http://127.0.0.1:8091, a throw-away instance. Hosted mode: FastAPI TestClient in-process against throw-away SQLite files `scratchpad/qa/area-e/hosted-<n>.db`. Every script printed and asserted the engine URL before it wrote anything. No servers were started, `.env` was not touched and nothing was committed.

Scripts and raw output are in `scratchpad/qa/area-e/`:
- `harness.py`: hosted harness
- `f7.py`: share links
- `roles.py`, `roles_out.txt`: roles, cross-org access, invitations, export, deletion
- `rl.py`: rate limits and logs
- `secrets_h.py`: secret sentinels
- `ssrf_h.py`: SSRF
- `admin_local.py`: admin token
- `fuzz.py`, `fuzz_out.json`: API fuzzing
- `inj.py`, `gen_*.txt`: script injection
- `paths.py`: file names
- `seed_xss*.py`, `xss_browser.cjs`, `page_*.html`: XSS
- `docs_browser.cjs`: /docs check

## 1. Summary

The security work holds up well. I found no stored XSS, script injection, cross-organization access, SSRF in hosted mode, secret leak or F7 bypass.

- **F7 share links:**
  - Only the token's hash is stored, and the link is shown once.
  - Headers are correct.
  - The 404 is byte-identical for unknown, revoked, sharing off, project deleted and organization scheduled for deletion.
  - Another organization cannot list or revoke a link.
  - A viewer cannot create or revoke.
  - The rate limit (30 a minute per address) works.
  - The token is hidden in the access log and audit.
  - The snapshot contains no ids and escapes every injected field.
- **Local fuzz:** 487 malformed or negative requests across every `/api/` route in openapi.json gave 0 errors (500s).

Findings, all reproduced: 0 critical, 0 high, 1 medium, 4 low, 3 info.

| ID | Severity | Mode | Title |
|---|---|---|---|
| E-1 | Medium | Hosted | Invitation tokens are bearer credentials by default: anyone holding the token can accept when the gateway sends no email (`PERFAGENT_INVITATIONS_REQUIRE_EMAIL` defaults to false) |
| E-2 | Low | Hosted | The organization export claims secrets are removed, but redaction misses `api_key`, `Authorization`, `cookie` and similar keys |
| E-3 | Low | Local (when `ADMIN_API_TOKEN` is set) | `/api/admin/dashboard` returns 500 for a non-ASCII `X-PerfAgent-Admin` header |
| E-4 | Low | Hosted | Viewers can call AI routes such as `POST /api/scripts/explain` and spend the organization's AI budget |
| E-5 | Low | Both | `/docs` (Swagger UI) is blank: the app's own CSP blocks its CDN script, CSS and inline script. `/legacy` loses its Google Fonts the same way |
| E-6 | Info | Both | Gatling export passes `#{...}` (Gatling EL) through literally from plan text |
| E-7 | Info | Hosted | Share-link `expires_days` accepts `true` (meaning 1 day) and `"7"` |
| E-8 | Info | Hosted | Malformed `/share/...` paths answer with the gateway's 401 JSON, not the uniform 404 page |

## 2. Test matrix

| Area | Test | Result | Evidence |
|---|---|---|---|
| Headers | Pages `/`, `/workspace`, `/docs`, `/legacy`: CSP, XFO DENY, nosniff, Referrer-Policy, Permissions-Policy, COOP, CORP | Pass (`/legacy` uses the legacy CSP with `unsafe-inline` by design) | curl headers |
| Headers | JSON `/api/*`, including 404s: `Cache-Control: no-store` | Pass | curl |
| Headers | Downloads (report HTML, summary PDF): Content-Disposition, nosniff, no-store; file name sanitised from an XSS test name | Pass | curl |
| Headers | `/share/<tok>`, 200 and 404: no-store private, X-Robots-Tag, no-referrer, CSP with frame-ancestors none | Pass | f7.py, curl |
| Headers | CORS: no `Access-Control-Allow-Origin` for a foreign origin; preflight 405 | Pass | curl |
| Write protection | POST with `Origin: https://evil.example`, `Origin: null`, two Origin headers, `Sec-Fetch-Site: cross-site` or `same-site` with no Origin, text/plain CSRF | Pass (403 each) | curl |
| DNS rebinding | Host `evil.example`, `127.0.0.1.nip.io`, `localhost.evil.example`, `0.0.0.0`, `127.1`, `2130706433`, empty: 400. Host `[::1]`, `LOCALHOST`, `localhost.`: 200 (loopback) | Pass | curl |
| WebSocket | No app WebSocket routes. Hosted WebSocket closes with 1008 | Pass | roles.py |
| XSS | Project, test, release, environment and branding fields (company, client, footer, prepared_by) with `<i class=qaexss>`, `<img onerror>`, `<script>`, viewed in SPA pages `/projects`, project, test, run, runs, release timeline, settings, `/activity`, `/workspace`, `/legacy` | Pass: 0 injected elements, 0 JS flags, 0 dialogs | xss_browser.cjs |
| XSS | Client report (`?client=` XSS), full report download, report with logs and samples, share snapshot (run and releases), release timeline JSON | Pass (escaped) | page_*.html, share_page.html |
| XSS | SVG logo with script (also sent as `image/png`), HTML logo | Pass (415, PNG or JPEG only) | seed_xss2.py |
| Script injection | 13 payloads (quote breaks, newline, backtick, `${}`, `${__groovy()}`, `${__javaScript()}`, Scala `"""`, `randomFrom`, XML close, `*/`, `#{}`) in test, journey and step names, path, header key and value, query, body key and value, raw body; rendered to k6, Gatling, JMeter and Locust | Pass. k6 passes `node --check` with the marker only inside strings. Locust is tokenized and compiled with no marker in code. JMeter XML parses and `$` becomes `${__char(36)}`. Gatling identifiers are sanitised (but see E-6) | inj.py, gen_*.txt |
| Path traversal | Data-file names `../`, `..\`, absolute, `C:\`, NUL, reserved `loadtest.js`, 300 characters: rejected. `script_filename` traversal: rejected. Multipart upload named `../../etc/passwd`: 4xx | Pass (`.env`, `-rf.csv` and U+202E are accepted; see hardening) | paths.py, fuzz |
| SSRF, local | try-request with `file://`, `gopher://` or credentials in the URL: 422. Explore with `file://`: UnsupportedProtocol. `request-preview` with `file://`: 422. Metadata IP is attempted (local mode, by design) | Pass | curl |
| SSRF, hosted | try-request, explore, request-preview, preflight, git scan, jenkins status: 403. Approved targets: http refused. https with 169.254.169.254, `::ffff:` mapped, 127.0.0.1, localhost, `localhost.`, hex, decimal, `127.1`, `0.0.0.0`, `::1`, `::`, 10/8, fd00::/8, 100.64/10 and `foo.localhost` are all refused at verify ("resolves to a private or internal address") | Pass | ssrf_h.py |
| Secrets | Hosted, with sentinel AI keys, admin token, GitHub token, Prometheus token and gateway secret: 152 GETs (every GET route, with and without an org header). Sentinels found in bodies and headers: 0 | Pass | secrets_h.py |
| Secrets | Organization export | **Fail: E-2** | roles_out.txt |
| Secrets | Admin token: missing token gives 403, wrong token 403, right token 200; non-ASCII token | **500: E-3** | admin_local.py |
| API negative | 487 requests: every route in openapi.json with unknown ids, no body, `{}`, schema-typed wrong values, broken JSON, a JSON array, bad query types | Pass: 0 errors. Results: 349 × 422, 70 × 404, 18 × 400, 4 × 409, 1 × 403, 1 × 415, 44 × 200 | fuzz_out.json |
| API negative | 30 MB JSON body: 422 in 0.13 s. 100k-deep nested JSON: 400. 60 MB upload: 413. NUL in a name: stored and stripped | Pass | curl |
| Rate limits | Invitation accept: 11th request gets 429 with `Retry-After: 6`. AI: 31st gets 429. Share opens: 31st per address gets 429 with Retry-After and a narrow CSP, a different address still gets 200, and `X-Forwarded-For` is ignored | Pass | rl.py |
| Gateway | No headers: 401. Wrong secret: 401. Assurance not `mfa`: 403. Duplicate subject: 401. Two emails: 401. Unknown subject: onboarding only (403) | Pass | f7.py, roles.py |
| Roles (viewer, member, admin, owner) | 22 routes. Examples: PUT project 404/200/200/200; branding 404/200/200/200; invitations 403/403/200/200; sharing 403/403/200/200; limits and export owner only; AI settings, ai-cache, targets and timings admin+; explore and POST /api/projects 403 for all | Pass (except E-4) | roles_out.txt |
| Cross-organization | Org A owner with org A header on org B's project, plan or run ids (dashboard, plan, summary, download, saved-report, `?project_id` lists, PUT, DELETE, share-links, release-timeline): all 404. Org header for an org the person is not in: 404 | Pass | roles.py |
| Invitations | Reuse: 404. Expired: 404. Wrong email: 403. Member inviting: 403. Admin inviting an owner: 403. Another org revoking: 404. Admin demoting an owner: 403. Admin self-promoting: 403. Demoting the last owner: 409. No email header: **accepted (E-1)** | Mixed | roles.py |
| Org deletion | Non-owner: 403. Without the slug: 422. Scheduled: share links become the uniform 404 and creating a link gives 403. Cancel by admin: 403 | Pass | f7.py, roles.py |
| F7 | Create as viewer: 404. Create as member: 200. `path` shown once, only the sha256 stored, row in the right org. List as viewer: no token or path. Expiry 0, 91, -1, 7.5 and null rejected. Bad kind, missing run, other org's run, blank environment, client name over 80: 4xx. Unknown project: 404 | Pass (E-7) | f7.py |
| F7 | Public page: 200, title "Performance report", no project, plan, run or org id; XSS in project, branding, client and release escaped; one hashed `<script>` only. HEAD: 200 with empty body | Pass | share_page.html, share_releases.html |
| F7 | Path tricks: 42 and 44 characters, `/x` suffix, trailing `/`, `%2F`, `..`, `%2e%2e`, `//share`: not public (401). POST and OPTIONS: 401. Swapped case: uniform 404. `?a=1`: 200 (fine) | Pass (E-8) | f7.py |
| F7 | Uniform 404, same bytes and headers: unknown, swapped case, revoked, sharing off, project deleted (the link row is deleted too), org scheduled for deletion | Pass | f7.py |
| F7 | Sharing off switch: member 403, owner 200, re-enable restores the link | Pass | f7.py |
| F7 | Token in logs: uvicorn access filter rewrites to `/share/…?x=1`; no app log record or audit row has the token; audit rows land in the link's org | Pass | rl.py |
| Dependencies | `npm audit --omit=dev --prefix frontend`: 0 vulnerabilities. `pip-audit` is not installed | Pass / not run | |

## 3. Findings

### E-1 Invitation tokens are bearer credentials by default (Medium, hosted)

- **Rating:** Medium. AV:N, AC:H (needs a leaked or forwarded link), PR:L (any signed-in gateway user), UI:N. Confidentiality and integrity impact is high: the invited role can be admin, which can invite others and read everything.
- **Steps (roles.py):**
  1. Owner invites `Dana@x.com` with role admin.
  2. Subject `eve2` signs in through the gateway with no `X-PerfAgent-Email` header and posts the token to `/api/invitations/accept`.
  3. The response is 200, and eve2 is now an admin of acme.
  4. The real Dana then gets 404 ("not valid"). A request with a different email header correctly gets 403.
- **Expected:** In managed mode, an invitation is tied to the invited address. Review-2026-12 finding 15 was recorded as fixed.
- **Actual:** The binding only applies when the gateway sends an email. `perfagent_invitations_require_email` defaults to `False` (`config.py:122`), and `accept_invitation` skips the check when `signed_in_email is None` (`api/organizations.py:297-306`).
- **Fix:**
  - Default to `True` in managed mode, or refuse to start managed mode without it unless the owner explicitly opts out.
  - At minimum, warn in `/api/health` or the admin UI.
  - Optionally cap the roles an email-less acceptance can receive (for example viewer only).

### E-2 Organization export misses secret-looking keys (Low, hosted)

- **Rating:** Low. Owner-only download of the organization's own data, but the export says "Tokens, secrets, passwords and credentials are removed from this export", and the file is likely to be shared or stored.
- **Steps:** Store a project `settings_json` of `{"apm": {"api_key": "SECRET-APM-123", "token": "SECRET-TOK-456"}}`, then `GET /api/organization/export` as owner.
- **Actual:** `SECRET-APM-123` is in the export and `token` is removed. The same applies to keys such as `Authorization`, `apikey`, `cookie` and `session` in stored plan headers.
- **Cause:** `_SECRET_KEY = r"token|secret|password|credential|private_key"` (`api/organizations.py:375`). Real APM keys are sealed (`sealed_credential`), so the practical risk is mostly plan headers and bodies.
- **Fix:** Reuse `guardrails.redaction.is_secret_key` and the value detectors (Bearer, AWS, GitHub and similar) for the export, and redact header values by name (Authorization, Cookie, X-Api-Key).

### E-3 Admin dashboard returns 500 for a non-ASCII admin header (Low, local when `ADMIN_API_TOKEN` is set)

- **Steps (admin_local.py):** With `ADMIN_API_TOKEN` set, send `GET /api/admin/dashboard` with header `X-PerfAgent-Admin: \xe9` (or UTF-8 `é`).
- **Actual:** 500 Internal Server Error. The right token gets 200; a wrong ASCII token gets 403.
- **Cause:** `secrets.compare_digest(configured, x_perfagent_admin or "")` on `str` raises TypeError for non-ASCII (`api/projects.py:969`). The same pattern on a request-supplied str is at `api/github_actions.py:415` (`body.receipt`); I did not reproduce that one because it needs a linked GitHub run.
- **Fix:** Compare `.encode()` bytes, as `access.py:97` already does.

### E-4 Viewers can use AI routes (Low, hosted)

- **Steps:** A viewer sends `POST /api/scripts/explain` and gets 200. The same holds for the other `_WORKSPACE_ROUTES` AI posts: `/api/validation/explain`, `/api/plan-review` and similar.
- **Impact:** A read-only member can spend the organization's monthly AI budget, up to 30 a minute. Pasted content reaches the AI provider under the organization's key.
- **Cause:** `project_access._WORKSPACE_ROUTES` lets these through for any role. The handlers have no `require_role`.
- **Fix:** Require member or higher for AI-spending routes, or accept this as a documented decision.

### E-5 `/docs` is blank, and `/legacy` loses its fonts, because of CSP (Low, both)

- **Steps:** Open http://127.0.0.1:8091/docs in Chrome.
- **Actual:** Empty page. The CSP blocks `cdn.jsdelivr.net/.../swagger-ui-bundle.js`, the CSS, the inline init script and the favicon. `/legacy` similarly blocks `fonts.googleapis.com`.
- **Cause:** FastAPI's default Swagger HTML conflicts with `BrowserWriteProtection`'s CSP (`browser_security.py:29`).
- **Fix:** Serve swagger-ui from local static files with a nonce or hash, or turn off `docs_url`. Self-host the font. This also removes a third-party script dependency.

### E-6 Gatling EL passes through from plan text (Info, both)

- **Steps:** A step path or body containing `#{PWNED}` renders as `.post("/x/#{PWNED}")` and `StringBody("... #{PWNED} ...")` (`gen_dollar_brace_gatling.txt`).
- **Impact:** Gatling resolves `#{}` as a session lookup or a built-in function. This is not arbitrary code, but literal text changes meaning and the run fails with "No attribute named ...".
- **Fix:** Escape a literal `#{` in `_scala()` literals (Gatling uses `##{` for a literal), the same way JMeter `$` is handled.

### E-7 `expires_days` is coerced leniently (Info, hosted)

`{"expires_days": true}` creates a 1-day link and `"7"` creates a 7-day link (`ShareLinkIn.expires_days: int`, `share_links.py:186`). Use `StrictInt` or `Literal[1, 7, 30, 90]`.

### E-8 Malformed share paths answer 401 JSON, not the uniform 404 (Info, hosted)

The plan says every refusal is the same page. `/share/<42 or 44 chars>`, `/share/<tok>/`, `/share/<tok>/x` and `%2F` variants get `401 {"detail":"Sign in through the PerfAgent gateway."}` from `WorkspaceAccess`. This is consistent with "not public" in the plan's security tests and reveals nothing beyond the public token format. Optionally, answer any `/share/*` GET or HEAD that is not public with `share_links.not_found()`.

## 4. Server errors (500)

| Route | Mode | Input | Cause | Real? |
|---|---|---|---|---|
| `GET /api/admin/dashboard` | Local with `ADMIN_API_TOKEN` | Non-ASCII `X-PerfAgent-Admin` | TypeError in `compare_digest` (`projects.py:969`) | Yes, E-3 |
| `GET /api/runs/{id}/report/download` | Hosted harness only | A run whose `report_json` has no `narrative` key (my synthetic seed, copied from `tests/test_client_summary.PAYLOAD`) | `KeyError: 'narrative'` at `api/app.py:3432` | Seed artifact. Real imported runs return 200. Worth a `.get()` for old or partial reports |

The local fuzz (487 requests) and the hosted GET sweep (152) produced no other 500s.

## 5. Hardening suggestions

- **Data-file names:** `safe_runner_data_filename` accepts `.env`, a leading `-` and bidi controls (U+202E). Refuse dotfiles, leading `-` and Unicode format characters (category Cf).
- **Rate-limiter reset:** `RateLimiter` clears all buckets when it passes 20,000 keys (`rate_limits.py:162`). Many distinct client addresses (IPv6) can reset every limit, including share opens. Evict the oldest keys instead of clearing all. Tokens are 256-bit, so this does not enable brute force.
- **Per-link bucket:** the per-link limit (120 a minute) lets anyone holding a link lock the client out for a minute. Acceptable; note it in the guide.
- **Saved client report:** add `<meta http-equiv="Content-Security-Policy">` to downloaded HTML reports. Opened from disk they have no header CSP; escaping is currently correct.
- **Other `compare_digest` call:** fix `github_actions.py:415` along with E-3.
- **Known open item:** review finding 10 (OAuth `client_secret` stored in clear and returned by the plan API) is still deferred. Code inspection shows no masking yet; I did not reproduce it through the API.
- **Health warning:** have `/api/health` (admin) warn when managed mode runs with `invitations_require_email=false` or rate limits disabled.

## 6. Not tested, and why

- **Real gateway, proxy headers, HSTS over https, multi-process limits:** no hosted server allowed, so TestClient only.
- **PostgreSQL row-level security:** SQLite harness only.
- **WebSocket write protection in local mode:** the app has no WebSocket routes.
- **Script run, validate, browser-try and Jenkins or Git flows against real targets:** they would send traffic. Execution routes are refused in hosted mode, as verified.
- **`pip-audit`:** not installed, and the rules forbid installing it.
- **Expired-link and `render_version` 404:** covered by the repo tests in `tests/test_share_links.py`. Not repeated.
- **The legacy `controller.js` (123 `innerHTML` sites):** sampled through the browser on `/workspace` and `/legacy` with XSS-named data (no injection). Not audited line by line.

Side effects on 8091 (throw-away DB): projects named `QA-E ...` and an imported run were created. The local org limits were reset to empty by the fuzzer's `PUT /api/organization/limits` with `{}`.
