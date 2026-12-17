# Hands-on check: the new UI against the practice shop

About 45 minutes for everything, or 10 minutes for parts 1–3 only. Tick each box as you go. When something looks wrong, write the part number, what you did and what you saw in the notes table at the end.

Everything here sends traffic only to the practice shop on your own machine (port 8010). Keep the load small: the shop limits each user's request rate on purpose.

## 0. Before you start

1. Pull develop and restart the backend, so the new database change is applied:

   ```bash
   uv run uvicorn perfagent.api.app:app --reload --reload-dir src --host 127.0.0.1 --port 8080
   ```

2. Start the practice shop if it is not running:

   ```bash
   uv run python -m perfagent.practice_api --port 8010
   ```

   Check it works: http://127.0.0.1:8010/health shows `{"ok":true}`.

3. Start the frontend (`npm --prefix frontend run dev`) and open http://localhost:5173.
4. Optional: reset the shop's data with `curl -X POST http://127.0.0.1:8010/practice/reset`.

Practice accounts: `user001@practice.test` to `user200@practice.test`. Every one uses the password `Practice-123`.

## 1. Create a project (toasts)

- [ ] **Projects → New project.** Name it `Practice shop`, set the address to `http://127.0.0.1:8010` and save.
- [ ] A message appears at the top right: "Created Practice shop. Start its first test with Create test."
  - [ ] It closes on its own after about 6 seconds.
  - [ ] While it shows, it does not cover any button.

## 2. Quick start: a browsing test (the main path)

1. Select **Create test**. Describe opens on **Quick start**.
2. Paste this into the big box:

   ```
   curl http://127.0.0.1:8010/products
   curl "http://127.0.0.1:8010/search?q=shoes"
   curl http://127.0.0.1:8010/products/1
   ```

3. A URL or cURL is read as soon as you paste it; you do not need **Read input** (that button is for notes).
   - [ ] "Read the cURL commands: 3 requests" shows, and a test name is suggested.
   - [ ] `/search?q=shoes` is kept with its query. If anything is skipped, a line says which request and why.
