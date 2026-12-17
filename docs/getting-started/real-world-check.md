# Hands-on check: PerfAgent against real apps

The practice-shop guide proves the screens work. This one checks PerfAgent against apps we did not write: real sign-in, real API files, real browser recordings and GraphQL. It is step R1 and R2 of [plan-real-world-acceptance.md](../status/plan-real-world-acceptance.md).

Plan on about 30 minutes per app. You don't need to do them all in one go. When something surprises you, write it in the notes table at the end and paste the table to Claude. Surprises are the point of this check, so note even small ones.

**Two rules:**
- **Local apps (parts 1–4):** these run on your machine, so any load is fine.
- **Public sites (part 5):** these belong to other people. Use one user only: Verify and the smoke test. Never select **Start load test** on them. PerfAgent's local mode does not stop you, so this is up to you.

## 0. Start the apps

You need Docker Desktop running. From the project folder:

```bash
docker compose -f real-world/docker-compose.yml up -d
```

The first start downloads about 1.5 GB. Give it a minute, then check each address in the browser:

| App | Address | Ready when you see |
| --- | --- | --- |
| Juice Shop | http://127.0.0.1:8021 | The shop's product page |
| Gitea | http://127.0.0.1:8022 | Gitea's home page with Sign in |
| Keycloak | http://127.0.0.1:8023/realms/perfagent-test/.well-known/openid-configuration | A page of JSON |

Saleor is optional and has its own setup in part 4.

All ports are bound to `127.0.0.1`, so nothing is reachable from your network. Juice Shop is insecure on purpose, which is why that matters.

**Stopping:** run `docker compose -f real-world/docker-compose.yml down` to stop and keep the data. Add `-v` to delete these apps' data too. That never touches PerfAgent's database.

For each app, create a PerfAgent project with the app's address, for example `Juice Shop` at `http://127.0.0.1:8021`.

## 1. Juice Shop: a token nested in the reply

New for PerfAgent: the sign-in token sits at `authentication.token`, not at the top of the reply. The basket number also comes from sign-in (`authentication.bid`).

Account: `jim@juice-sh.op`, password `ncc-1701`. This is a built-in demo account.

**Quick start with cURL**
1. Select **Create test**, then **Quick start**, and paste:

   ```
   curl -X POST http://127.0.0.1:8021/rest/user/login -H 'Content-Type: application/json' -d '{"email":"jim@juice-sh.op","password":"ncc-1701"}'
   curl 'http://127.0.0.1:8021/rest/products/search?q=apple'
   curl http://127.0.0.1:8021/rest/basket/2 -H 'Authorization: Bearer TOKEN'
   ```

2. Check each of these:
   - [ ] All three requests are read. If any is skipped, note the reason it gives.
   - [ ] The password doesn't appear anywhere on the screen after reading.
3. Select **Try them on my site**.
   - [ ] Sign-in works.
   - [ ] The token is kept and used for the basket request, not the literal word `TOKEN`.
   - [ ] Note the basket request's result.
4. Select **Keep these steps**. Then in Review:
   - [ ] The basket step uses the token from sign-in.
   - [ ] Ideally the basket number comes from sign-in as well, not a fixed `2`. If it's fixed, note it.

**Run it**
1. Verify, then the smoke test.
   - [ ] Every check passes.
2. Load test: 20 users for 2 minutes.
3. Before and after the run, open http://127.0.0.1:8021/metrics and note the HTTP request counter.
   - [ ] The report's total request count is within 1% of the increase in that counter. This is step R3 of the plan.
4. Read the report.
   - [ ] The headline matches what happened.
   - [ ] Failures, if any, are explained.

**Second way: Manual**
- [ ] Build the same three steps in **Manual**. Note anything you had to fight with, for example where to set the JSON path `authentication.token`.

## 2. Gitea: a big API file, tokens and a browser recording

New for PerfAgent:
- a real Swagger 2.0 file with more than 300 operations;
- `Authorization: token …` headers;
- writes that create real objects;
- a HAR file recorded in Chrome, with cookies and a CSRF token.

**One-time setup** (copy the token it prints):

```bash
docker compose -f real-world/docker-compose.yml exec -u git gitea \
  gitea admin user create --admin --username perfadmin --password Practice-123 \
  --email perfadmin@example.test --must-change-password=false

curl -X POST -u perfadmin:Practice-123 -H 'Content-Type: application/json' \
  -d '{"name":"perfagent","scopes":["write:repository","write:issue","read:user"]}' \
  http://127.0.0.1:8022/api/v1/users/perfadmin/tokens

curl -X POST -H 'Authorization: token PASTE_TOKEN' -H 'Content-Type: application/json' \
  -d '{"name":"perf-demo","auto_init":true}' http://127.0.0.1:8022/api/v1/user/repos
```

**Way 1: import the API file**
1. Download it: `curl -o gitea-swagger.json http://127.0.0.1:8022/swagger.v1.json`.
2. In Describe, import `gitea-swagger.json`.
   - [ ] It loads in a few seconds without freezing the page.
   - [ ] You can find and pick just these three: search repositories, list issues, create an issue.
3. In Review:
   - [ ] Add the token as a test-data secret.
   - [ ] The create-issue body has a sensible sample. Make the title unique, for example `Load test ${uuid}`.
4. Run Verify, the smoke test, then 10 users for 1 minute.
   - [ ] Issues appear in http://127.0.0.1:8022/perfadmin/perf-demo/issues.
   - [ ] The count matches the report's successful create requests.

