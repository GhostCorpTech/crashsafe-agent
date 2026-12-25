# Operation and deployment

**Public demo status: pending.** The server has no assigned application port or daily dollar budget. No public endpoint, access key, TLS configuration or production billing claim has been issued. The optional live mode defaults to disabled. The owner deferred both settings. The local browser lab can use recorded decisions now.

## Local Docker

From the repository root, run `python tools/env.py` and then `docker compose up --wait --build`. The environment helper uses exclusive creation, leaves an existing file in place and prints no passwords. Compose starts the simulation at [127.0.0.1:8080](http://127.0.0.1:8080). Check `GET /api/v1/health`. Local API and test database bindings are loopback-only. Stop with `docker compose down`. Named database volumes retain state and their original credentials. Keep the matching environment file.

## Native lab

Python 3.12, uv, Node 24, npm and PostgreSQL 18 server binaries are sufficient. Run as an ordinary user. The optional launcher creates two disposable clusters on loopback with local trust. Use only a single-user development host for that profile. Each invocation gets its own directory in `.runtime/stand`. Ctrl+C stops the workers and clusters. A terminated process can leave cluster files behind.

~~~powershell
uv sync --locked
~~~

~~~powershell
npm ci --prefix web
~~~

~~~powershell
npm run build --prefix web
~~~

~~~powershell
$env:PYTHONPATH = "$PWD/src;$PWD"
~~~

~~~powershell
uv run python -m tools.local --pg-bin "C:/Program Files/PostgreSQL/18/bin"
~~~

Choose a free local port with `--port`. On Linux export `PYTHONPATH="$PWD/src:$PWD"`. The [Linux evaluation](EVALUATION.md) runs its own isolated processes. Browser images come from `node web/tools/capture.cjs` after installing Chromium with Playwright in `web`. Use `DEMO_URL` to target the local server. Run `uv run --with pillow python -m tools.walkthrough` to package the captured states.

## Server checklist for the owner

- Use the independent [server stack](../docker-compose.demo.yml). The owner supplies `DEMO_PORT` when a port has been allocated. `docker compose -f docker-compose.demo.yml config -q` rejects a missing port. Use the same file for build, start, key administration and stop. Only web publishes `127.0.0.1:${DEMO_PORT}` on the host. Size and tune the shared host before opening ingress.
- Initial capacity target for a private rehearsal is 4 vCPU, 4 GiB RAM and 8 GiB free disk for images and two data volumes. These are planning allowances. Verify with `docker stats --no-stream`, disk growth and the actual queue before raising concurrency. Container limits, log rotation and named volumes are in Compose. Avoid concurrent evaluation on the demo host.
- Keep the host environment private. Run `python tools/env.py` before first start. The schema job runs ordered SQL migrations against healthy clusters. Check migration exit, then check API health, open one recorded run and verify the observer ledger. After a restore verify both journals, matching world IDs, totals and access-key expiry before reopening admission.
- Guest sessions use examples. A session expires after 15 minutes. A heartbeat renews a shorter presence window. The supervisor closes expired worlds, terminates owned children and removes simulation rows. The daily accounting journal retains diagnostic IDs, aggregate usage and cost reservations. Keep provider text, authorization headers and URL fragments out of logs. Turn off request-body and header capture in the external WAF.
- Leave live calls disabled until the input billing ceiling, all output charges, model availability and daily spending cap are verified. The recorded pilot is a separate operator-approved experiment. Its key and receipts do not configure the server.

### Live mode

With the server still private, set `DEMO_LIVE_ENABLED=true`, `DEMO_MODEL`, `LLM_BASE_URL` (HTTPS API root) and `LLM_API_KEY` only for the API. Supply a verified `MAX_BILLED_INPUT_TOKENS`, `INPUT_USD_PER_MILLION`, `OUTPUT_USD_PER_MILLION`, `DEMO_DAILY_BUDGET_USD` and `PROVIDER_CAP_VERIFIED=true`. These settings assume the two rates cover the entire bill. Provider-side limits must cover hidden tokens and exceptional usage. Account for currency conversion before choosing USD rates. The key-free path works when the model path is disabled.

The reservation rounds up in millionths of a dollar. The decision path requests up to 480 output tokens. A transaction checks the key, server-wide and key-specific run counts and the UTC daily monetary ceiling. `DEMO_MAX_SESSIONS` bounds active sessions. `DEMO_SERVER_RUNS` bounds server-wide daily starts. The key quota can be returned on provider failure while a missing usage receipt keeps the money reserved. Compare, replay and recovery reuse the decision. There is no model retry on a timeout. Visitors should use synthetic text because a live request crosses the provider boundary.

### Access

Run the CLI in a private terminal. Creation prints the secret once. Only its digest is stored. The default lifetime is 30 days. Put the issued value in the browser fragment `#/?key=<value>`. The client removes the fragment and exchanges it for session access. A queued visitor waits for a slot. The session endpoint limits repeated attempts.

~~~sh
docker compose -f docker-compose.demo.yml exec api python -m crashsafe.access create-key --daily-limit 5
~~~

~~~sh
docker compose -f docker-compose.demo.yml exec api python -m crashsafe.access list-keys
~~~

~~~sh
docker compose -f docker-compose.demo.yml exec api python -m crashsafe.access extend-key KEY_UUID --days 30
~~~

~~~sh
docker compose -f docker-compose.demo.yml exec api python -m crashsafe.access revoke-key KEY_UUID
~~~

### Outer nginx

The owner manages DNS, TLS, WAF and the outer proxy. Replace PORT_CHOSEN_BY_OWNER and verify the network path. Use real-IP processing only for the actual trusted private proxy address, with direct ingress from other clients filtered. Set request limits at the edge using the verified client address. The inner proxy overwrites forwarded addresses by default, so sessions behind the same reverse proxy can share a throttle bucket. Validate that behavior during staging.

~~~nginx
location / {
    client_max_body_size 8k;
    proxy_pass http://127.0.0.1:PORT_CHOSEN_BY_OWNER;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header Connection "";
    proxy_set_header Authorization $http_authorization;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;
    proxy_cache off;
    proxy_next_upstream off;
    proxy_read_timeout 90s;
}
~~~

Rehearse a disconnect, reconnect to the event stream and observe the last event ID. Confirm that a dropped payment reply yields two independent ledgers in the comparison. A 504 during decision generation requires inspecting usage by diagnostic ID before reconciling the hold. Roll back to the last verified image pair with compatible schemas and recorded mode enabled. Preserve the journal volumes.

[Postgres image and storage layout](https://github.com/docker-library/docs/blob/master/postgres/README.md) · [Compose readiness](https://docs.docker.com/compose/how-tos/startup-order/) · [nginx streaming](https://nginx.org/en/docs/http/ngx_http_proxy_module.html#proxy_buffering)
