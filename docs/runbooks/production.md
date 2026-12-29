# Jooya in production

## Before the first start

1. Core must know Jooya: the product copy, the client `jooya-api` with its own secret, and the client `jooya-web` with the address `https://<host>/api/auth/callback`.
2. Write `.env.production` on the server, readable only by the person who runs it. `compose.production.yaml` names every value and stops when one is missing.

   | Name | Value |
   |---|---|
   | `TAG` | the released version |
   | `POSTGRES_PASSWORD`, `DATABASE_URL` | a random password; the host in the address is `postgres` |
   | `APP_URL`, `MCP_ALLOWED_HOSTS` | the public https address, and its host name |
   | `CORE_ISSUER`, `CORE_JWKS_URL`, `CORE_API_URL`, `CORE_CLIENT_SECRET` | Core |
   | `KAFKA_BOOTSTRAP` | the event broker; a withdrawn consent arrives only through it |
   | `SESSION_SECRET` | `openssl rand -hex 24` |

   Optional: `RESANA_COPILOT_URL`, `TELEGRAM_BOT_TOKEN`, `BALE_BOT_TOKEN`, `REGISTRY`.
3. The proxy ends TLS and sends `/mcp` to port 9340, `/v1/chat` to 9341 and the rest to 3340. Limit there how often one address may call. Jooya limits the size of a request and, per person and hour, searches, model calls and job pages (`JOOYA_SEARCH_PER_HOUR`, `JOOYA_AI_PER_HOUR`, `JOOYA_PAGE_PER_HOUR`).
4. For many people: `WEB_CONCURRENCY` sets the processes of the API and of the chat, `DB_POOL_SIZE` and `DB_MAX_OVERFLOW` the connections of each process (5 and 5). Processes x replicas x 10 must stay below `max_connections` of PostgreSQL (100 by default, 300 in the chart). `JOOYA_SEARCHES_AT_ONCE` sets how many scheduled searches run side by side (8); every running search uses at most one connection.

The images set `ENVIRONMENT=production`. In that mode the API, the workers, the migration and the web refuse to start with an empty, default or development secret, or with a local address. They print the name of the setting, not its value.

## Start and update

```sh
docker compose --env-file .env.production -f compose.production.yaml pull
docker compose --env-file .env.production -f compose.production.yaml up -d
```

`migrate` runs once and must succeed before the other services start. Healthy means `/readyz` on 9340 and 9341 (the database answers) and `/api/healthz` on 3340.

On Kubernetes use the chart. The migration is a job before the sync. Three CronJobs do the searches, the sending and the weekly report, so `components.agent` stays off there: with both, every search would run twice.

## Stop all sending at once

Set `JOOYA_KILL_SWITCH=1` and run `up -d` again. Nothing goes to an employer until it is `0`.

## Backup

Only PostgreSQL holds data. Every day, and before every update:

```sh
docker compose --env-file .env.production -f compose.production.yaml exec -T postgres \
  pg_dump -U jooya -Fc jooya > "jooya-$(date +%F-%H%M).dump"
```

The file holds résumés and letters: encrypt it, keep it away from the server, and delete it after 30 days, because people may ask for their data to be erased. The chart uses the backups of the PostgreSQL operator instead.

## Events that wait or were refused

See [event-relay.md](event-relay.md). The chart raises the alerts. Without the chart, watch the consumer's log for `ALARM`.

## Restore

```sh
C="docker compose --env-file .env.production -f compose.production.yaml"
$C stop web api chat agent apply relay consumer
$C exec -T postgres dropdb -U jooya --force jooya
$C exec -T postgres createdb -U jooya jooya
$C exec -T postgres pg_restore -U jooya -d jooya --exit-on-error < jooya-<date>.dump
$C up -d
```

Applications approved after the backup are unknown to the restored database, but the employer may have them. Keep `JOOYA_KILL_SWITCH=1` for the first start and compare with Core's list before switching it off. Try a restore on another machine once a month.

## Roll back

1. Set `TAG` to the version before and run `up -d`.
2. The new tables and columns may stay: the older version does not read them. Go back in the database only if the older version fails on it, after a backup: `… run --rm migrate downgrade -1` with the newer image.

## Logs

One JSON object per line on standard output. They hold ids, counts and the kind of an error, never letters, names, addresses or messages.
