# Bot protection and sign-in

> **Secret store (F8):** every `PERF_FILL_*` value here can also come from the project's secret store as `${secret:NAME}` (the same value as `PERF_FILL_NAME`); `.env` stays the local fallback. See [Secrets and environments](secrets-and-environments.md).

Many client sites put two things between a load test and the app: **bot protection** (Cloudflare, Akamai, AWS WAF, Azure Front Door, Imperva) and **sign-in**, often single sign-on with a one-time code. This guide shows how PerfAgent gets past both without putting a secret in a plan, a script, a report or Git.

Everything is in Review → **Sign-in and access**.

## One rule: names, not values

A bypass value, a password or a code seed is never typed into PerfAgent. You give it a **hidden value name** such as `PERF_FILL_BOT_BYPASS`, and you put the value in `.env` where PerfAgent runs:

```
PERF_FILL_BOT_BYPASS=the-value-the-client-gave-you
PERF_FILL_PASSWORD=Practice-123
PERF_FILL_TOTP_SEED=JBSWY3DPEHPK3PXP
```

Restart PerfAgent after you change `.env`. In CI, add the same names as CI secrets. The exported pipeline lists them, and the script stops at once if one is missing.

Wherever a value goes, you can write:

| You write | PerfAgent sends |
| --- | --- |
| `alice@example.com` | that text |
| `${email}` | the `email` column of the test's data file, one row per user |
| `${env:PERF_FILL_PASSWORD}` | the hidden value |
| `${totp:PERF_FILL_TOTP_SEED}` or `${totp:totp_seed}` | a fresh 6-digit one-time code made from that seed (RFC 6238) |

Passwords, secrets and code seeds must be a column or a hidden value. Review refuses plain text for them.

## Bot protection

**Signs you are blocked:** Verify shows **Blocked by bot protection (Cloudflare)** above the results, the report has a **Blocked by bot protection** finding, or a run stops early with "blocked by bot protection". PerfAgent stops a run once more than 20% of a user's requests are blocked. Results from a blocked run measure the block, not the site.

There are two fixes. Both need the client.

1. **A bypass header (best).** Ask the client for a header that their bot protection lets through, for example `X-Load-Test: <value>`. In **Bot protection**, choose **Add a bypass header**, enter the header name and a hidden value name, and put the value in `.env`. The header goes to the target only, never to a sign-in site. To give every new test of a project the same header, set it in **Project settings → Git and CI options → Bot protection bypass**.
2. **Allow-list the load machines.** Open **Addresses to allow-list**.
   - On your own computer, **Find this computer's address** asks one outside service (`api.ipify.org`) for your public address. Nothing is sent until you press it.
   - On hosted PerfAgent, the operator lists the load machines in `PERFAGENT_EGRESS_ADDRESSES`.
   - Hosted CI runners (GitHub, Azure DevOps, GitLab) use wide address ranges that change, so use the bypass header there, or self-hosted runners with fixed addresses.

PerfAgent never tries to get around protection the client did not open, and never solves CAPTCHAs.

**Before you run** has a **Sign-in and access** row. It needs a fix when the last run of this version was stopped by bot protection, and it warns when requests were blocked.

## Sign-in

Choose **How test users sign in**. Prefer the methods higher in this list:

1. **Client ID and secret.** For APIs that accept a service token (OAuth2 client credentials).
2. **Test accounts sign in.** For the app's own sign-in request, such as `POST /auth/login`, or a **password grant** at the identity provider: Keycloak "Direct access grants", Okta's resource-owner password grant, or Entra ROPC without MFA. For a password grant, enter the token URL and choose **A form**.
   - **One-time code:** tick **The accounts also type a one-time code**. Enter the code URL and the seed (a hidden value or a data column). PerfAgent sends the ticket from the first reply with a fresh code.
   - **Sessions:**
     - **Each user signs in once** (the default) keeps the token and refreshes it before it expires.
     - **A pool** signs that many accounts in before the load starts and shares them out.
     - **One account for everyone** is only for tests shorter than the token's life.
   - **Sign-ins per second** (default 5, at most 50) spaces sign-ins out, so the identity provider is never the thing under load.
3. **Sign in through a browser.** For single sign-on pages that plain requests cannot walk: authorization code with PKCE, MFA or SAML.
   1. List the steps Chrome takes. Each one opens a page, types, clicks, presses a key, waits for something, or expects some text.
   2. Name the sign-in sites the browser may open, such as `https://login.example.com`. Everything else is blocked.
   3. Say where the site keeps the session: local storage, session storage or a cookie, and its key or cookie name.

   Before the load, Chrome signs each account in once, at most 10 a second, and the test sends each session as `Authorization: Bearer …` or as the cookie. Verify signs one account in. Captured sessions stay in the run folder and are deleted when the run ends. When a test outlasts the sessions (**A session lasts**), it stops with "sessions expired".

Account and browser sign-in are k6 only.

## What Before you run checks

The **Sign-in and access** row appears when a plan uses any of these. It checks:

- every hidden value name is set, and every code seed is valid base32;
- the sign-in plan is safe:
  - a shared session lasts the whole test;
  - more users than MFA accounts warns that codes may be refused as already used;
  - a large pool says how long signing in takes;
  - no repeating step calls the sign-in URL;
- bot protection, as above.

## In CI

Export the framework as usual. Then:

- Every hidden value name the test reads is listed as a required secret and in the CI file's secrets.
- For browser sign-in, the export adds `tests/<test>/perfagent-capture.js` and `scripts/browser_sign_in.py`. `run-tests` runs that script before the test, which signs the accounts in through Chrome on the runner. The accounts come from the test's CSV file, and the sessions file is gitignored and deleted after the test.
  - Hosted GitHub and Azure Ubuntu runners have Chrome.
  - On GitLab, use the `grafana/k6:latest-with-browser` image.
- The export stops if a hidden value set where PerfAgent runs would end up in any file.

## Practise on the practice shop

The practice shop (port 8010) has every hurdle, so you can try each method without a client site. See [the practice API guide](practice-api.md#sign-in-hurdles-mfa-single-sign-on-and-bot-protection-f6).

- **MFA accounts:** `/practice/mfa-users.csv` lists 20 accounts (password `Practice-123`, shared seed `JBSWY3DPEHPK3PXP`). They sign in at `/auth/login` then `/auth/mfa`.
- **Single sign-on:** `/shop/sso` signs in through the practice identity provider on the other loopback name. For browser sign-in, set the steps as below, set the sign-in site to the other name (for example `http://localhost:8010` when the target is `http://127.0.0.1:8010`), and use the local storage key `practice_access_token`:
  1. open `/shop/sso`;
  2. type `${email}` into `#username`;
  3. type `${password}` into `#password`;
  4. type `${totp:totp_seed}` into `#code`;
  5. click `button[type=submit]` (opens a page).
- **Bot protection:** `POST /practice/bot` with `{"mode": "cloudflare"}` (or `akamai`, `aws_waf`, `rate`). Add `bypass_header` and `bypass_value` to practise the bypass.