4. Select **Try them on my site**. Choose **Test**, and enter `user001@practice.test` / `Practice-123` (the shop's search needs sign-in).
   - [ ] `/search` first gets 401, then PerfAgent signs in at `POST /auth/login` and `/search` works: 5 requests sent, 3 worked, none failed.
   - [ ] **The journey PerfAgent built** starts with **sign in**. Select **Keep these steps**.
   - [ ] Each request shows what was sent and the reply. The password and token are hidden.
   - [ ] Select a reply field to add a check. Use **Ask AI to suggest checks** if you like.
5. Set **Requests per second** to `5`. Then select **Review test plan**.
   - [ ] Review opens. No "Saved" message appears just for moving here.
6. In Review, select **Save Review draft**.
   - [ ] A "Saved" toast appears.
7. Select **Approve & continue to Verify**.
   - [ ] The toast says "Plan approved. Script ready".
8. In Verify, select **Check everything**.
   - [ ] Every row turns green.
   - [ ] There is one main button, not two.
9. Select **Start load test**. Choose **This computer** if asked.
   - [ ] A toast says "Run started".
   - [ ] The page title is your test's name, not "Test workspace".
   - [ ] **Stop run** is red and looks clickable.
   - [ ] The bottom status bar shows "Running <test name> · 0:12 · N virtual users". Clicking it brings you back to the live run.
10. While it runs, go to **Home**.
    - [ ] The run is listed under **In progress**.
11. Stay on Home until the run finishes.
    - [ ] A toast says "<test name> passed", with **Open report**.
    - [ ] The bell in the header shows **1**.

## 3. The report

- [ ] The header leads with the result ("Test passed" or the summary), with the capacity answer and reasons below it.
- [ ] Under that, one small grey line: "No release decision yet. Approve a baseline and set release budgets…"
- [ ] Error rates read like `0.03%` or `0%`, never `0%` for a small non-zero number.
- [ ] Chart axis labels are round numbers ("0, 250, 500" or "0.001, 0.002"). None are cut off.
- [ ] **Make this run the baseline and set release budgets**: set a p95 budget and save. Then run the test again from **Run again** (it opens Verify and starts nothing by itself).
- [ ] The second report shows **Release ready** or **Release blocked** with its reason once, at the top. The Release decision card below does not repeat that sentence.
- [ ] **Compare with previous run** opens the comparison. Changes read like `+12%` or `−3.4 ms`, coloured better or worse.

## 4. A failing run (Needs attention, bell, Runs)

1. Open the test, go back to Review, and change the p95 pass rule to `< 1 ms`. Approve, then run it.
2. Check:
   - [ ] The report says **Failed**, and the reason names the rule.
   - [ ] On **Home**, under **Needs attention**, the run is listed with a red **Failed**.
   - [ ] The bell shows a red item, "<test name> failed".
   - [ ] On **Runs**, the run has its p95, error rate and duration. **Needs attention (N)** shows a count, and the **Failed** filter finds it.
   - [ ] The **Inconclusive** filter does not list runs that crashed. Those show **Run error**.

## 5. Notifications bell

- [ ] Open the bell. Items show an icon, a title, detail, a time ("4 min ago") and a link.
- [ ] Filter by **Runs** and by **Git**.
- [ ] With 2 or more unread items, open the older one. Only that one stops being unread.
- [ ] **Mark all read** clears the count.
- [ ] Press Esc. The panel closes and focus is back on the bell.
- [ ] Optional: turn on **Tell me when a run finishes, even in another tab** and allow it. Start a run, switch to another browser tab, and wait.
  - [ ] A desktop alert appears.
  - [ ] When you come back, no extra toast repeats it.

## 6. Quick start with sign-in (a buying journey)

1. Select **Create test**, then **Quick start**. Paste:

   ```
   Sign in as a shopper, list products, create a cart, add the first product to the cart, then place an order.
   Site: http://127.0.0.1:8010
   ```

2. Under **A test account for signing in**, enter `user001@practice.test` / `Practice-123` and select **Use this account**.
3. Select **Read input** (notes need it), then **Try them on my site**.
   - [ ] The login works and the token is reused.
   - [ ] The cart ID and product ID come from earlier replies, not made-up values.
4. Review, approve, and run it with **Requests per second** `2`.
5. If Verify shows a failed request, select **Ask AI why it failed**.
   - [ ] The answer names the real cause.
   - [ ] Its fix shows a before and after you can accept or undo.

To give each virtual user its own account: download http://127.0.0.1:8010/practice/users.csv, choose it as the data file, and pick **Use each row once**.

## 7. Other ways to create a test

Do each one quickly, up to Review. Running is optional.

| Way | What to do | Check |
| --- | --- | --- |
| Manual form | Describe → **Manual form**. Site `http://127.0.0.1:8010`, request `GET /products`, add a check "Status is 200", select **Try this request** | [ ] The reply shows and the check passes |
| Conversation (Beta) | Describe → **Conversation**. Type "Load test browsing the product list at 5 requests per second for 1 minute on http://127.0.0.1:8010" | [ ] It proposes a plan you can open in Review |
| Import cURL | Describe → **Import requests or a test**, paste `curl http://127.0.0.1:8010/products` | [ ] One request is imported |
| Import OpenAPI | Save http://127.0.0.1:8010/openapi.json to a file, then import it | [ ] The shop's endpoints are listed by tag |
| Import JMeter | Import `tests/fixtures/practice_shop.jmx` | [ ] Requests and the schedule are read |
| Import k6 script | Describe → **Import script** with any small k6 file | [ ] It opens in Verify with its own load |
| Sample project | Projects → **Add the sample project** | [ ] It is marked **Sample**, and **Run it yourself** opens Verify |
| Ask AI in Review | In Review, try **Ask AI to change the plan** ("add a 1 second pause after search") and **Ask AI to fill in values** on a request body | [ ] Each shows a proposal before anything changes |

## 8. Save to Git (only if you have a test repository)

- [ ] In Verify, select **Save to Git** and commit.
  - [ ] The toast says "Committed to main: <path>" with **View commit**.
  - [ ] The bell gets a "Committed to main" item.
- [ ] Save again with no changes. The toast says "Already up to date in Git".
- [ ] For GitHub Actions or Azure runs: **Recheck files** says "Files match. Ready to run", or names the file that differs.

## 9. Small things across the app

- [ ] Press `?` anywhere outside a text box. The keyboard shortcuts open. Typing `?` inside a text box does not open them.
- [ ] **Activity:** rows link to the run, test or commit they describe.
- [ ] **Runs:** save a filter, reload the page, and it is still there.
- [ ] **Error messages:** cause one (for example, open Dashboard with no project), then go to another page. The error closes.
- [ ] **Phone width:** in browser DevTools, set the width to 390 px.
  - [ ] Page titles are not cut off.
  - [ ] The header buttons sit under **More**.
  - [ ] The Review tabs are one row that scrolls sideways.
  - [ ] The bell panel fills the width.
- [ ] Switch between dark and light theme on Home, Review, the report and the bell panel. Everything stays readable.

## Notes

| Part | What I did | What I saw | Screenshot |
| --- | --- | --- | --- |
| | | | |

When you are done, paste this table into the chat. I will fix what you found before the 0.6.0 release.
