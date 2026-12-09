"""Content for the PerfAgent team briefing. Edit here; build.py renders HTML and PDF."""

AS_OF = "29 November 2026"
COMMIT = "f9a3060"

NUMBERS = [
    ("47", "tracked features", "28 in use · 7 newly delivered · 6 partial · 6 planned"),
    ("782", "backend tests passing", "plus 41 frontend tests and 304 browser checks"),
    ("113", "documented API routes", "every route is in the OpenAPI registry"),
    ("3", "real-k6 acceptance runs", "peak, breaking point and rate limit"),
]

# (group, [(no, name, status, what it does, how to use it)])
# status: live | new | partial | planned | dependency
FEATURES = [
    (
        "Getting started",
        [
            (
                1,
                "Landing page, sign-in and invitations",
                "live",
                "Public page that explains PerfAgent, previews a release report and leads to the demo or the workspace.",
                "Open / and choose Try the demo or Sign in.",
            ),
            (
                2,
                "Interactive demo",
                "live",
                "A full sample workspace in the browser. Runs and verification are simulated, so no traffic is sent and no credentials are needed.",
                "Open /demo. Add ?view=review, verify or report to jump to a step.",
            ),
            (
                3,
                "Guided tour",
                "live",
                "Eight-stop tour that moves focus to the real controls on Home, Projects, each workflow step and Dashboard.",
                "Help · Guided tour in the header.",
            ),
            (
                4,
                "Projects and Test Library",
                "live",
                "Groups tests, scripts, reports and settings per application or client.",
                "Projects → open a project. Search tests, resume drafts, open the latest report.",
            ),
        ],
    ),
    (
        "Plan the test",
        [
            (
                7,
                "“What do you need to prove?”",
                "new",
                "Seven test purposes: release check, planned peak, breaking point, sudden spike, endurance, rate limit and smoke. Each sets a starting workload, requirement lines and the question the report will answer.",
                "First section of Describe. Pick a card, then fine-tune.",
            ),
            (
                34,
                "Requirement-to-result tracing",
                "new",
                "Write requirements in plain language, one per line. PerfAgent links each to a response check, pass rule or traffic target, and flags lines it cannot measure.",
                "Describe → What must be true for this release? Then Review → What must be true?",
            ),
            (
                5,
                "AI-assisted planning",
                "live",
                "Drafts a plan from endpoints or imports. Works without AI too: rules build the plan from the requests you give.",
                "Describe → Draft test plan. Everything stays editable in Review.",
            ),
            (
                6,
                "Conversational planning",
                "live",
                "Chat to refine a draft in ordinary language when an AI provider is configured.",
                "Describe → Conversation tab (enabled by configuration).",
            ),
            (
                29,
                "Seasonal load target",
                "new",
                "Turns last year's peak and a multiplier into a ramped target: 50 req/s × 2.5 = 125 req/s.",
                "Describe → Calculate from a previous peak.",
            ),
            (
                30,
                "Independent journey rates",
                "new",
                "Gives each journey its own request rate so a fast page can't hide a slow checkout.",
                "Review → Journey settings → Journey HTTP requests/s.",
            ),
            (
                8,
                "Test data and correlation",
                "live",
                "Uploaded datasets, generated values (IDs, emails, names) and values captured from earlier responses, such as a login token.",
                "Review → step editor → What it sends / Values saved for later steps.",
            ),
            (
                35,
                "Data preview",
                "new",
                "Shows two sample iterations with real values before any traffic is sent.",
                "Review → Preview two iterations.",
            ),
            (
                9,
                "Response checks",
                "live",
                "Status, body text, JSON field and timing checks, so a wrong answer counts as a failure even with HTTP 200.",
                "Describe request row or Review → Response checks.",
            ),
            (
                37,
                "Transaction discovery",
                "partial",
                "Drafts from endpoints, OpenAPI, Postman and HAR. Ranking critical journeys from real traffic is still to come.",
                "Describe → Import requests or a test.",
            ),
        ],
    ),
    (
        "Bring what you already have",
        [
            (
                36,
                "Import a k6 result",
                "new",
                "Turns a k6 summary file into an honest report-only test. No invented targets or plans.",
                "Test Library → Import k6 result.",
            ),
            (
                38,
                "Migrate a k6 script",
                "partial",
                "Extracts an editable plan from an existing k6 script and shows a table of what was preserved, changed or unsupported.",
                "Verify → Extract editable draft.",
            ),
            (
                16,
                "Git import and export",
                "live",
                "Exports a ready-to-run k6 framework to Git, or imports tests from a repository. Unchanged exports make no commit.",
                "Verify → Export to Git or run in Jenkins.",
            ),
        ],
    ),
    (
        "Run the test",
        [
            (
                10,
                "Script generation and history",
                "live",
                "Generates k6 (live) plus Locust, JMeter and Gatling (experimental) from the same plan. Every version is kept.",
                "Review → Approve & continue to Verify.",
            ),
            (
                11,
                "Verify before load",
                "live",
                "Checks syntax, readiness and that every request reaches the target, before any real load.",
                "Verify checklist: Validate syntax, Verify test, optional smoke test.",
            ),
            (
                12,
                "Local k6 execution",
                "live",
                "Runs k6 on this machine with live metrics, logs and stop control.",
                "Verify → Start load test.",
            ),
            (
                13,
                "Live monitoring and recovery",
                "live",
                "Progress, req/s, latency, errors and logs while running. Interrupted runs recover from the last checkpoint.",
                "Run step, or Test Library → Recover interrupted runs.",
            ),
            (
                27,
                "GitHub Actions and Azure Pipelines",
                "partial",
                "Launches the test on the client's own CI and brings the result back. Simulated and local checks pass; live provider acceptance is pending.",
                "Verify → Runs on, or Integrations.",
            ),
            (
                17,
                "Jenkins",
                "live",
                "Creates or updates a Jenkins job, triggers it and follows the build.",
                "Verify → Export to Git or run in Jenkins.",
            ),
            (
                26,
                "External run tracking",
                "live",
                "Tracks pipeline runs across restarts and retries imports.",
                "Runs → a pipeline run.",
            ),
            (
                28,
                "CI evidence and live telemetry",
                "partial",
                "Exported CI frameworks collect bounded samples, endpoint timings and per-request checks, so imported CI runs get the same evidence as local ones. Live runner measurements need a reachable receiver.",
                "Automatic in exported frameworks; Pipeline run → Runner measurements.",
            ),
            (
                22,
                "Scheduled regression runs",
                "live",
                "Schedules commit-pinned GitHub runs and posts one Activity notification per blocked report.",
                "Verify → Scheduled regression tests.",
            ),
        ],
    ),
    (
        "Understand the result",
        [
            (
                14,
                "Requirement-led reports",
                "new",
                "The report leads with the question, the answer and a card per requirement. HTML and JSON downloads carry the same evidence.",
                "Report step; Download → HTML or JSON.",
            ),
            (
                41,
                "Capacity by stage and throttling",
                "new",
                "Per-stage load, latency and errors with a one-sentence answer: highest tested load that held, first breach, spike recovery, endurance drift, or where throttling began. HTTP 429 counted separately.",
                "Report → Capacity by stage.",
            ),
            (
                31,
                "Sustained traffic evidence",
                "new",
                "Shows whether the target rate was held through the whole steady phase, not just on average.",
                "Report → Traffic delivery.",
            ),
            (
                32,
                "Failure investigation",
                "partial",
                "Groups failures by endpoint and status, links to example log lines, and suggests a next check for 404, 429, 5xx and no-response.",
                "Report → Inspect failure evidence.",
            ),
            (
                39,
                "AI diagnosis and next experiment",
                "partial",
                "AI narrative based only on recorded numbers. Evidence-linked hypotheses and proposed follow-up experiments are next.",
                "Report → What happened.",
            ),
            (
                19,
                "Observability",
                "live",
                "Links Grafana and Prometheus, and compares service metrics before and during the run when configured.",
                "Monitoring page; Report → Service metrics.",
            ),
        ],
    ),
    (
        "Decide on the release",
        [
            (
                15,
                "Dashboard and release readiness",
                "live",
                "Approve a baseline, set budgets, and get Ready / Blocked / Needs evidence for every later run. Trends and comparisons across runs.",
                "Report → Make this run the baseline; Dashboard.",
            ),
            (
                24,
                "CI release gate",
                "live",
                "A pipeline step that passes or fails a release from a saved JSON report.",
                "python -m perfagent.ci.release_gate report.json",
            ),
            (
                33,
                "Same answer on every runner",
                "partial",
                "Local and CI runs give the same decision on screen, in HTML and in JSON. Hosted acceptance is open.",
                "Automatic.",
            ),
        ],
    ),
    (
        "Platform and trust",
        [
            (
                23,
                "Security safeguards",
                "live",
                "Redacts secrets before AI, protects browser writes, validates uploads, scopes projects and bounds execution.",
                "Automatic.",
            ),
            (
                40,
                "AI guardrails and evaluations",
                "partial",
                "Ten-domain planner evaluation and number-checked narratives. More adversarial cases are planned.",
                "python -m perfagent.evaluation.run",
            ),
            (
                20,
                "Managed access and roles",
                "dependency",
                "Project grants and roles are tested locally. Invitations, MFA and session expiry need the organization gateway.",
                "Hosted deployment.",
            ),
            (
                21,
                "Managed k6 execution",
                "dependency",
                "Isolated, no-network workers with brokered egress are built. Linux and PostgreSQL staging verification is pending; disabled until then.",
                "Hosted deployment.",
            ),
            (
                44,
                "Hosted identity and worker acceptance",
                "dependency",
                "Staging verification of gateway, MFA, worker isolation and database isolation.",
                "Needs staging.",
            ),
            (
                18,
                "Continuous integration for PerfAgent",
                "live",
                "GitHub Actions runs backend, real-k6, frontend and Chrome checks on every pull request.",
                ".github/workflows/release-checks.yml",
            ),
        ],
    ),
    (
        "Planned",
        [
            (
                42,
                "Browser and hybrid workloads",
                "planned",
                "Browser journeys with Web Vitals alongside API traffic.",
                "—",
            ),
            (
                45,
                "External notifications and issue trackers",
                "planned",
                "Slack, email, Jira or Azure Boards delivery of regressions.",
                "—",
            ),
            (
                46,
                "Distributed runners and more engines",
                "planned",
                "Multiple load generators; live JMeter and Gatling; gRPC and WebSocket evaluation.",
                "—",
            ),
            (
                47,
                "Optional agent hub",
                "planned",
                "Enter PerfAgent from a shared agent hub with the same project checks.",
                "—",
            ),
            (
                43,
                "Accessibility acceptance",
                "planned",
                "Manual Safari VoiceOver walkthrough of the full workflow.",
                "—",
            ),
            (
                25,
                "Hub, distributed runners and protocols",
                "planned",
                "Umbrella item for the three entries above.",
                "—",
            ),
        ],
    ),
]