**Way 2: a browser recording (HAR)**
1. In Chrome, open DevTools, select **Network** and tick **Preserve log**.
2. Sign in at http://127.0.0.1:8022/user/login as `perfadmin` / `Practice-123`.
3. Open `perf-demo`, then **Issues → New issue**, and create one.
4. In Network, right-click and choose **Save all as HAR with content**.
5. Import the HAR in Describe. Then check:
   - [ ] Pictures, scripts and styles are left out, or you can leave them out easily.
   - [ ] **The password from the sign-in form isn't shown anywhere**: not in Describe, Review, the script, or the AI's text.
   - [ ] The `_csrf` value is picked up from the page each time, not replayed as one fixed value. If Verify fails on create, look for this first and note it.

## 3. Keycloak: OAuth and a heavy endpoint

New for PerfAgent: OAuth2 sign-in, form-encoded bodies (not JSON), and an endpoint that gets slow fast, because checking a password is deliberately expensive.

Realm `perfagent-test`:
- client `perf-client`, secret `perf-client-secret`;
- users `user001` and `user002`, password `Practice-123`.

**Way 1: Quick start**

```
curl -X POST http://127.0.0.1:8023/realms/perfagent-test/protocol/openid-connect/token -d grant_type=password -d client_id=perf-client -d client_secret=perf-client-secret -d username=user001 -d password=Practice-123 -d scope=openid
curl http://127.0.0.1:8023/realms/perfagent-test/protocol/openid-connect/userinfo -H 'Authorization: Bearer TOKEN'
```

- [ ] The form body is kept as form fields, not turned into JSON.
- [ ] `access_token` is kept and used in the second request.
- [ ] The client secret and password are hidden on screen.

**Way 2: the OAuth sign-in for the whole test**
1. In Review, set the test's sign-in to OAuth client credentials:
   - token address `/realms/perfagent-test/protocol/openid-connect/token`;
   - client `perf-client`, secret `perf-client-secret`, scope `openid`.

   If Review has no form for this, note it. It can be set in the plan JSON under `auth`.
2. Keep only the userinfo request and run Verify.
   - [ ] Verify passes.
   - [ ] The secret shows masked in Review and in the run log.

**Breaking point**
1. Take the password-grant token request alone and pick the **Breaking point** purpose, up to 50 users.
   - [ ] The report says where it broke: the load that held and the first breach.
   - [ ] That fits what you see in `docker stats` (Keycloak's CPU near its limit).

## 4. Saleor (optional): GraphQL on a real server

New for PerfAgent: GraphQL queries and mutations, and a token at `data.tokenCreate.token`.

**One-time setup** (takes a few minutes):

```bash
docker compose -f real-world/docker-compose.yml --profile shop up -d saleor-db
docker compose -f real-world/docker-compose.yml --profile shop run --rm saleor-api python manage.py migrate
docker compose -f real-world/docker-compose.yml --profile shop run --rm saleor-api python manage.py populatedb --createsuperuser
docker compose -f real-world/docker-compose.yml --profile shop up -d saleor-api
```

The account is `admin@example.com` / `admin`. If any setup step fails, paste the error to Claude rather than fighting it. Saleor is the least important of the four.

**Quick start**

```
curl http://127.0.0.1:8024/graphql/ -H 'Content-Type: application/json' -d '{"query":"mutation { tokenCreate(email: \"admin@example.com\", password: \"admin\") { token errors { message } } }"}'
curl http://127.0.0.1:8024/graphql/ -H 'Content-Type: application/json' -d '{"query":"{ products(first: 10, channel: \"default-channel\") { edges { node { id name } } } }"}'
curl http://127.0.0.1:8024/graphql/ -H 'Content-Type: application/json' -H 'Authorization: Bearer TOKEN' -d '{"query":"{ me { email } }"}'
```

- [ ] The token is taken from `data.tokenCreate.token`.
- [ ] A GraphQL error counts as a failure. GraphQL answers `200` even when it fails, with an `errors` list. Change the password in the first request to a wrong one and check that Verify fails on it.
- [ ] Run 20 users for 2 minutes and read the report.

## 5. Public practice sites: one user only

These belong to other people. Import, Verify and the smoke test only. **Never select Start load test.**

| Site | What to try |
| --- | --- |
| [Swagger Petstore](https://petstore3.swagger.io) | Import `https://petstore3.swagger.io/api/v3/openapi.json` (download it first if import needs a file). Pick `GET /pet/findByStatus` with `status=available` and run Verify |
| [restful-booker](https://restful-booker.herokuapp.com) | Quick start with `POST /auth` (`{"username":"admin","password":"password123"}`), `GET /booking` and `GET /booking/1`. Run Verify. Its writes use a `Cookie: token=…` header: try one update and note whether PerfAgent handles a token sent as a cookie |
| [QuickPizza](https://quickpizza.grafana.com) | Record a HAR while you get a pizza recommendation, import it and run Verify |

For each site:
- [ ] HTTPS works.
- [ ] The site's own error pages, if any, are shown clearly.
- [ ] Nothing hangs.

## 6. AI quality with your real key (optional, costs a little)

From the project folder:

```bash
.venv/bin/python -m perfagent.evaluation.run --planner ai --save
.venv/bin/python -m perfagent.evaluation.run --set describe --save
```

Then open the AI quality screen.
- [ ] The scores show.
- [ ] Note any case that failed.

## Notes

| Part | App / site | What I did | What I expected | What I saw |
| --- | --- | --- | --- | --- |
| | | | | |
| | | | | |
| | | | | |
