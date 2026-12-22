# Share a report with a client

A share link lets a client open a run's client report, or a comparison of your recent releases, in any browser without a PerfAgent account. Links work in hosted PerfAgent only.

## What the client sees

- **From a report:** the client report, the same two A4 pages as **Download → Client report**, with your branding. There is a **Print or save as PDF** button.
- **From the release timeline:** a **Release comparison** for one environment. It shows the latest six releases, newest first. For each release it shows the decision, and for each test the 95% time, the change from the previous release, the error rate and the throughput. Tests that should have run and did not are listed.

Neither page shows request details, headers, bodies, test data, logs, the script, or any PerfAgent ids. It shows the site's host name only. The full technical report, JSON and logs are never shared.

The page is made when you make the link. Later runs and branding changes do not change it. To show newer results, make a new link.

## Make a link

1. Open a saved report and choose **Share with client** in the report header. For a release comparison, open the project's **Dashboard** and choose **Share with client** on the **Release timeline**, then pick the environment.
2. **Prepared for** starts with the client name from your report branding. Change it if needed.
3. Choose when the link ends: after 1, 7, 30 (the default) or 90 days. Links cannot last forever.
4. Choose **Make link**, then **Copy link** and send it.

**The link is shown once.** PerfAgent keeps only a fingerprint of it, so it cannot show the link again. If you lose it, revoke it and make a new one.

## Who can open it

Anyone who has the link can open the page until it ends or you revoke it. Treat it like a password: send it only to the client.

Link previews in chat apps and mail scanners also open links, so the open count is approximate.

## See and revoke links

- The **Share with client** dialog lists the links to that report or comparison.
- **Project settings → Client links** lists every open link in the project. **Show ended links too** adds revoked and expired links, which are kept for 90 days.
- **Revoke**, then **Revoke now**, turns a link off at once and deletes its page. The client then sees "This link has expired or was turned off."
- An organization admin can turn all links off, and back on, with `PUT /api/organization/sharing`. While links are off, none of them open.

Each create, revoke and first open within the hour is recorded in **Activity**.

## Limits

- Only finished runs can be shared.
- Each project can have up to 50 open links.
- One address can open links 30 times a minute, and one link can be opened 120 times a minute.
- A link stops working when its run, project or organization is deleted.

## Why not in a local workspace

A local PerfAgent answers only on your computer, so a client could never reach a link to it. Exposing it through a tunnel would expose the whole workspace, which has no sign-in. In a local workspace, **Share with client** explains this; send **Download → Client report (HTML)** or **Client report (PDF)** instead.

## For operators

The sign-in gateway must pass `GET /share/*` through without asking anyone to sign in. See [operations](../reference/operations.md#client-share-links).
