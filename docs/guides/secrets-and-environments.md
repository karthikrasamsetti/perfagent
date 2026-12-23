# Secrets and environments

[Back to PerfAgent](../../README.md) · [Bot protection and sign-in](bot-protection-and-sign-in.md) · [Integrations](integrations.md) · [Operations](../reference/operations.md#secret-store)

A project can hold its **environments** (staging, production, …) and an encrypted **secret store**. Tests refer to a secret by name, so API keys, client secrets and passwords never sit in a test, a script, a report or an export.

## Environments

**Project settings → Environments and secrets → Add environment.** Each environment has:

- **Name**, such as `Staging` or `Prod`. A test picks its environment in Review; names are matched ignoring capital letters.
- **Target**: the site's base address. The secret store sends values only to this address.
- **Sign-in addresses** (optional, up to 5): sign-in or identity-provider sites the test also needs, such as `https://login.example.com`.
- **Data file**, **Max users** and **Max req/s** (optional). A run that would go above a limit is refused, and k6 is held to the req/s limit.
- **Production**: before a full or smoke run, PerfAgent asks you to type the environment's name, with the same capital letters.

If this browser had saved environment presets, a banner offers **Add these to the project** or **Forget browser presets**.

## Secrets

In an environment's card, or under **Every environment**, choose **Add a secret**:

- **Name**: capital letters, digits and `_`, starting with a letter, up to 40 characters (`API_KEY`, `CLIENT_SECRET`).
- **Value**: typed once. After saving, PerfAgent shows only **set**; it never shows the value again. **Replace** saves a new value; **Delete** removes it.

A secret in an environment wins over one with the same name under **Every environment**. In a hosted workspace only admins and owners can add, replace or delete secrets; everyone else sees the names.

## Using a secret in a test

Write `${secret:NAME}`, or pick it with **Insert secret** in Review:

| Place | Example |
| --- | --- |
| Header value | `Authorization: Bearer ${secret:API_TOKEN}` |
| Request body or raw body | `{"apiKey": "${secret:API_KEY}"}` |
| OAuth client secret | Review → Sign-in and access → client secret → pick a store secret |
| Sign-in fields, one-time code seeds, browser journey hidden values | wherever `${env:PERF_FILL_…}` worked before |

A secret cannot go in a path, a query string, a target or sign-in address, a check, a captured value, a name or a pass rule, because those are copied into reports. Review names the field if you try.

`${secret:API_KEY}` is the same value as `${env:PERF_FILL_API_KEY}`. On your own computer, PerfAgent looks for a value in this order:

1. the test's environment in the secret store;
2. the project's **Every environment** secrets;
3. `PERF_FILL_API_KEY` in `.env` (local workspaces only).

If a value is missing, the run stops before any load and lists every missing name and where to set it.

## What PerfAgent checks before sending a stored value

- The test has an environment, and every address it sends to is that environment's target or one of its sign-in addresses (including the OAuth token address and sign-in sites).
- The run stays within the environment's max users and req/s.
- The script is the one PerfAgent generated. An edited or imported script gets no stored values; use `.env` for those.
- On a production environment, you typed its name.

Values reach k6 only through its process environment. Run logs, Verify answers, the live run screen, checkpoints and reports hide each value (also in base64, URL-encoded and JSON-escaped form), and values are cleared once the report is saved. One thing PerfAgent cannot hide: if the site you test sends a secret back in its own response, anyone who can edit the test could see it there.

## Move to secret store (client secrets saved before F8)

Older tests may hold an OAuth client secret as plain text. Review → **Sign-in and access** shows **Move to secret store**: choose a name and an environment, and PerfAgent moves the saved value into the store on the server and puts `${secret:NAME}` in the test. The value never passes through your browser. Verify warns while a test still holds a plain client secret, with how many saved versions hold it; saved versions are not changed. A new client secret can no longer be typed into a test.

## Exports and CI

Exported k6 frameworks read each secret as `PERF_FILL_<NAME>` and list it as a required CI secret, mapped in the GitHub Actions, Azure Pipelines, Jenkins and GitLab files. Set it in your CI's secret settings. An export is refused if a stored value would be written into a file. JMeter, Gatling and Locust exports refuse tests that use secrets for now.

## Not yet

- Hosted runs that use secrets are refused until the hosted worker can pass values safely.
- Signed requests (HMAC) and moving APM keys into the store come in F8.1.
