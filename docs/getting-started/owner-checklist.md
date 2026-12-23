# Your checklist: what only you can do

> **Internal.** Things Claude cannot do for you: pushing, running real apps, live CI runs, paid AI calls and accounts. Do them one at a time, in this order. When you finish one, tell Claude its letter and paste what you saw. Claude ticks it off in [plan-real-world-acceptance.md](../status/plan-real-world-acceptance.md) section 5 and fixes anything that broke, with a test first.

| Letter | Item | Time | Needs |
| --- | --- | --- | --- |
| A | Push develop | 1 min | Nothing |
| B | Real apps check (R1) | ~2 h, any number of sittings | Docker Desktop |
| C | Public practice sites, one user (R2) | 20 min | Internet |
| D | Juice Shop count matches (R3) | 10 min | B part 1 |
| E | One live CI run with Machines = 2 (S3 live) | 20 min | GitHub or Azure repo |
| F | Real user limit on Juice Shop (S4/R6) | 30 min | B part 1 |
| G | AI scores with your real key (R4b) | 15 min, small cost | AI key in `.env` |
| H | Secret store questions (R5c): **done 23 Dec, all recommended** | 5 min | Nothing |
| I | APM read-only account (F1 live) | 15 min per vendor | A vendor account |
| J | One browser journey on a real app (F2 live) | 15 min | B part 1, Chrome |
| K | One CI run from two regions (F3 live) | 30 min | Two self-hosted runners |
| L | Look at a branded client report (F4) | 10 min | Chrome, your logo |
| M | A full run with made rows (F5) | 20 min | A test that signs up or signs in |
| N | A site behind bot protection (F6) | 30 min | A site you may load, the client's permission |
| O | Sign in to a real identity provider with a one-time code (F6) | 45 min | A developer tenant or the Keycloak in B |
| P | Open a client link as a client would (F7) | 15 min | Nothing |
| Q | Use the secret store on the practice shop (F8) | 15 min | Nothing |

## A. Push develop

```bash
git push origin develop
```

## B. Real apps check (R1)

Follow [real-world-check.md](real-world-check.md), parts 0–4. Fill in its notes table as you go and paste it to Claude. You can paste one part at a time.

## C. Public practice sites, one user (R2)

Part 5 of [real-world-check.md](real-world-check.md). Only Verify and the smoke test. Never start a load test on these sites.

## D. Juice Shop count matches (R3)

After a short load test on Juice Shop (part 1 of the guide), compare these two numbers:
- the report's total request count;
- Juice Shop's own request counter at http://127.0.0.1:8021/metrics. Note it before and after the run, and take the difference.

They should agree within 1%. Paste both numbers to Claude.

## E. One live CI run with Machines = 2 (S3 live)

1. Export the framework again, so the repo gets the new pipeline files.
2. In **Where should k6 run?**, choose GitHub Actions or Azure Pipelines and set **Machines** to 2.
3. Run it, then paste the link to the pipeline run.

Check that:
- two load jobs ran;
- one results job merged them;
- the report shows the full request count.

## F. Real user limit on Juice Shop (S4/R6)

On your Juice Shop project, run load tests at 1,000, then 2,000, then 5,000 users. Stop as soon as **This machine** turns red or the report says the load machine was the bottleneck. Paste the highest level that ran cleanly, and the load machine's CPU at that level.

## G. AI scores with your real key (R4b)

```bash
.venv/bin/python -m perfagent.evaluation.run --planner ai --save --json eval-plan.json
.venv/bin/python -m perfagent.evaluation.run --set describe --save
.venv/bin/python -m perfagent.evaluation.run --set report --save
.venv/bin/python -m perfagent.evaluation.run --set verify --save
```

Open the AI quality screen and paste the scores, plus any failed case.

## H. Secret store questions (R5c)

**Done 23 December 2026:** the owner chose "use recommended" for all seven. F8 is being built.

