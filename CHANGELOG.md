# Changelog

Notable changes, newest first. Dates are when the work reached `develop`.

## Unreleased (develop)

### Fixed: drafted test could open as "Page unavailable"

- Opening a newly drafted test could show "Page unavailable · Test not found" when the workspace updated the address twice in quick succession.

### Changed: Bench design system (light) and Scope (dark)

- **Landing.** The public landing, sign-in and get-access pages are redrawn in Bench. The page is paper with graphite ink and one teal action, and the dark sample trace is its one rich object. Violet, navy, glows and hover lifts are gone.
- **Review, journeys.** Step move and remove are compact icon buttons in one row, the step number lines up with the inputs, and the "Data file column" pair has room. "What will run" is a calm panel without the teal gradient.
- **Settings and access pages.** Panels and dialogs lose their decorative teal bands, the delete-project area is marked as a danger area with a calmer button, toasts are more compact, cards no longer open with an empty band, and the sign-in page shares the landing page's dotted background.
- **Projects and Runs.** Project cards no longer squeeze their facts ("stagin/g"), Saved filters is a plain row instead of an empty card, and pipeline run results show as proper figures.
- **Fixed: demo Home headline.** Its two lines overlapped. The "Your work" cards no longer stretch into tall empty boxes.
- **Live run.** The Running chip is neutral with a live dot instead of pass green, and the live figures sit on the card without a grey slab.
- **Fixed: run dialog off centre.** The "Where should k6 run?" dialog sat up to 32 px above centre because it took a card margin.
- **Verify.** A failed check reads as one clear story instead of five stacked coloured boxes, and the suggested fix stands out as the action. Workload facts sit in one ruled row, and the release note before a run is calm instead of a dashed amber box.
- **Describe.** The "Your test so far" instrument loses its glow for a dotted grid and a flat load fill. "Suggested" tags are neutral instead of warning amber. The request panel no longer has an arrow pointing at nothing, and the rail summary no longer starts a line with a dot.
- **Dashboard, lower half.** Attention cards use status colours only, the regression card shows its changes as figures, recent-run actions stay quiet until hovered, long targets no longer break mid-word, and capacity figures sit in ruled columns.
- **Report, decision.** The release decision is part of the report sheet instead of a box inside a box. Its two key figures are larger ruled columns, and the how-to and baseline sections are plain rows that open with a turning chevron.
- **Landing, try it.** Visitors can run the sample test stage by stage with a slider and watch where it breaks. A new section shows a requirement turning into a k6 test and a verdict. The name and logo are larger, and the page ends with a large wordmark. The page now has grounds: a dotted paper hero, a graphite band for the sentence-to-verdict section, and alternating paper sections.
- **Report.** A blocked release shows one red band instead of two, and its decision facts as a plain row.
- **Motion.** Buttons, menus, toasts, dialogs and screens now have short motion that shows what happened. Charts play their run once, ending with the break point. The landing readouts count up and its sections fade in as you scroll. All of it is off when the system asks for reduced motion.
- **Dashboard.** The area above the release decision is one calm band. Budget rows show a meter against a dashed limit mark. Figures settle in and flash when they change, and the trend chart sweeps in.
- **Dropdowns.** In Chrome and Edge, dropdowns open as a designed list with a check on the chosen option. The project switcher shows each project's last result and date.
- **New look.** A graphite frame, cool neutral surfaces and oscilloscope teal for the next action and the measured line replace the violet accent and navy gradient. The dark theme is Scope: off-white primary buttons and percentiles in scope channel colours (p50 cyan, p95 yellow, p99 magenta).
- **Type.** Mona Sans for the interface and JetBrains Mono for IDs, axes and small figures, replacing IBM Plex. Large figures use Mona Sans with tabular figures.
- **Dashboard.** The performance trend comes straight after the release decision and is the largest chart; every latency chart shows the requirement as a dashed line with its value in a tag.
- **One source of truth.** All colours, fonts and sizes live in `frontend/src/styles/tokens.css`; a test keeps other stylesheets from redefining them. See [UI rules](docs/development/ui-rules.md).
- HTML reports and the logo follow the new palette.
- **Landing page as one story.** A sample test is followed from the sentence you write to the verdict: pinned frames that play as you scroll, load shapes for each purpose, a release budget you can try, and a health check that types itself. The product screenshots are gone, so the page loads faster.
- **Dark mode pass.** Yellow is kept for the one thing that matters: list names and disclosures are white, selections use a thin accent edge instead of a brown fill, and warnings are quiet rows with a coloured edge in both themes.

### Fixed: Quick start reads a written test plan

Pasting a plan such as "1. GET /products?page={1-10}&size=20 … 10 VUs, ramp up 20 s, hold 20 s, ramp down 20 s … 1-3 s think time … 0% errors" now gives that test instead of `GET /` at 50 requests per second.

- **Requests:** `GET /path` and `POST https://host/path` lines become the requests, in order, ahead of a pick from the API description (whose response details are kept where a request matches). `{1-10}` and a `{name}` whose range the notes give become a random number in the range; other `{name}` values stay `${name}`.
- **Traffic:** users or VUs, ramp-up, hold and ramp-down become the plan's stages, and a think time range becomes the pause between steps (new optional `think_time` on `POST /api/plan`). Users with ramp stages pick Release check even when the notes say "peak".
- **Must pass:** "0% errors" becomes "No errors"; the template's latency rule stays as a suggestion.
- **Same site:** `localhost`, `127.0.0.1` and `::1` on the same scheme and port count as the project's site, so its API description is read. The page no longer says "No API description found" where it did not look.

### Added: secret store and project environments (F8)

- **Environments:** Project settings → **Environments and secrets** holds each place a project's tests run against: target, sign-in addresses, data file, max users and req/s, and a Production flag. A production run asks you to type the environment's name. Browser environment presets can be added to the project. See [the guide](docs/guides/secrets-and-environments.md).
- **Secret store:** secrets are encrypted (AES-GCM, `PERFAGENT_SECRET_KEYS` or a local key file), shown only as "set", and in hosted workspaces only admins and owners can change them. Tests use `${secret:NAME}` in headers, bodies, the OAuth client secret and every place `${env:PERF_FILL_*}` worked; Review's **Insert secret** picks one. `${secret:NAME}` is the same value as `PERF_FILL_NAME`, and `.env` stays the local fallback.
- **Safe sending:** a stored value goes only to its environment's addresses, within its limits, and only to scripts PerfAgent generated. Run logs, Verify answers, the live screen, checkpoints and reports hide values (also encoded), and values are cleared after the report is saved.
- **Client secrets (B-4):** a client secret is no longer returned by the drafts or test APIs, and a new one can no longer be typed into a test. **Move to secret store** moves an existing one on the server; Verify warns while a test still holds one.
- **Exports:** secrets are listed as required CI secrets (`PERF_FILL_<NAME>`) for GitHub Actions, Azure Pipelines, Jenkins and GitLab; an export that would write a stored value is refused. JMeter, Gatling and Locust refuse tests that use secrets for now.
- **Also:** Verify answers now hide `PERF_FILL_*` values; the AI cannot add a secret it was not given, and secret names survive AI redaction; 422 errors never repeat what was sent. Hosted runs that use secrets are refused until the hosted worker can pass them.

### Fixed: QA run of 22 December 2026

74 of the 75 bugs in the [QA report](docs/status/qa-2026-12-22/README.md) are fixed ([bug tracker](docs/status/qa-2026-12-22/bugs.md)); B-4 waits for the secret store (F8). The run can be repeated with the [QA runbook](docs/development/qa-runbook.md), the [test catalogue](docs/status/qa-2026-12-22/test-cases.md) (385 cases) and the scripts in `tests/qa/`.

- **Describe and Review**
  - Describe reads a cURL copied from the browser, even with a cookie or sign-in header: the header is left out and named, and the query is kept.
  - Postman collections that use `{{base}}` import with the right paths, query and headers.
  - Dropping an API description with no notes starts the test with its list requests instead of an empty test.
  - A cURL sign-in request becomes test-account values instead of hidden text, and Describe names the recorded sign-in headers it left out.
  - Sample bodies no longer send placeholder text such as "string"; a recorded query string stays on the request; a guessed sign-in token is read from `access_token`.
  - The request preview hides passwords from the test data file.
  - Review shows an error for invalid peak users, duration or think time and blocks Approve until it is fixed.
  - A Review draft saves unfinished work and says what is still to fix; leaving Review inside the app keeps your edits as a draft.
  - A secret pasted as a hidden-value name is refused.
  - Error messages name the journey and step in plain words; messages when AI is not set up say what to do; "1 user" and "1 row".
  - In "Try them on my site" the chosen kind of site shows as selected.