STATUS = {
    "live": ("In use", "ok"),
    "new": ("New this week", "brand"),
    "partial": ("Partial", "warn"),
    "planned": ("Planned", "muted"),
    "dependency": ("Needs infrastructure", "info"),
}

# (title, screenshot, purpose, what you do there)
SCREENS = [
    (
        "Landing page",
        "landing.png",
        "Public introduction with a live release-budget example.",
        "Try the demo · Sign in",
    ),
    (
        "Home",
        "home.png",
        "Your work queue: runs in progress, latest results and shortcuts.",
        "Create a test · Continue work · Open dashboard",
    ),
    (
        "Projects",
        "projects-redesign.png",
        "All applications or clients, each with its own tests and settings.",
        "Create project · Import from Git · Open a project",
    ),
    (
        "Test Library",
        "test-library-redesign.png",
        "Every test in a project with its latest report and Git framework.",
        "Create test · Resume draft · Import k6 result · Recover runs",
    ),
    (
        "1 · Describe",
        "describe-redesign.png",
        "Choose what to prove, the target, the requests, requirements and traffic.",
        "Pick a purpose · Add requests · Write requirements · Draft test plan",
    ),
    (
        "2 · Review plan",
        "review-plan-redesign.png",
        "Everything that will be sent, before any traffic: journeys, data, checks, load and rules.",
        "Edit steps · Ask AI to change the plan · Preview data · Approve",
    ),
    (
        "2 · Review: requirements",
        "review-requirements.png",
        "Each requirement shows whether something measures it.",
        "Link or unlink evidence · Add requirement",
    ),
    (
        "3 · Verify",
        "verify-redesign.png",
        "Syntax, readiness and a one-user request check, then the launch card.",
        "Verify test · Run smoke test · Choose where it runs · Start load test",
    ),
    (
        "4 · Run",
        "live-run-redesign.png",
        "Live progress, throughput against target, latency, errors and logs.",
        "Watch · Stop run · Copy run link",
    ),
    (
        "5 · Report",
        "release-report.png",
        "Question, answer, requirement scorecard, release decision and all evidence.",
        "Download HTML/JSON · Make baseline · Run again · Compare",
    ),
    (
        "5 · Report: capacity by stage",
        "report-capacity.png",
        "Stage-by-stage load and latency with the breaking point or throttling point.",
        "Read the answer · Inspect breached stages",
    ),
    (
        "Dashboard",
        "release-dashboard.png",
        "Release decision per test, trends and run history for different audiences.",
        "Switch audience · Filter · Compare runs",
    ),
    (
        "Compare runs",
        "compare-runs.png",
        "Two runs side by side with per-endpoint changes.",
        "Pick baseline and candidate · Share link",
    ),
    (
        "Runs",
        "runs-list.png",
        "Local, imported and pipeline runs in one list.",
        "Filter in progress / needs attention · Open",
    ),
    (
        "Pipeline run",
        "external-run.png",
        "Progress of a GitHub or Azure run until its report is imported.",
        "Open pipeline · Retry import · Open report",
    ),
    (
        "Integrations",
        "integration-setup.png",
        "Where k6 runs and how results come back: Git, GitHub, Azure, Jenkins, VM, Grafana.",
        "Connect a provider · Create a result publisher",
    ),
    (
        "Project settings",
        "project-settings-presets.png",
        "Defaults and reusable environments, pass-rule sets and workloads.",
        "Save presets",
    ),
    (
        "Monitoring",
        "monitoring-redesign.png",
        "Links to Grafana and Prometheus dashboards.",
        "Link dashboard · Check target",
    ),
    ("Activity", "activity-redesign.png", "Workspace history and AI call traces.", "Review actions and AI usage"),
]