The secret store keeps client passwords and keys out of plans. Answer each question, or reply "use recommended" to accept all the recommendations below. The full design is in [secret-store-plan.md](../development/secret-store-plan.md).

| # | Question | Recommended |
| --- | --- | --- |
| 1 | In hosted mode, who may set secrets? | Admins only |
| 2 | Show the last 4 characters of long values, or only "set"? | Only "set" |
| 3 | Refuse hosted runs that use secrets in the first version? | Yes, until the Docker worker can pass them safely |
| 4 | Send secrets only to their environment's site? | Yes |
| 5 | Scrub plain-text secrets from old snapshots? | No. Keep snapshots as they are and warn on screen |
| 6 | Refuse secrets in URL query strings for now? | Yes |
| 7 | Production environment: extra confirmation or blocked from load? | Extra confirmation, where you type the environment's name |

## I. APM read-only account (F1 live)

For one vendor you use (Datadog, New Relic, Dynatrace or Azure Monitor):
1. Create a read-only key.
2. In PerfAgent, go to Integrations → **Server metrics**, enter the key and select **Test**.
3. Run a short test against an app that vendor monitors.
4. Paste what the report's server section says.

Never paste the key itself into chat.

## J. One browser journey on a real app (F2 live)

With Juice Shop running:
1. Set `PERF_FILL_JUICE_PASSWORD` in `.env` to a Juice Shop test user's password, then restart PerfAgent.
2. Go to Review → **Browser journeys** and add one journey:
   - open `/#/login`;
   - click `.close-dialog` to close Juice Shop's welcome banner, which otherwise covers the form;
   - type the email into `#email`;
   - type the hidden value `PERF_FILL_JUICE_PASSWORD` into `#password`;
   - click `#loginButton`;
   - wait for `.mat-toolbar`.
3. On Verify, select **Try in browser**.
4. Paste the step results, including any screenshot of a failed step.

## K. One CI run from two regions (F3 live)

Do E first: the same pipeline must work on one region.
1. Register two self-hosted GitHub runners with different labels, for example `eu-west` and `us-east`. A second machine, or a cloud VM, works.
2. In PerfAgent, open Project settings → Git and CI options → **Load regions**. Add both regions with their labels and save.
3. Export the framework again, then start the run. The dialog shows **Load from** instead of **Machines**.
4. Paste the pipeline link and the report's **By region** table.

Check that each region's job ran on its own runner, and that the regions started less than 30 seconds apart.

## L. Look at a branded client report (F4)

1. Open Project settings → **Client report branding**. Enter your company name and the client's, pick your accent colour and upload your logo (PNG or JPEG, up to 100 KB). Save.
2. Open any saved report of that project, then **Download** → **Client report (PDF)**.
3. Open the PDF and check:
   - it has exactly two pages;
   - page 1 reads well to someone who is not technical;
   - your logo is sharp and the colour looks right.
4. Say what you would change in the wording or layout. Also attach the PDF, unless it holds client details.

## M. A full run with made rows (F5)

1. Open a test that signs up or signs in on the practice shop or a real app you may load. In Review → **Test data**, choose **Make rows** and keep the email column (`user{n:05}+{run}@example.test`). Set rows to about twice the users × iterations you plan. Add a password column of kind **Secret from .env** if the site needs one, and set that `PERF_FILL_` value in `.env`.
2. Press **Show sample**, then **Use these rows**, and leave **Use the rows** on **Each row once**. Use the email column in the sign-up or sign-in request.
3. Approve, open Verify and check that **Test data** says Ready (or warns of a thin margin). Run the full test twice.
4. Check that both runs passed, that no email was refused as already taken, and that the second run used new emails. Say what was unclear.

## N. A site behind bot protection (F6)

Only use a site you may load, with the client's written permission.

