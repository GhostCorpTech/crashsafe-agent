# Deployment

The public lab is not open yet. This is the runbook for it. The local lab needs only the [quick start](../README.md#break-it-yourself).

## What you need

- Linux with Docker Compose v2. The containers are limited to about 6 CPU and 3.7 GB of memory together; plan 4 vCPU, 4 GB of free memory and 8 GB of disk.
- A free loopback port. There is no default on purpose: `DEMO_PORT` must be set.
- An outer nginx with TLS. Only the web container publishes a port, and only on `127.0.0.1`.

## First start

```sh
git clone https://github.com/GhostCorpTech/crashsafe-agent.git
```

```sh
cd crashsafe-agent && python3 tools/env.py
```

This creates `.env` with random passwords, readable by the owner only. Fill in the settings below, then:

```sh
docker compose -f docker-compose.demo.yml up --build --wait
```

```sh
curl -fsS "http://127.0.0.1:$(grep ^DEMO_PORT= .env | cut -d= -f2)/api/v1/health"
```

The lab now works with recorded claims and cannot spend anything.

## Live claims

| Variable | Meaning |
|---|---|
| `DEMO_LIVE_ENABLED` | `true` turns the model on |
| `DEMO_MODEL` | `gpt-6-luna` by default |
| `LLM_BASE_URL`, `LLM_API_KEY` | OpenAI-compatible HTTPS endpoint, up to and including `/v1` |
| `INPUT_USD_PER_MILLION`, `OUTPUT_USD_PER_MILLION` | Current prices in dollars. Convert first if the provider bills in another currency |
| `MAX_BILLED_INPUT_TOKENS` | Worst case per call, including tokens the provider adds. We use `4000`; the pilot saw at most 377 |
| `DEMO_DAILY_BUDGET_USD` | Hard ceiling per UTC day. Empty means no live calls |
| `PROVIDER_CAP_VERIFIED` | Set to `true` after you set a spending limit on the provider's side |

Any missing or invalid value keeps live claims off. Before each call the API reserves the worst-case price under a lock, so parallel visitors cannot exceed the ceiling. A provider error returns the run to the visitor. An answer without usage keeps the reservation until the end of the day.

Visitors' text goes to the model provider. The form says so and asks for consent. We store the decision, token counts and a diagnostic ID, not the text. Turn off request body logging in the outer proxy and WAF as well.

Apply changes with:

```sh
docker compose -f docker-compose.demo.yml up -d --wait
```

## Access keys

```sh
docker compose -f docker-compose.demo.yml exec api python -m crashsafe.access create-key --daily-limit 5
```

The key is printed once, as `#/?key=…`. Add it to the site address and send the link. Only its hash is stored. It works for 30 days.

```sh
docker compose -f docker-compose.demo.yml exec api python -m crashsafe.access list-keys
```

```sh
docker compose -f docker-compose.demo.yml exec api python -m crashsafe.access extend-key KEY_ID --days 30
```

```sh
docker compose -f docker-compose.demo.yml exec api python -m crashsafe.access revoke-key KEY_ID
```

## Outer nginx

```nginx
location / {
    client_max_body_size 8k;
    proxy_pass http://127.0.0.1:DEMO_PORT;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Connection "";
    proxy_set_header Authorization $http_authorization;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_buffering off;
    proxy_cache off;
    proxy_next_upstream off;
    proxy_read_timeout 90s;
}
```

- `proxy_buffering off` keeps the event stream live.
- `Authorization` carries the visitor's session. A WAF must not strip it.
- `X-Forwarded-For` must be overwritten, not appended. The inner nginx trusts it from private addresses and limits requests per visitor by it. If a WAF sits in front, restore the client address in the outer nginx with `set_real_ip_from` for that WAF only.

## Limits

| Setting | Default |
|---|---|
| Session | 15 minutes, or 30 seconds after the tab closes |
| Active sessions, `DEMO_MAX_SESSIONS` | 6, then a queue |
| Live runs per day for the server, `DEMO_SERVER_RUNS` | 100 |
| Session attempts from one address | 15 a minute |
| Runs in a session | 20 |

## Update, stop, restore

```sh
git pull && docker compose -f docker-compose.demo.yml up --build --wait
```

Migrations run before the services start. `down` keeps the data, `down -v` deletes it. The passwords live in the volumes too, so keep `.env` together with them.

Sessions are disposable. The only data worth a backup are access keys and the call ledger in the agent database. After a restore, compare `access_keys` and `provider_calls` with the backup before opening the site.

## Without Docker

The local lab also runs on Python 3.12, uv, Node 24 and PostgreSQL 18 binaries. It creates two temporary clusters on loopback with password-free access, so use it on a personal machine only.

```sh
uv sync --locked && npm ci --prefix web && npm run build --prefix web
```

```sh
PYTHONPATH=src:. uv run python -m tools.local --pg-bin /usr/lib/postgresql/18/bin
```

On Windows run `.\tools\start.ps1`.

Screenshots are taken from the running lab with `node web/tools/capture.cjs` and packed with `uv run --with pillow python -m tools.walkthrough`.