NEXT = [
    (
        "Now",
        "Clean up the repository",
        "21 of 26 items done: dependencies fixed, dead files removed, docs consolidated, tests renamed. Open: merge the CSS layers (with screenshot comparison), Postgres and ruff in CI, remote branches. /legacy is kept for now (see section 8).",
    ),
    (
        "Now",
        "Team hands-on testing",
        "Walk through docs/getting-started/testing-guide.md and collect feedback per section.",
    ),
    (
        "P0",
        "Hosted acceptance",
        "Live GitHub and Azure runs (pass, fail, cancel) and staging checks of sign-in, MFA, worker and database isolation.",
    ),
    (
        "P1",
        "What to test next",
        "Report proposes one follow-up experiment as a reviewable change, e.g. finer steps around a breaking point.",
    ),
    (
        "P1",
        "Demo refresh",
        "Show the purpose picker, requirement scorecard and capacity answer in /demo for prospects.",
    ),
    (
        "P1",
        "Close smaller gaps",
        "Purpose picker in chat mode · convert imported results into plans · HAR migration · tag-scoped rules · per-step pacing.",
    ),
    ("P1", "AI evaluations", "Ambiguous goals, missing evidence and unsafe suggestions in the planner evaluation set."),
    (
        "P2",
        "Broader coverage",
        "Browser and hybrid tests, distributed runners, notifications and issue-tracker delivery.",
    ),
]