1. Run a short smoke test on the site **without** a bypass header. Check that Verify or the run says **Blocked by bot protection** and names the vendor (for example Cloudflare). If nothing blocks you, say so: that is also useful.
2. Ask the client for a bypass header, or ask them to allow-list the address from Review → **Sign-in and access** → **Addresses to allow-list**.
3. Add the header in Review by name, put its value in `.env` as `PERF_FILL_BOT_BYPASS=…`, restart PerfAgent and run again.
4. Check that the second run is not blocked, and that the value appears nowhere in the plan, the report or an exported framework. Say what was unclear.

## O. Sign in to a real identity provider with a one-time code (F6)

1. Make a free Keycloak, Okta or Entra developer tenant (or use the Keycloak in `real-world/docker-compose.yml`). Create two test accounts with an authenticator (TOTP), and keep their setup seeds.
2. Put the accounts in a CSV with `email`, `password` and `totp_seed` columns.
3. In Review → **Sign-in and access**, choose **Sign in through a browser**. Enter the steps of the tenant's sign-in page and its address as a sign-in site. Choose where the app keeps the session.
4. If the tenant allows a password grant (Keycloak "Direct access grants"), also try **Test accounts sign in** with **A form**.
5. Verify, then run for two minutes. Check that each account signed in once, the load reused the sessions, and nothing failed with 401. Say what was unclear.

## P. Open a client link as a client would (F7)

Links work only in hosted mode, which cannot run tests yet. So make one run in a throw-away database first, then open the same database in hosted mode. Keep your normal PerfAgent running; this uses ports 8090 and 8091.

1. Start a scratch PerfAgent in local mode on the throw-away database:
   `DATABASE_URL=sqlite:///hosted-trial.db uv run uvicorn perfagent.api.app:app --port 8090`
   Open http://127.0.0.1:8090, run the sample project's test or a short smoke test on the practice shop, and wait for the report. Stop it with Ctrl+C.
2. Start the same database in hosted mode, with the development gateway (testing guide §11):
   `PERFAGENT_ACCESS_MODE=managed PERFAGENT_GATEWAY_SECRET=dev-gateway-secret-at-least-32-characters PERFAGENT_WORKSPACE_MEMBERS='["founder"]' DATABASE_URL=sqlite:///hosted-trial.db uv run uvicorn perfagent.api.app:app --port 8090`
   and in another terminal `uv run python scripts/dev_gateway.py`.
3. Open http://127.0.0.1:8091/workspace, open that report and choose **Share with client**. Enter a client name, keep 30 days, **Make link**, **Copy link**.
4. In a private window, open the link but change the port to **8090** (no gateway, as a client would reach it). Check:
   - it shows the client report with your branding and nothing else: no requests, data or logs;
   - the tab title says only "Performance report".
5. Back in the workspace, check that **Project settings → Client links** lists the link as opened once. Revoke it, then reload the private window. It must say "This link has expired or was turned off."
6. Stop both terminals and delete `hosted-trial.db`. Say what was unclear.

## Later (no rush)

- **C1:** a pilot on one client's test environment, cross-checked with their current tool. Do this after B–D.
- **R7:** your company's staging app.
- **R5d:** an outside penetration test before hosting for clients.

## Q. Use the secret store on the practice shop (F8)

1. Open the practice-shop project → Project settings → **Environments and secrets** → **Add environment**: name `Staging`, target `http://127.0.0.1:8010`. Save.
2. In Staging, **Add a secret**: name `SHOP_TOKEN`, any value. Check that the table shows only **set**.
3. Open a test of that project. In Review, set its environment to Staging, add a header `X-Shop-Token` and use **Insert secret** → `SHOP_TOKEN`. Approve, then Verify and run a short test.
4. Check that the run worked, and that the value appears nowhere: Verify, the live log, the report, the downloaded HTML and the exported framework (which should list `PERF_FILL_SHOP_TOKEN` as a CI secret).
5. Edit Staging, tick **Production**, and start the run again: it must ask you to type `Staging` exactly.
6. If a test has an OAuth client secret from before, open Review → Sign-in and access → **Move to secret store**. Say what was unclear.
