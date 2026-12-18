# mealie-agent

MCP server over the Petersons family Mealie library. It's the
[mcp-gateway](https://github.com/peterb154/mcp-gateway)'s `mealie` mount
(`http://<ct>:8000/mcp/`, `auth: identity`), behind every `mealie_*` tool
on claude.ai. Built on
[strands-pg](https://github.com/peterb154/strands-pgsql-agent-framework).

It used to also run a chat agent (Chef Rex) with its own web UI. That was
retired in #30: claude.ai through the gateway is the only client now.

## Not public, by design

Only the gateway should reach `:8000`. There is no browser UI and no
`/docs` or `/openapi.json`. The app serves exactly two things:

| Path | What |
|---|---|
| `/mcp/` | FastMCP streamable-http app (see `mcp_server.py`) |
| `/api/health` | `{"status": "ok", "commit": "<sha>"}` |

## What the tools do

- **Recipes**: semantic search over a local pgvector mirror of 5,400+
  recipes, Mealie lexical search, cookbooks, per-user ratings and
  favorites, plus writes (rate, comment, append notes, create, update).
- **Meal plans**: upcoming and past meals, an ingredient dump for
  shopping, add or delete entries.
- **Shopping lists**: create, show, add (single or bulk), check, delete,
  clear.
- **Memory**: `remember_*` / `recall_*` / `list_notes` / `update_note` /
  `forget_note`, in a personal (`user:<email>`) and a household
  (`household:<id>`) scope.

`mcp_server.py` registers them, from the strands `@tool` factories in
`tools/`.

## Identity and provisioning

The gateway verifies the Cloudflare Access JWT and forwards the email as
`X-MCP-User`, with `X-MCP-Secret` (must equal `MCP_SHARED_SECRET`). The
email maps to a Mealie API token in `mcp_user_tokens`. Every call runs as
that token's Mealie user, and memory namespaces come from that user, not
from the header. An unprovisioned email is an error, never a fallback.

To add someone:

1. They create an API token in Mealie (user settings → API tokens).
2. `INSERT INTO mcp_user_tokens (email, mealie_token) VALUES (lower('<cf-email>'), '<token>');`
3. Their email goes in the CF Access policy; they add the connector in claude.ai.

Give each person their **own** token. Two rows holding the same token are
the same Mealie user, so they share personal memory and ratings. Token
changes land within 10 minutes (identity cache TTL).

## Working on this

```bash
make test    # pytest
make lint    # ruff check
make fmt     # ruff format --check
make fix     # format + autofix
make check   # lint + test
```

Formatting is enforced in CI. `ruff format` was adopted in a single
commit, so run this once to keep `git blame` readable:

```bash
git config blame.ignoreRevsFile .git-blame-ignore-revs
```

Dependencies live in `pyproject.toml` with `uv.lock` as the source of
truth. `requirements.txt` is generated (`make requirements`) because the
Docker image installs with pip; CI fails if the two drift.

## Deploying changes

Push to `main`. CT 114 polls GitHub: `mealie-agent-autodeploy.timer` runs
`deploy/autodeploy.sh` on the LXC host every 2 minutes. If `origin/main`
moved since the last successful deploy (`/var/lib/mealie-agent-deployed`),
it fast-forwards and runs `docker compose up -d --build` with `GIT_SHA` set.
Verify on CT 114 itself, since `:8000` is firewalled to the gateway:

```bash
ssh root@192.168.0.24 'curl -s http://127.0.0.1:8000/api/health'
```

The `commit` field should match the short SHA you pushed.

Manual deploy, or to skip the 2-minute wait:

```bash
ssh root@proxmox.epetersons.com 'pct exec 114 -- systemctl start mealie-agent-autodeploy'
ssh root@proxmox.epetersons.com 'pct exec 114 -- journalctl -u mealie-agent-autodeploy -n 50'
```

Start the unit rather than running the script: systemd waits for a timer
run that's already going, logs to the journal, and alerts if it fails.
`bootstrap-lxc.sh` installs the units on fresh LXCs; after that, unit
changes in `deploy/` are copied to `/etc/systemd/system/` by hand.

claude.ai caches the tool manifest: after adding, renaming or removing a
tool, disconnect and reconnect the connector.

## Upgrading the strands-pg framework

```bash
bash <(curl -sSL https://raw.githubusercontent.com/peterb154/strands-pgsql-agent-framework/main/install.sh) \
    . --refresh --ref v0.7.0
```

`--refresh` only touches `strands_pg/` and the framework-numbered
migrations (`001-099*.sql`). Only `strands_pg.memory`, `_pool` and
`migrate` are used now; the rest (`make_app`, sessions, prompts) is
vendored but unused.

## Troubleshooting

```bash
# Container logs
ssh root@192.168.0.24 'docker logs --tail 100 mealie-agent-agent-1'

# Incremental sync timer
ssh root@192.168.0.24 'systemctl list-timers mealie-agent-sync --no-pager'
ssh root@192.168.0.24 'journalctl -u mealie-agent-sync.service --since "1 hour ago"'

# Full recipe resync (takes ~22 min for 5k+ recipes)
ssh root@192.168.0.24 'nohup docker compose -f /opt/mealie-agent/docker-compose.yml \
  exec -T agent python /app/scripts/sync_recipes.py --full \
  > /opt/mealie-agent/sync.log 2>&1 &'
```

## License

MIT, same as the framework.