- **Secrets, safety and audit**
  - Hosted invitations need the verified email from the sign-in gateway by default (`PERFAGENT_INVITATIONS_REQUIRE_EMAIL=false` turns this off only behind a gateway that cannot send one).
  - The organization export also removes API keys, Authorization and Cookie headers, session values and credentials inside text.
  - Viewers can no longer use AI features in hosted workspaces; members and above can.
  - `/docs` loads under its own narrow security policy; the legacy page no longer loads Google Fonts.
  - Share-link expiry must be a whole number of days; any malformed `/share/` address shows the same "Link not available" page.
  - Connecting Azure Pipelines with a bad URL or token no longer sends the token back; the admin dashboard answers 403, not 500, to a non-ASCII token.
  - Opening a saved test no longer logs a false "Script downloaded"; Activity records imported and CI-published results and CI connection tokens created or revoked.
  - Script upload refuses a target that is not http(s); Monitoring refuses dashboard links that carry an access token.
- **Exports, imports and CI**
  - Sign-in tests with the default sign-in rate export to Git and zip again.
  - Made test data values read from the environment are listed as required CI secrets and passed to GitHub, Azure, Jenkins and GitLab jobs; made data gets a fresh run tag on Jenkins and GitLab.
  - JMeter and Gatling keep check comparisons (`status < 400`, not-equals, field exists) and list checks they cannot express; JMeter keeps the target port.
  - Locust, JMeter and Gatling send the bot protection bypass header; Locust checks step rules on that step's numbers.
  - Git export warns about a literal password, token or key in a body or query; the zip download shows the same export notes.
  - Importing from Git fills step-level secret headers and lists every secret the test needs.
  - The GitLab job installs python3. Gatling no longer evaluates a literal `#{...}` from plan text.
  - Wrong-typed HAR or OpenAPI files give a clear error instead of a server error; re-imported generated k6 scripts keep values such as `${randomInt(1,16)}`; one machine's part of a split run explains that the merged file is needed.
- **Verdicts and report screens**
  - A latency rule is no longer "Met" when no request got a response (Insufficient evidence, tiles read Unavailable); a stopped run says its rules were not judged.
  - Verify shows a "This machine" check; opening Verify no longer uses up the runs-started limit, and a rate-limited syntax check no longer says the script needs a fix.
  - The client report reads "Response time for 95% of requests" and never shows a green "met" headline above a blocked release.
  - The bell shows "100% errors", and a run blocked by release budgets shows "Release budget breached".
  - Next experiment says to fix a request that fails every time instead of lowering the load.
  - Runs → Needs attention includes failed runs; the release timeline includes CI and imported full-load results.
  - Live peak counts browser users; browser-journey rules name their journey; Compare → Swap runs updates the address bar; Import script and the pipeline demo show readable errors.
- **Speed**
  - The server gzips JS, CSS, HTML and JSON: a first visit moves about 0.4 MB instead of 1.55 MB.
  - Landing and sign-in no longer download the workspace code (21 KB instead of 964 KB).
  - The project and test lists make a fixed small number of queries however many rows there are.
  - Pages read the project list and session once instead of up to four times; Home no longer polls pipeline runs twice.
  - The health check no longer re-reads migration files; large test-data uploads no longer block other requests.
  - Conversations are saved beside the configured SQLite database (`qa.db` gives `qa_chat.db`); the default keeps `perfagent_chat.db`.
- **Follow-ups**
  - A project's test list, a script's readiness and the usage total are read once per page instead of two to four times; a check you start yourself always reads fresh.
  - Run polling slows from every 10 s to every 30 s while no run is moving, on Home and on the Runs page; updates, focus and returning to the tab still refresh at once.
  - `/redoc` is turned off (it could not load under the security policy); `/docs` is the API reference and is checked in Chrome.
- **Shell and polish**
  - Add the sample project opens its latest report; the public pages' main button meets AA contrast.
  - Esc closes search on the first press, and project settings appear in search.
  - No stray dot under the project picker; the Upload logo focus ring shows; focus returns after closing Usage and limits.
  - The not-found page has its own tab title and its button is not underlined in dark mode.
  - Recent runs no longer splits words, "Pass rate" replaces "k6 pass rate", and the baseline run ID is hidden; Saving a project confirms it; the Azure "Verify and save" button has its own row.

### Added

