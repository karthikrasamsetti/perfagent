# Real apps for acceptance testing

Open-source apps that PerfAgent is tested against on this machine. Start them with
`docker compose -f real-world/docker-compose.yml up -d` and follow
[docs/getting-started/real-world-check.md](../docs/getting-started/real-world-check.md).

| App | Port | Why |
| --- | --- | --- |
| OWASP Juice Shop | 8021 | Sign-in token nested in the reply, its own `/metrics` to compare counts |
| Gitea | 8022 | Large Swagger 2.0 file, API tokens, browser HAR with cookies and CSRF |
| Keycloak | 8023 | OAuth2, form bodies, a CPU-heavy endpoint (`keycloak/` holds the test realm) |
| Saleor (optional, `--profile shop`) | 8024 | GraphQL |

Everything binds to 127.0.0.1. The passwords here are practice values, not secrets.