- **Share a report with a client** (hosted workspaces). **Share with client** in the report header makes a read-only link to the client report; the **Release timeline** makes one to a release comparison for one environment (latest six releases, each test's 95% time, change, errors and throughput). The client needs no account. Links end after 1, 7, 30 or 90 days, are shown once, and can be revoked; **Project settings → Client links** lists them with how often each was opened. The page is made when the link is made and never shows request details, data, logs, the script or ids. In a local workspace the dialog explains why and points to the report files. See [the guide](docs/guides/share-with-client.md).
- **Bot protection and sign-in.** Review → **Sign-in and access** handles the two things between a load test and a client's app. See [the guide](docs/guides/bot-protection-and-sign-in.md).
  - **Bot protection:** add the client's bypass header by name; its value stays in `.env` as a `PERF_FILL_*` value. A project can hold a default bypass header. **Addresses to allow-list** shows this computer's public address on request, or the operator's load machines.
  - **Spotting blocks:** PerfAgent recognises Cloudflare, Akamai, AWS WAF, Azure Front Door and Imperva blocks. Verify says **Blocked by bot protection** instead of offering an AI fix, a run stops early when more than 20% of requests are blocked, and the report says the results measure the block.
  - **Account sign-in:** test accounts sign in through the app's own sign-in or a password grant, optionally with a TOTP one-time code (`${totp:…}`). Sessions can be one per user, a pool signed in before the load, or one shared session, with sign-ins capped per second.
  - **Browser sign-in:** for single sign-on pages, Chrome signs each account in before the load and the test sends their sessions.
  - **Checks and CI:** **Before you run** has a **Sign-in and access** row. Exported pipelines list every hidden value as a CI secret and run the browser sign-in on the runner.
  - **Practice shop:** has MFA accounts, a PKCE identity provider and bot protection modes to practise on.
- **Test data at scale.** Review → **Test data** → **Make rows** builds rows from a short recipe instead of a file: up to 100,000 rows and 12 columns, each a pattern (`user{n:05}+{run}@example.test`), one of a list, a number range, random letters, or a secret read from a `PERF_FILL_*` value in `.env` (never written to a file). Rows are made again at the start of every run, and `{run}` changes each time, so sign-ups never collide with the last run. **Show sample** and **Download CSV** let you look first. Uploaded files can now be up to 25 MiB and 100,000 rows. **Before you run** has an **Enough rows** check: it counts the rows a full run needs (exact for fixed iterations, planned for arrival rates, estimated from the last run otherwise) and stops a run that is sure to run out; a thin margin is a warning. Exported frameworks make the rows on the runner (`scripts/make_data.py`), and a k6 run that stops because rows ran out is reported as stopped, not failed.
- **A client report with your branding.** Report → **Download** → **Client report** gives two A4 pages written for the client: page 1 answers the question with the verdict, the release decision, five numbers with the rule each was judged by, up to three findings, what was tested and what we recommend; page 2 has the details. **Client report (PDF)** downloads it as a file, made by Chrome on this computer (local mode). **Project settings → Client report branding** sets your company name, logo (PNG or JPEG, up to 100 KB, hidden data removed), accent colour, client name, "prepared by" and a footer line, with a preview. The full HTML report gets the same header and colour. Projects without branding look as before.
- **Load from several regions** (GitHub Actions and Azure Pipelines). **Project settings → Load regions** takes up to 5 regions. Each has its own GitHub runner labels or Azure agent pool, a weight and a number of machines. The exported workflow runs each region's share on its own runners, and every region starts at the same time. The report adds a **By region** table and flags a region that was clearly slower or failed more, or regions that did not start together. Export the framework again to use it.
- **Browser journeys.** Review has a new **Browser journeys** section. Add up to three journeys that a real Chrome walks step by step while the load runs: open a page, click, type, press a key, wait for an element, check text. Each step is timed, and pass rules can limit a journey's p95 time and its failures. Typed values come from plain text, a data file column, or a hidden `PERF_FILL_*` value set in `.env`, so passwords never go in the plan. On Verify, **Try in browser** walks each journey once and shows every step's time or error, with a picture of the page where a step failed (not kept). **Before you run** checks for Chrome and the hidden values. The report has a **Browser journeys** table. The practice shop has sign-in, search, cart and checkout pages to practise on (`/shop/login`, password `Practice-123`). Local runs only.
- **Long and busy runs no longer slow down.** Response times are kept exactly up to 10,000 per series, then in a fixed histogram accurate to within 0.5%. At 2 million requests a live refresh takes 1 ms and 31 MB, where it took 858 ms and 601 MB and kept growing.
- PerfAgent raises the open-files limit for k6, so a few hundred users no longer fail with "too many open files" on a Mac. **Before you run** has a new **This machine** row. It estimates memory and connections for the planned users and warns when this machine cannot drive them.
- During a run PerfAgent samples k6's CPU and memory and the machine's load. The live run line shows the load machine's CPU, and when the machine stayed full the report says **The load machine was the bottleneck**, so a slow result is not blamed on the site.
- **Split a test over several machines** (GitHub Actions and Azure Pipelines). The run dialog has a **Machines** field (1 to 20). Each machine runs an even share. A results job merges them into the usual artifact, with exact counts, percentiles within 0.5% and pass rules judged again. Export the framework again to use it.
- **Describe (Quick start) on real APIs:** a read request is also found by its description ("read their profile" finds `/userinfo`); nested requests keep a natural order (open a repository, list its issues, then create one, where creating came first before); and when the notes say users sign out, the sign-out request is added as the last step. Sign-out is still left out otherwise.
- Three real-app cases in the Describe evaluation set (Juice Shop, Gitea, Keycloak).
- Four real-app cases in the plan evaluation set (Juice Shop, Gitea, Keycloak, Saleor GraphQL), and two new expectations: `own_bodies` and `blocking_findings`.
- Real-app acceptance: `real-world/docker-compose.yml` starts OWASP Juice Shop, Gitea, Keycloak and (optionally) Saleor on this machine, bound to 127.0.0.1. [The real-app check](docs/getting-started/real-world-check.md) walks through each one, and [the plan](docs/status/plan-real-world-acceptance.md) sets the bar before 0.6.0.

### Changed

- **New Relic, Dynatrace and Azure Monitor server metrics.** **Server metrics** now offers all five sources. New Relic takes the region, account ID, a user key and NRQL (PerfAgent adds the time range). Dynatrace takes the environment address, a `metrics.read` token and metric selectors. Azure Monitor takes an app registration with the Log Analytics Reader role and KQL over Application Insights tables. Durations are converted to milliseconds where the vendor reports seconds or microseconds. See [the monitoring guide](docs/guides/observability.md).
- **Datadog server metrics.** Choose **Datadog** under **Server metrics**, pick your Datadog site and enter an API key and an application key. Queries are Datadog metric queries, one per measure. Durations in seconds become milliseconds. See [the monitoring guide](docs/guides/observability.md).
- **Connect Prometheus to a project from Integrations.** Choose **Server metrics**, enter the address, an optional read-only token and one PromQL query per measure, then **Test connection** to see the points each query returns before you save. The token is sealed on this machine and never shown again. The report's **Service metrics** section names the source, says why a metric is missing, draws client and server response times with CPU minute by minute, and has **Refresh server metrics**. Hosted workspaces cannot connect server metrics yet.
- **The report says whether the server was the bottleneck.** With server metrics connected, PerfAgent compares the slowest minute of the test with the server's own response time, CPU and database time in the same minute. It then reports **The server was the bottleneck** (with the numbers) or **The delay is outside the measured service**, and warns when the server's own error rate rose. A chart shows client and server response times and CPU minute by minute. Monitoring data that arrives late can be fetched again with **Refresh server metrics**.
- Service metrics in the report show the peak during the run and the real length of the baseline. A failed query now says why, instead of showing an empty row. This is the groundwork for Datadog, New Relic, Dynatrace and Azure Monitor ([plan](docs/status/plan-f1-apm.md)).

### Fixed

- **Each row once gave the same rows to every machine.** With a test split over several machines or regions, user 1 on each machine read row 1. Rows are now numbered across all machines (`exec.vu.idInTest`, `iterationInTest`), proven with real k6 over two segments.
- **A test split over several machines could not be imported.** The merged result carried fields PerfAgent refused ("Invalid k6 JSON summary"), on GitHub, Azure and manual upload. It now imports, and the run records how many machines ran and which sent nothing.
- **Requests on the same address keep their own body.** GraphQL sends every operation as POST `/graphql/`, and every such step got the last operation's body. Bodies, checks, captures, Review labels and the plan's assumptions now follow each request, matched by step name and then by order. An AI draft that merges such requests is sent back.
- A value is captured from a reply field with exactly its name, even without an `_id`-style suffix: Juice Shop's basket `bid` from `authentication.bid`, Saleor's `token` from `data.tokenCreate.token`.
- Every reply sends `Permissions-Policy`, `Cross-Origin-Opener-Policy` and `Cross-Origin-Resource-Policy` (from an OWASP ZAP baseline scan, which found no failures).
- The workspace no longer allows inline scripts (`script-src 'self'`), so injected HTML cannot run code. The editor rows that used inline `onclick=` handlers now use one listener. Only the old `/legacy` page keeps the looser policy.
- PerfAgent no longer reads JSON with orjson: its 3.13.0 release has four open advisories with no fix. The standard library reads k6 output and stored reports instead.
- **Try them on my site** signs in when a request needs it. With only reads and a test account, `/search` failed three times while saying it would sign in. It now finds the site's sign-in, taken from the reply's hint or from usual paths such as `/auth/login`, uses the account, and puts the sign-in first in the journey. Without a password it no longer promises to sign in, and it says what to add.
- Quick start keeps cURL query strings (`/search?q=shoes` was skipped), and when it does leave a request out it names the request and the reason.
- **Review of the UI refinement batches:**
  - Error rates under 1% keep two significant digits, so 3 failures in 10,000 requests reads 0.03%, never 0%.
  - Chart axis labels take their decimals from the tick step and use 2.5K or 10K from 1,000, so small error-rate axes no longer all read 0 and large latency labels fit.
  - Home reads one bounded endpoint, `GET /api/home/queue`, filtered on the server to readable projects. It no longer reloads 100 runs, every plan and the activity log every 10 seconds, and hosted users now see their drafts, Git differences and push problems.
  - A run that crashed shows **Run error**, not a red "Inconclusive", on Home and Runs, and the Runs Inconclusive filter no longer includes it.
  - A finished GitHub or Azure run keeps the time it finished (new `finished_at`), so import retries no longer bring its notification back as unread.
  - Opening one notification marks only that one read. Desktop alerts for Jenkins or GitHub open in a new tab, and no toast repeats a desktop alert.
  - Each AI button says what it asks for: "Ask AI why it failed", "Ask AI to suggest checks", "Ask AI to fill in values", "Ask AI for improvements" and "Ask AI to change the plan".
  - Pipeline runs in the Runs list show their test duration. Durations just under a second read "1 s". The `?` shortcut works on older Safari and Firefox. A saved report with empty checks no longer breaks the readiness check.

### Added

- Set project notification preferences, open keyboard shortcuts with `?`, and save project Runs filters. Admins get a warning at 90% of the monthly AI budget. Hosted report links explain who can open them.

- Home surfaces recent failed and inconclusive runs, unapproved plans, recorded Git differences, and connection issues. Activity links to saved work, while reports link to the previous comparable run and run notifications can open Verify with the saved workload.

- The workspace bell shows recent run, release and Git updates from readable projects. It includes filters, read state and optional desktop alerts for run results.
- The status bar links to an active local run or pipeline. Local runs show elapsed time and the latest virtual user count.

### Changed

- The PerfAgent sidebar logo returns to workspace Home.

- Runs and pipeline detail show saved latency, error rate, and duration. Verify names failed smoke-test rules and links to the report. Navigation, dialogs, reports, and integration status received layout and accessibility updates.

- Workspace actions, response checks and run verdicts use consistent wording. Completed CI runs show the saved load-test verdict alongside report readiness.

- On phones, Search, Help and theme controls are in More, and Review shortcuts scroll in one row. Describe gives request values room and suggests the HTTP status returned by the sample.
- Run, report and comparison metrics use shared number formatting. AI model tests give a credential-specific message when the provider rejects the key.

- Workspace confirmations appear below the header. Success and info messages clear automatically, and errors stay until dismissed. Save to Git shows the branch and file, plus a commit link for GitHub.
- Recheck files names missing files or script differences in GitHub Actions and in Azure Pipelines backed by Azure Repos.
- Reports lead with the release decision and its reason when the run is Ready or Blocked; the decision card below no longer repeats that reason. A run with no release decision yet still leads with its own result (Passed, Failed or the summary headline), its capacity answer and reasons, with one quiet line saying why there is no decision. Verify has one primary action, and Live run shows the test name and a clear Stop run button.
- The same message shown twice restarts the toast already on screen instead of adding a copy. Errors from before a page change close when you move to another page. "Saved" appears only after Save draft, not on every move from Describe to Review, and "Run started" has no Watch button when the run page is already opening.

## 0.5.2 (12 December 2026)

### Added
- **Try one request shows both sides, and the AI suggests checks, in Quick start and the Manual form:**
  - After **Try one request**, Quick start shows the request sent (address, headers, body) and the start of the reply with its real values. Secret headers and fields, data-file values and personal data are hidden, and nothing is saved.
  - The Manual form gets **Try this request** on every request row.
  - Checks are one click from the reply: the status, or any field.
  - **Suggest checks with AI** now offers value checks, "more than" checks and "never contains" checks, each with its reason. It no longer offers only "field exists".
  - Manual rows keep every check you add, and they are saved with Describe drafts.
  - Trying a request now works for any site you enter, not just one on this computer. GET, POST, PUT, PATCH, HEAD and OPTIONS can be tried; DELETE is sent only in the test. `POST /api/describe/try-request`.
- **Verify explains a failed journey and can fix it:**
  - Each failed request now shows the start of the site's reply, for example `product_id: Field required`. Data-file values, secrets and personal data are hidden, and the reply is not saved. Load runs never log replies.
  - **Ask AI why it failed** says whether the test, its data, the environment or the site itself is at fault, and quotes the evidence.
  - When the test is wrong, the AI previews the plan change that fixes it. **Apply fix and verify again** approves the change, regenerates the script, checks again and shows the script lines that changed. **Undo fix** reverses it, and **Open in Review** puts the suggestion in the plan assistant instead.
  - A change that would make the test less strict (fewer steps or checks, looser pass rules, no certificate checks) is marked and asked about again.
  - A broken site never gets a test change.
  - Activity records the approval as made from Verify.
  - `POST /api/scripts/{script_id}/diagnose`.
- **Verify fixes for edited and imported scripts, and for smoke runs:**
  - An edited or imported k6 script now gets its fix as exact script edits, shown as the lines that change. **Save change and verify again** keeps it as a new script version and checks again; **Undo fix** saves the earlier script back. Edits that do not match the script exactly once are refused, and an edit that removes a request or check, changes thresholds, accepts an error status or turns off certificate checks is marked as making the test less strict.
  - A smoke test that does not pass gets AI help too. When requests failed, **Verify and ask AI why** verifies once to see the replies, then asks about the failed journey. When only a pass rule such as speed failed, **Ask AI why it did not pass** reads the run's numbers and failed rules. `POST /api/scripts/{script_id}/diagnose-run`.
  - Script diffs list removed lines before the lines that replace them, and the smoke result is no longer shown twice in the Verify checklist.
- **Fixes from real use against the practice shop:**
  - Verify's hint for a request the site rejected (4xx) or failed (5xx) said "The site did not answer". Real k6 gives those replies an error code, which was read as a connection failure. Hints now follow the status.
  - When the AI's fix needs a value the test does not have (for example `${product_id}`), it is asked once more for the request that gets it, such as adding `GET /products` and saving `items.0.id`. Before, the change was blocked in Review.
  - The AI no longer adds think time to a plan change nobody asked for.
  - Try one request lists secret-named fields such as `access_token` as one-click "exists" checks; their values stay hidden.
  - AI check suggestions written as `items[0].price` are kept (as `items.0.price`) instead of being dropped, and the AI no longer suggests "never contains error" for words real data can contain.
- **Verify diagnoses in the AI evaluation set:** `python -m perfagent.evaluation.run --set verify` scores the diagnosis over fifteen fixed failures (right kind, grounded evidence, a fix that names the right field and keeps every check), and **AI quality** shows the score.

## 0.5.1 (11 December 2026)

### Added
- **A faster app with many saved runs:**
  - Each saved run now keeps its status, mode, release label and environment as columns. With new indexes, the run lists, release timeline and rule suggestions no longer read every report.
  - At 2,000 runs, rule suggestions drop from 472 ms to 13 ms, the release timeline from 218 ms to 17 ms, and the run list from 75 ms to 6 ms.
  - Reports are decoded with orjson.
  - Every API response carries a `Server-Timing` header (time taken and queries made), and requests slower than `PERFAGENT_SLOW_REQUEST_MS` are logged.
  - Admins can see the totals for each route at `GET /api/timings`.
  - The workspace's React code is a separately cached file, and the *AI quality* and *AI spend* tabs load when opened.
  - `python -m perfagent.evaluation.run --workers N` drafts several evaluation cases at once.
  - Measurements are in `docs/status/app-speed-2026-12.md`.

- **Improve this test:** Review has a new *Improve this test* section with two buttons.
  - **Check for improvements** runs fixed rules, at no cost. It suggests:
    - signing in once per virtual user instead of on every iteration;
    - checking a field a step saves;
    - sending fresh values in place of fixed emails and names in create requests;
    - saving the id a journey creates instead of reusing a fixed one;
    - pausing 1 to 3 seconds where pauses are missing or unrealistic.
  - **Ask AI for more** asks the AI for up to five further improvements. Each one is previewed as a change first.

  Every suggestion shows exactly what would change, and nothing changes until you choose *Accept*. A suggestion that would block approval is never offered. `POST /api/plans/{plan_id}/improvements`, `POST /api/plans/{plan_id}/improvements/ai`.

- **AI evaluation across models, with cost and an AI judge:**
  - **New plan checks:** each plan case now checks that its k6 script is written and parses with `k6 inspect` when k6 is installed. Think time must be realistic: 0.5 to 30 seconds.
  - **Model comparison:** `python -m perfagent.evaluation.run --models all` runs a set on every configured model, or on the models you name. It prints score, cost per case, tokens and seconds per case for each.
  - **AI judge:** `--judge` adds a judge's score for what fixed checks cannot measure: realistic journeys, clear names, load that fits the goal and meaningful checks. It uses a fixed guide and one judge model for every plan.
  - **Saved runs:** `--save` keeps each run with its model. *Activity → AI quality* shows a *Models compared* table and warns when a score drops since the previous run.

- **Faster repeat visits:** the workspace's built files, whose names change with their content, are now kept by the browser for a year (`Cache-Control: public, max-age=31536000, immutable`), and pages are checked on every visit (`no-cache`), so a new version shows up at once while unchanged files are not downloaded again.

- **Stored AI replies and prompt caching:** an explanation of a script or a check, a report narrative or an answer about a finished run is stored for a day and reused for the same request, at no cost; *AI spend* shows how often and what it saved, and *Administration → AI models* shows the stored replies with *Clear stored replies*. Describe, suggestions, drafting and the conversation always ask the model again. A stored reply is kept per organization, with identifiers still hidden, and goes through the same restore and scrub as a fresh one; it is served even when the AI budget is used up. Long system prompts sent to Anthropic are marked for its prompt cache, and cache writes and reads are priced (1.25 and 0.1 times input). `PERFAGENT_AI_CACHE_ENABLED`, `PERFAGENT_AI_CACHE_TTL_SECONDS`, `PERFAGENT_AI_PROMPT_CACHING`, `DELETE /api/ai-cache`.

- **AI models on the Administration page:** shows the model and fallback for each job, every supported provider (in use, ready, or what is missing, and the address it calls; keys are never shown), and a *Test* button per model that sends one short request through the guardrails and AI budget and reports the time taken or a plain reason it failed (key refused, unknown model, unreachable, no answer in 30 seconds). Admins only in hosted workspaces. `GET /api/ai-settings`, `POST /api/ai-settings/test`.

- **AI spend and a monthly AI budget:** *Activity → AI spend* shows what AI cost in a month and the five before it, per job, project, model and the most expensive runs. Each AI call's cost comes from a price table (list prices for common OpenAI, Anthropic, Gemini and Bedrock models; models on your own servers cost nothing), which local workspaces can edit on the same screen; hosted operators edit `ai-prices.json` in PerfAgent's home folder. A model with no price shows "price unknown" instead of a guess, and the screen says how many calls that left out. Owners can set *AI spend per month (US dollars)* under *Usage and limits*: once it is reached, AI requests are refused with a message saying so and when the budget starts again. AI traces now record the job, provider, cost and the project, test or run each call was for. `GET /api/ai-costs`, `GET`/`PUT /api/ai-prices`.

- **Any AI provider, a model per job, and fallbacks:** besides OpenAI and Anthropic, PerfAgent now works with OpenRouter, Google Gemini, Azure OpenAI, AWS Bedrock (any model, or Claude), Claude on Google Vertex, Ollama, and any in-house server with the OpenAI API (vLLM, LM Studio). Name a model as `provider:model` in `PERFAGENT_AI_MODEL`; `PERFAGENT_AI_MODELS` sets a different model for planning, describe, reports or review, and `PERFAGENT_AI_FALLBACKS` a model to try when the first fails (the failure is kept in AI traces, without its error text). Every provider goes through the same guardrails and re-asks the model when a reply does not parse. `LLM_PROVIDER` with `OPENAI_MODEL` or `ANTHROPIC_MODEL` keeps working. Bedrock needs `boto3` and Vertex `google-auth`, installed separately.

- **Release budgets per request:** a release budget can now limit each request's own p95 against the same request in the baseline. *Maximum p95 increase per request (%)* applies to every request, and *Limits for single requests* sets a different limit for named requests (by step name, up to 100), for example Checkout 5% and Search 20%. The release decision shows one row per named request and one row for the worst of the rest; a named request that did not run makes the decision Needs evidence. Approving such a budget needs a run with a recorded workload identity and a measured p95 for every named request. `ReleaseBudgets.max_request_p95_regression_percent` and `request_p95_regression_percent`.

- **Release gate in the GitHub workflow:** the workflow PerfAgent saves to Git has an optional last step, *PerfAgent release gate*. With the Actions variable `PERFAGENT_RESULTS_URL` (a result publisher's URL) and secret `PERFAGENT_RESULTS_TOKEN`, it sends the k6 summary and workload identity to PerfAgent, prints the release decision and each budget in the log and job summary, and fails the job when the release is Blocked (or not Ready, with `PERFAGENT_GATE_STRICT=true`). Runs only for a single test on the load tier. Azure Pipelines does the same in its publish step (*Publish result to PerfAgent and apply the release gate*, with the existing `PERFAGENT_PUBLISH_URL` and `PERFAGENT_PUBLISH_TOKEN`) and now records the workload identity too; smoke runs are published but never gate. Jenkins (post step on Linux and macOS agents, credential `PERFAGENT_RESULTS_TOKEN`) and GitLab (a `perf-<framework>-release-gate` job in a Python image) run the same gate from `scripts/workload_identity.py` and `scripts/release_gate.py`, which every export now writes. The result publisher (`POST /api/ci-publishers/{id}/results`) now answers with `release` (status, reason, rules, exit_code) and accepts the optional `workload` identity, so published runs can be compared with an approved baseline.

- **Saved values from WebSocket and gRPC replies:** a WebSocket or gRPC step can now save values for later steps, like an HTTP step (Review → step → *Values saved for later steps*). A gRPC step reads its reply message; a WebSocket step reads the reply it waits for, so it needs *Reply to wait for*. Values come from a JSON field (`items.0.id`, or a random item of a list) or a text pattern; replies have no headers or cookies. Later steps use them as `${name}` in paths, bodies, messages and metadata. Verify shows a *captured* check for each saved value. PerfAgent never guesses that a WebSocket or gRPC step produces a value: set those yourself.

- **gRPC services without reflection:** a gRPC step can carry its service's `.proto` file (Review → step → *Add .proto file*), so services with server reflection off can be tested. One file up to 256 KB; it may import Google's standard types (`google/protobuf/...`), not other files; a test can use up to five different files. PerfAgent checks that the file declares the step's package, service and method, and that the method is not streaming. The file travels inside the generated script and is written beside it for Verify, runs and the Git export (`tests/<test>/perfagent-<hash>.proto`), so CI runs it the same way. *Use this file for other steps* applies it to every step calling the same service. The practice service runs without reflection with `--grpc-no-reflection` and serves its file at `/practice/prices.proto`. `GrpcStep.proto`.

- **gRPC streams:** a gRPC step has a *Call type*: single call, server stream (one request, many replies), client stream (a list of messages sent in order, one reply) or two-way stream. A stream with many replies can *Stop listening after* a set time (a live feed that never ends; reaching that time counts as passed) and ask for *At least this many replies*; its reply check passes when some reply matches, and values are saved from the last reply. Reply fields use their JSON names (`last_symbol` arrives as `lastSymbol`). A step that listens for a set time has no call time, so it takes no p95/p99 limits. Verify and smoke runs listen for one second at most. A `.proto` file must declare the same call type. Journeys with streams run as async functions; other journeys are unchanged. The practice service has `StreamPrices`, `RecordPrices`, `WatchPrices` and the endless `TickPrices`. Review now also checks `${name}` values in gRPC messages and metadata. `GrpcStep.streaming`, `messages`, `listen_seconds`, `min_replies`.

### Security
- **Stronger AI guardrails:**
  - **Instructions hidden in your inputs:** text in HAR files, explored pages, API specs or other inputs that tries to give the AI orders is passed to it as quoted data and flagged. Examples are "ignore previous instructions", a fake system message, or a request to send data somewhere. Every AI call is also told that instructions inside the data are data. The flag shows on the plan, in Describe and in the report.
  - **Unverified hosts:** a link in an AI reply to a host that was not in what you gave it is removed. Where a field must hold a real address, such as a sign-in token URL, the reply is refused instead of used.
  - **Size caps:** each AI call has a limit on the size of the request (`PERFAGENT_AI_MAX_INPUT_CHARS`, default 400,000 characters) and of the reply (`PERFAGENT_AI_MAX_OUTPUT_CHARS`, default 200,000). A request over the limit is not sent, and a reply over the limit is not used.
  - **Local AI only:** `PERFAGENT_AI_LOCAL_ONLY=true` allows only `ollama:` and `compatible:` models whose address is private or loopback, so no data leaves your network. Any other model is refused before a call is made, and *Administration → AI models* says why.
  - **Guardrail report per run:** the report has a *Guardrails* section covering the run and the test it ran. It shows how many values of each kind were hidden from the AI, the flagged passages, the hosts removed and any calls refused. Hidden values are never stored, only their counts. `GET /api/runs/{run_id}/guardrails`.

- **Request rate limits:** each person (in local mode, the workspace) may make a set number of requests a minute of each kind: AI requests 30, requests that fetch a web address 30, uploads 30, runs, Verify and pipeline starts 10, invitation attempts 10, changes of any kind 300; CI results 60 per publisher and caller. Over a limit PerfAgent answers 429 with `Retry-After` and a message saying when to try again, which the screens show. Limits refill smoothly and are listed under *Usage and limits*. Change them with `PERFAGENT_RATE_LIMITS` (JSON, 0 turns a kind off) or turn them off with `PERFAGENT_RATE_LIMITS_ENABLED=false`. Counters are kept per API process.

Fixes from the December security review (`docs/security/review-2026-12.md`, batch 1a):
- **Generated scripts:** values inside `${randomFrom(...)}` are written as escaped JavaScript strings, so text from an imported HAR, Postman or OpenAPI file or from the AI can no longer run as code in the k6 script.
- **Local workspace:** in local mode PerfAgent answers only at `localhost`, `127.0.0.1` and `::1`, so a web page cannot reach it by re-pointing its own domain at your machine (DNS rebinding). Add other names you use with `PERFAGENT_ALLOWED_HOSTS`.
- **Data files:** a plan's data-file name must be a plain file name (no folders or `..`) and its format one of csv, tsv, json, jsonl or txt.
- **What the AI sees:**
  - More secrets are removed before any text goes to the AI: cookies, password, session and token fields under any name (`user_password`, `newPassword`, `X-Session-Id`, `csrf_token`), escaped JSON in HAR bodies, HAR and Postman name/value headers, short Bearer tokens, AWS, GitHub, Slack, Google and Stripe keys, private key blocks, `user:password@` in URLs, IBANs and international phone numbers.
  - A HAR pasted into Conversation mode is trimmed to its requests first: response bodies are dropped and header values are hidden except content type and accept. Pasted collections are capped at 5 MB.
- **AI replies:** hosts in an AI reply are no longer turned into placeholders and swapped for your own host, and URL passwords can never come back in a reply.
- **AI failures:** logs, traces and the conversation record only the error type and the number of attempts, not the library's error text, which can repeat the prompt.

Batch 1b:
- **Saving to Git:** the target repository is cloned with links checked out as plain files, and an export that would write through or replace a link in the repository stops with a clear message, so a repository can no longer make PerfAgent write files outside it. Repository addresses are passed to git after `--`, and an SSH address must start with a letter or digit.
- **Gatling export:** every value in the simulation (names, paths, bodies, checks, the target address) is a fully escaped Scala string, and a status check that is not a number is left out, so plan text can no longer add Scala code.
- **JMeter export:** plan text can no longer call JMeter functions such as `${__groovy(...)}`: every `$` in names, paths, bodies and assertion strings is written as `${__char(36)}`, and only PerfAgent's own generators (`${uuid}`, `${randomInt(1,10)}` and similar, with number arguments) become functions. Quotes in attributes are escaped.
- **XML imports:** JMeter plans and JMeter XML results are read with `defusedxml` (now a dependency), which refuses DOCTYPEs and entities in every encoding.
- **Script upload and edit** accept up to 4 MB.

Batch 1c (hosted mode):
- **Execution routes** (preflight, explore, all Jenkins actions, script runs) are refused in hosted mode before any project lookup; running a script will need the editor role on its project once hosted runs exist.
- **Organization-wide views** (activity, AI traces, usage, AI quality, members, organization usage and export) are refused to people limited to some projects by `PERFAGENT_PROJECT_GRANTS`.
- **Invitations:** links carry the token after `#` (`/sign-in#invitation=…`), so it never reaches server or proxy logs; older `?invitation=` links still work. When the gateway sends `X-PerfAgent-Email`, an invitation only works for the address it was sent to; `PERFAGENT_INVITATIONS_REQUIRE_EMAIL=true` refuses invitations without it.
- **Git in hosted mode** needs `GIT_ALLOWED_HOSTS` and a host with public addresses, and never follows redirects. Every git call allows only https and SSH, and large-file (LFS) downloads are skipped.

Batch 1d (CI):
- **Security scans in CI:** the release checks now include a *Security scans* job: `pip-audit` on the locked Python dependencies, `npm audit` (high and above) on the frontend, `bandit` (medium and above) on the backend code, and a `gitleaks` scan of the whole Git history (`.gitleaks.toml` skips the fake keys in tests and one guide). Four orjson advisories with no fixed release are ignored until one ships; PerfAgent's own code never imports orjson.
- **Hosted load** (managed egress) only goes to a public address, so a verified site re-pointed at a private network receives nothing.
- **Site verification** connects to the exact address it checked (with the site's name for TLS) and reads at most 4 KB.
- **Security headers:** pages get a Content-Security-Policy (no plugins, no framing, scripts and data only from PerfAgent, forms only to PerfAgent), and https responses get Strict-Transport-Security.
- **Health** (`/api/health`) no longer shows the database host, name or schema revision in hosted mode.
- **List limits:** activity and traces accept at most 500, runs 500, trends 100, conversations 100.
- **Guardrail debug** logs counts, size and a fingerprint of each prompt, never its text. AI keys are kept as protected secrets in settings.
- After a second review: a request with two `X-PerfAgent-Email` headers is refused; the invitation token is removed from the address bar once read; HSTS is sent only in hosted mode; hosted git pins the checked address for every call (`http.curloptResolve`), refuses SSH, and refuses NAT64 and 6to4 addresses; site verification asks for uncompressed replies and gives up after 10 seconds overall; the top-bar usage total stays quiet for people without organization-wide access.
- Names in `PERFAGENT_ALLOWED_HOSTS` and trusted origins must be names you control: anything listed there is trusted as the workspace itself.

### Fixed
- **Test library with an outdated plan:** a plan that an older version saved in a shape the current checks refuse (for example request-rate stages that do not match the target rate) no longer makes the whole test list fail. The list shows it, and opening it says what is wrong (422) instead of a server error. Any saved item that fails the checks now gets that message.

### Changed
- **Release timeline counts tests that did not run:** a test with an approved baseline in an environment, approved before the release's latest run, that has no run for that release is listed as *Not run for this release*, and the release is Needs evidence instead of Ready. `missing` in `GET /api/projects/{id}/release-timeline`.

## 0.5.0 (10 December 2026)

### Added
- **gRPC steps (ENG-3):** a journey step can be a unary gRPC call (Review → step → *gRPC*). The step's path is the method (`/package.Service/Method`); the call goes to the target's host, on its own port if set, with TLS when the target is https. The service must have server reflection on, so no .proto file is needed. A step has a JSON request message (with `${name}` values), metadata, a timeout, the expected status (OK by default, or any gRPC status such as NOT_FOUND) and an optional reply field check, plus its own limits for call p95, call p99 and failed calls. The Report and HTML export show a *gRPC calls* table; each call counts once in the error rate. Verify shows each call as its own row; preflight checks that the port answers. k6 only (`k6/net/grpc`): other engines and hosted runs refuse gRPC steps, and plans with an HTTP request-rate target cannot have them yet. The practice shop can serve `perfagent.practice.v1.Prices/GetPrice` on port 8011 (`uv sync --group grpc`, then `--grpc-port 8011`; the symbol `MISSING` answers NOT_FOUND).
- **WebSocket steps (ENG-3):** a journey step can be a WebSocket session (Review → step → *WebSocket*): it connects to a path on the site under test, sends up to ten messages (with `${name}` values), optionally waits for a reply (text it contains or a JSON field value), stays connected for a set time and closes. Each step has its own limits for connect p95, reply p95 and failed sessions. The Report and HTML export show a *WebSocket sessions* table; each session counts once in the error rate. Runs with k6's `k6/ws`; Verify and smoke runs keep connections open for one second at most. JMeter, Gatling and Locust exports and hosted runs refuse WebSocket steps, and plans with an HTTP request-rate target cannot have them yet. Preflight opens and closes each socket. The practice shop has `/ws/prices` (subscribe, echo and a tick every 500 ms).
- **Page speed (R3):** Review → *Page speed* adds up to five pages (paths on the site under test) that Chrome opens while the load runs, using k6's browser module. Each page gets limits for largest paint p75 and failed visits; LCP p95, FCP, TTFB and CLS rules are also supported. Report and the HTML export show a *Page speed* table, and page rules are judged like other pass rules. Browser users are kept out of the API throughput, error rate and checks. Only the site under test loads; other sites (CDNs, analytics) are blocked. Chrome is found automatically or from `PERFAGENT_BROWSER_PATH`; a run with pages and no browser is refused with a clear message. Hosted (managed) runs refuse pages, smoke runs leave them out, and Locust, JMeter and Gatling exports note that page speed is k6 only. The practice shop serves `/shop` and `/shop/{id}` pages to practise on.
- **Tag pass rules (GAPS):** in Review a request can carry tags (*Tags for pass rules*, e.g. `writes`), and a pass rule can apply to *Requests tagged · writes*: its p95, other percentiles, average, maximum or error rate is measured over every request with that tag. k6 sends the tag on each request and its error sample and checks `http_req_duration{pa_tag_writes:1}`; PerfAgent's own verdict, reports, the requirements library and plan diffs read the same scope. Rules without a tag, and their requirement IDs, are unchanged. A rule's tag must be on some request; tag rules cannot limit the check pass rate, and Locust exports leave them out.
- **Imported results into plans (GAPS):** a report-only test made from an imported k6, JMeter, Gatling or Locust result has **Make a plan** in the Test Library. It creates a new draft test in the same project: each request name that states a path (`GET /api/cart`, `/login` or a full URL) becomes a request, weighted by how often it ran, with the success statuses the run saw, at the measured throughput. Names that are not paths are listed to add in Review; nothing is guessed. No AI, no traffic. `POST /api/plans/{id}/plan-from-result`.
- **HAR import fidelity (GAPS):** a HAR recording now keeps each request's query string, its useful headers (`Accept`, custom `X-…` headers; keys and tokens shown masked, captured tokens as `${var}`) and form or raw bodies, not only JSON bodies. Browser noise (cookies, user agent, referer and similar) is dropped, since k6 keeps the cookies the site sets during the test. Only the site the recording is mostly about is imported: calls to analytics, CDNs and other sites are left out with a note, and fonts, images, video and scripts are recognised by type as well as by name.
- **Purpose in Conversation (GAPS):** Describe → Conversation has *What must this test prove?* next to the draft, with the same purposes as Quick start (Release check, Planned peak, Breaking point, Spike, Endurance, Rate limit, Smoke). The built plan records it, so its report answers that question; Spike, Endurance and Breaking point also shape the load unless the conversation named a shape. Changing the purpose rebuilds the plan. `POST /api/chat/sessions/{id}/build` takes an optional `test_intent`.
- **Capacity planner (SCR-5):** the project dashboard has a *Capacity planner* per test: the highest load proven within its p95 and error-rate rules and the load where the rules first broke, each linked to its run, from every judged stage of the test's last 40 finished full runs. *What if we expect…* answers from those runs only: proven (with headroom), not safe (a run broke the rules at or below that load), or not tested yet, with the test to run next. Nothing is extrapolated. Results that vary between runs are flagged. `GET /api/plans/{id}/capacity`.
- **Test data manager (SCR-2):** Test Library → **Test data** lists every data file the project's tests use: rows, columns, the tests that use it and how each hands out rows. For *each row once* tests it shows the rows the latest full run needed and the rows to spare, or how many rows short the file is. **Replace rows…** uploads new rows for a file; it keeps the file's name, needs every column the tests use, and is refused when another project's tests share the file. Verified scripts keep the rows they were made with, so the list names the tests whose script needs generating again. Values never leave the server. `GET /api/projects/{id}/data-files`, `POST /api/projects/{id}/data-files/{data_file_id}` (not in hosted workspaces, like other data uploads).
- **Requirements library (SCR-3):** Project settings → Pass-rule sets now works as a library of reusable requirements across projects. Each set lists its rules ("p95 ≤ 800 ms, error rate < 1%") and the tests whose pass rules include it, with whether each test's latest finished full run meets it, judged from what the run measured even if the test's own limit is looser. Tests and runs open from the list. In Review, **Add to rules** (was *Apply*) adds a set's rules: a rule for the same measure and request replaces yours, your other rules stay (it used to replace them all). `GET /api/sla/usage`.
- **AI quality (AI-6):** Activity → **AI quality** shows how plans, Describe and report narratives score on the fixed evaluation sets without AI (scored live, cached ten minutes) and with AI (from runs saved with `python -m perfagent.evaluation.run --set … --planner ai --save`), the score history, the checks that failed, and AI calls, tokens, cost and cost per test created over the last 30 days, by step. `GET /api/ai-quality`; no AI call is made to show it.
- **Release timeline (SCR-4):** the project dashboard lists every release label and environment, newest first, with its release decision (Ready, Blocked, Needs evidence) and, per test, the latest full run's p95 (with the change from the previous release), error rate and throughput, each linking to its report. Smoke runs and runs without a release label are left out. `GET /api/projects/{id}/release-timeline`.
- **Report narrative check (AI-4):** `python -m perfagent.evaluation.run --set report` scores narratives over eight fixed runs: every figure traces to the run, the headline states the computed outcome, a failed run names the rule it missed, and the measured p95 is quoted. `--planner ai` scores the model's own narrative before the live fallback replaces an ungrounded one; the template scores 100% and CI holds it there.
- **First-run checklist on Home (SCR-8):** once a workspace has a project, Home shows *Get to your first report*: look at a finished test (the sample), create a project, describe the first test, verify and run it. It shows progress ("2 of 4 done"), opens the next step directly, counts only your own projects, has no sample step in hosted workspaces, and disappears when every step is done or you choose Hide.
- **Search (SCR-7):** **Search** in the header, or ⌘K / Ctrl K anywhere, jumps to any project, its dashboard or runs, any test, the last 50 runs with a report (verdict, release, environment and time) and every main screen. Typing ranks names that start with the words first; ↑ ↓ and Enter move and open.
- **Pass rules from history (FEAT-4):** Review → Pass rules → **Suggest from earlier runs** proposes p95, p99 and error-rate limits from the test's last full runs (at least three; smoke, stopped and sample runs are left out). Each says what it is based on ("from 41 to 52 ms, median 47 ms; 70 ms leaves about 35% headroom") and the rule the test has now; **Use this limit** updates the plan, which still needs approval.
- **Request inspector and Fix it in Verify (FEAT-3):** Verify test lists every request of each journey with its step name, method and path from the plan, status and time, and any connection error. A request that failed gets a plain *Fix it* note: a 404 on a path with `${cart_id}` points to Follow the test data, a 401 after a failed sign-in blames the sign-in, a refused connection, unknown host, timeout or certificate error names the cause, and 400/409/422/429/5xx each say what to change. A journey whose replies came back but whose checks failed, or that stopped early, says so. Reply bodies are still not kept; an unnamed request's URL is shown without credentials or query.
- **Ask about this run (FEAT-1):** every saved report has an *Ask about this run* box with suggested questions (Did it pass? What was slow? Which requests failed? What changed since the previous run?). Answers come from the run's own numbers; with AI they are written in plain words, and an AI answer that quotes a figure or a verdict not in the run is replaced by the report's own answer. `POST /api/runs/{id}/ask`; viewers may ask; nothing is saved.
- **Results from other tools (R4):** Test Library → **Import a result** reads JMeter (`.jtl`, CSV or XML), Gatling (`simulation.log`) and Locust (`*_stats.csv`) results as well as k6 summaries, up to 50 MB. JMeter and Gatling give exact percentiles, a per-request table with status codes and a timeline; Locust gives its own totals. Attached to a test, its whole-test latency and error-rate rules judge the run; the report says which tool produced it. No traffic is sent.
- **Describe accuracy score (AI-3):** `python -m perfagent.evaluation.run --set describe` scores Describe on 13 cases across eight domains: requests found, nothing extra, order, nothing unsafe, ids wired between steps, and a question instead of a guess for vague notes. Works with or without AI; CI holds the no-AI score at 95% or more.
- **Docs organized for everyone:** a five-minute [overview](docs/overview.md); all diagrams on one page, [PerfAgent in diagrams](docs/diagrams/README.md) (nine pictures, big picture first); screenshots kept separately in `docs/screenshots/` with the [gallery](docs/guides/screenshots.md); a shorter docs index with a *Start here* section. Finished plans and the November team briefing moved to the [archive](docs/archive/README.md).
- **Guided tour matches today's screens:** the Describe, Review and Verify stops describe Quick start, the summary-first Review and the readiness checklist.
- **Browser checks never hang:** every browser call has a 60 s limit and a run a 20 min ceiling (`PERFAGENT_UI_STEP_TIMEOUT_MS`, `PERFAGENT_UI_RUN_TIMEOUT_MS`); a stuck run fails with the name of the last check and closes its browser.
- **Lighter development server:** start the backend with `--reload-dir src` so the reloader watches only Python code (the whole-folder watcher kept a CPU core 60-80% busy).
- **Docs refreshed:** every guide uses today's button names and flow (Check everything, Preview two iterations, Review test plan, Try them on my site, Summary | Full plan); one explanation each for Verify, Describe modes and Git push access, linked from the rest; a *Try the sample project* section; architecture diagrams (system at a glance, one test end to end, organization isolation, Verify checklist, Git push access); and a step-by-step screenshot gallery with 69 current screens, including real sample-project runs.
- **Release budget values are rounded:** the dashboard's release budget table shows at most two decimals, for example "-1.37 %".
- **Sample project:** an empty workspace offers *Add the sample project* on Home and Projects (never added by itself); people who already have projects get a quiet *Add the sample project* line under their project cards until they add it. One click adds "Sample shop": a checkout journey on the practice shop with a smoke run and three recorded release runs (1.3, 1.4, 1.5), a report, a trend, a recorded 5% throughput regression and a Ready release decision. Its card is marked Sample, its report says it was recorded and offers **Run it yourself** (opens Verify when the practice shop is running, otherwise shows the command). Adding it twice gives one project; the sample is not counted in usage (runs, requests, projects or tests) and is not offered in hosted workspaces; deleting it removes everything it added.
- **One readiness checklist in Verify:** load engine, target, test data, script syntax, each journey and an optional smoke test, each marked Not checked, Checking, Ready or Needs a fix with a plain reason, and fixes only where something needs one. **Check everything** runs the checks that send no load (setup, syntax, then each journey once) and never starts a run. *Ready to load* shows only when every required check passed; the line under Start load test says what is still open. After a reload Verify remembers the last Verify test and smoke run for that script version. Journeys that worked in Describe's Try are noted, but still need Verify test.
- **Review warns when a rate test is too short:** if the steady part is shorter than three passes through the journey (with its pauses), Review says the measured rate will lag and suggests a length, for example "Run for at least 1 min".
- **Push to Git with this computer's Git sign-in:** Project settings → Git push access offers *Use this computer's Git sign-in* (any host: GitHub, Azure DevOps, GitLab, Bitbucket, others; https or SSH; nothing stored; checked with a dry-run push) or *Save an access token*, with the narrowest token to create for each host and a short "Why does pushing need a sign-in?".
- **Save to Git without a token every time:** save push access once in Project settings (encrypted, checked that it can push). **Save to Git** now sits in Verify's header and opens a dialog with the project's destination, an editable commit message, and a one-time token field only when needed.
- **Project cards show the latest run:** verdict and when, plus the target host, tests and environment.
- **Save to Git from the test list:** each test row has Save to Git, and the Git panel says whether pushes need a token.
- **Describe: try before Review, reopen anything:** Try them on my site uses the test account and marks requests that worked as Confirmed. Quick start is saved with the test, so a saved test reopens on the page it was made on, in any browser.
- **Describe that works from plain notes:** New test opens Describe directly. Notes such as "people browse products, add to cart and order" find the API description on the project's own site, pick the matching requests in a working order with ids passed between steps, explain each choice, and list what was left out. A test-account card replaces hidden `<…REDACTED>` values. Unfinished tests survive a reload.
- **Dark theme:** System, Light or Dark from the header or the account menu. A designed dark palette (layers, tuned status colours, readable actions), not an inversion; charts follow the theme.
- **Dashboard redesign:** the release decision leads, one strip of measurements, the trend with the requirement line, comparable runs as one panel, and a side column for running work and what needs attention. Filters open as a popover.
- **Describe redesign:**
  - A **Quick start** tab: paste a URL, cURL or notes, or drop an OpenAPI, Postman, HAR or JMeter file.
  - The test appears as five editable cards.
  - Each request has a panel for where its values come from, checks from a real reply, and headers.
  - Templates, a readiness footer and a machine-size hint.
- **Review summary first:** Review opens on the plan as one sentence, a **Before you approve** checklist with fixes in place (open the step, attach test data), and what we send and how load is applied. **Summary | Full plan** is remembered. **Ask PerfAgent to change it** is always open on the summary. The full plan shows issues once as quiet rows, one Must pass table that says which requirement each rule proves, jump links inside the step editor, and rarely used tools under **Journey tools**.
- **Clearer Try one request:** the confirmation says it reaches the real server, and AI can suggest checks from the masked reply.
- **Advanced steps:** wait-until steps, repeats, random item from a list, OAuth client credentials with token refresh, and form, multipart and XML bodies.
- **Run charts** in the workspace report, the live run and the HTML report.
- **Delete project:** confirmed by name, refused during a run, recorded in Activity.
- **API-only backend:** set `PERFAGENT_FRONTEND_URL` and the backend serves only the API.
- **Contributor tooling:** ESLint for the frontend; ruff formatting and linting in CI; pre-commit hooks, Dependabot, issue and pull-request templates; `CONTRIBUTING.md` and `SECURITY.md`.

### Changed
- **CSS cleanup:** 16 repeated CSS rules merged where nothing changes; the other repeats are deliberate overrides and stay.
- **Tests, Integrations and Project settings redesigned:** a compact project header and one-line row actions on Tests; a slim project bar and one surface per connection on Integrations; saved environments and pass-rule sets as rows beside their add form in Project settings.
- **Login token header:** a header on every request that uses the login token no longer marks the login step *Must fix* in the browser before the server review answers; it is a *Check*, as the server says.
- **Describe modes labelled:** Quick start is *Recommended*, Manual form comes next, Conversation is *Beta*.
- **Manual form is one form:** test name, purpose, the list of requests, traffic and pass rules, with one **Review test plan** button. The one-request form with CSV fields is below it under "One request with a data file".
- **Planned peak suggests 50 requests per second** in the Manual form as well (it was left empty and blocked drafting).
- **Path parameters:** a path typed as `/carts/{cart_id}/items` becomes `${cart_id}` automatically (it failed with "Endpoint coverage mismatch", and k6 would have sent the braces).
- **Server log:** every line has a time, including the web server's start, stop and request lines (they had none).
- **Guided tour:** Help works during the tour, and the Run stop fits on phones.
- **Planner:** finds where each sent value comes from, and marks guesses for the tester to confirm. AI planner evaluation 100% (was 88%); rules planner 100% (was 80%).
- **Python dependencies updated:** anthropic 2, openai 3.65, FastAPI 0.165, SQLAlchemy 2.1, Pydantic 2.14, pytest 9.
- **Frontend dependencies updated:** Vite 8.4, Vitest 5.1.2.

### Fixed

- Page speed: each visit waits for the first paint before closing, so First paint and Largest paint are recorded on small pages (they were missing and showed as 0 ms).
- A k6 rule whose metric recorded no values is reported as "No values were recorded" and leaves the run inconclusive, instead of passing at 0.
- Verify skips the Chrome page scenarios (they showed as journeys that sent nothing), lists each WebSocket session as its own row, and puts each check under its step; check lines no longer squeeze into a narrow column.
- Review shows rate limits as percentages (not ms), names the page or step of each rule, labels WebSocket step rules, and shows a WebSocket step's reply wait in the outline.
- **Dashboard capacity panel:** an unexpected reply no longer crashes the Dashboard (the GitHub Actions browser checks failed on it); the workloads and test data lists are guarded the same way.
- **Review findings follow test data (bug 78):** changing only the data file's columns or shared headers now refreshes Review's findings.
- **Members list loads reliably (bug 79):** opening Organization settings before the account details arrived left the members and sites lists empty; they now load as soon as the workspace is known to be hosted.
- **Browser checks on slow machines (bug 77):** a check that only reads the page retries for up to 3 s before it fails (`PERFAGENT_UI_CHECK_RETRY_MS`); checks that click or change something still run once.
- **Lint:** 15 React warnings down to 9 (typed text in Review inputs, the pipeline run time, the router reference).
- **Describe reads notes more carefully:** clauses that say what users do not do ("Nobody buys anything") no longer add a cart and an order; "browse" chooses reads only, never "add item to cart"; "enrol" finds `/enrollments`; a request that reads an item (a menu) comes before one that only refers to it (an order); `/courses` gives `course_id` (it gave `cours_id`) and `status` stays `status`.
- **Invitations:** an organization can no longer send a second invitation to an address that already has one waiting, or invite an existing member; both get a plain message.
- **Git never uses the server's own credentials by accident:** a push or read with no token now clears the credential helper unless the project chose this computer's sign-in in local mode; SSH addresses are refused outside local mode; git never waits for a prompt (closed input, `BatchMode` for SSH unless your gitconfig sets `core.sshCommand`); access checks time out after 60 s.
- **Past Review, found by a real run:** Ask PerfAgent can change the load ("5 requests per second for 30 seconds") without the AI failing, and lists the change in words; the Review sentence updates after Accept; clicking the load in the sentence opens its editor; the smoke test reaches the last step of long journeys; Start locally is the focused choice in the run dialog; the Report no longer says a rate requirement failed when k6 and the traffic panel say it was met.
- **Try them on my site** opens its own panel instead of the full request editor.
- **Describe, found by using it on the practice shop:**
  - Notes like "pages should load under 1 second" no longer make a 1-second test that Review refused. Describe also catches a too-short test before Review, and the error says to change it under Traffic.
  - "50 people", "customers", "visitors" and "shoppers" are read as users. When notes give people but no rate, the traffic line says the requests per second is an assumption.
  - After a reload, Try them on my site signs in with the attached test account (read on the server; the password never stays in the browser).
  - Review uses the journey Try proved instead of drafting again and guessing ids. Once everything works, the editor closes with a confirmation.
  - A suggested test name that clashes is renamed after a reload too.
  - The login step no longer shows a "normal for a login request" note under Before you approve.
  - The traffic line no longer says "over 0 min".
- **Projects:** a new project opens its Tests page after saving.
- **Project settings:** the Delete project card was hidden by a leftover style rule and now shows.
- **Dark theme:** radio buttons and checkboxes no longer show as bright white circles.
- 58 of 63 bugs found by hand testing in December 2026. The worst was that a test using a CSV of accounts could not be approved. The full list is in the features workbook.

## 0.4.0
- Organizations, members, verified sites and usage limits; PostgreSQL row-level security.
- Guided client test, one-page client summary and health-check offer.
- Exploration of requests and main transactions from traffic logs.
