# mealie-agent — Chef Rex

Per-user meal-planning assistant for the Petersons family Mealie library.
Lives alongside Mealie at `recipes.epetersons.com` and is reachable at
[`mealie-agent.epetersons.com`](https://mealie-agent.epetersons.com).
Built on [strands-pg](https://github.com/peterb154/strands-pgsql-agent-framework).

## What he does

- **Recipe discovery** over 5,400+ recipes — semantic search for mood
  queries ("quick chicken dinner"), lexical search for proper nouns
  ("Mary Jean's funeral meatballs"), cookbook-aware (cookbooks are
  saved tag filters in Mealie).
- **Favorites + ratings** — pulls the signed-in user's personal
  ratings from `/api/users/self/ratings` and surfaces them as ⭐ 4-5
  hits when planning — and writes them back after a meal, along with
  reviews, recipe notes, and corrections.
- **Meal planning** — sees recent history so he doesn't repeat what
  you just cooked, alternates household vs. personal preferences if
  that's your pattern, defaults to dinner unless told otherwise.
- **Shopping lists** — walks the meal plan, extracts ingredients from
  every scheduled recipe, consolidates across meals, scales by
  headcount (chicken by total weight etc.), drops pantry staples,
  attaches each item's source recipe(s) and a grocery-store search
  link. Per-user store preference captured during onboarding.
- **Memory** — multi-scope via strands-pg's `memory_tools(namespaces=...)`.
  Personal (`user:<email>`) and household (`household:<id>`) are
  namespaced separately so allergies vs. "we do veggie Tuesdays" don't
  bleed together.
- **Onboarding** — first time a user talks to Rex, `recall_personal`
  returns nothing so he runs a single short questionnaire (diet, cook
  time, household, preferred store) and saves the answers before
  diving into the actual request.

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

## Deployment topology

```
┌─────────────────────────────────────────────────────────────┐
│ recipes.epetersons.com  (Mealie, CT 100, 192.168.0.6)      │
│   ├── NPM injects <script src=mealie-agent/static/shim.js>  │
│   │   (proxy_host/9.conf has a patched Accept-Encoding to   │
│   │    let sub_filter work — see local_network/npm/)        │
│   └── shim renders a 🧑‍🍳 "Chat with Chef Rex" pill in the  │
│       corner of every page. Click → open a new tab with     │
│       the user's JWT handed off via URL fragment.           │
│                                                             │
│ mealie-agent.epetersons.com  (this agent, CT 114,           │
│                               192.168.0.24)                 │
│   ├── FastAPI `/chat` + `/chat/stream` (SSE)                │
│   │   plus `/chat/history` (replay) + `/chat/reset` (wipe)  │
│   ├── auth_verifier introspects the fragment-handoff JWT    │
│   │   against Mealie's /api/users/self                      │
│   ├── Local Postgres mirror of 5,400+ recipes (pgvector)    │
│   └── systemd timer: incremental recipe sync every 10 min   │
└─────────────────────────────────────────────────────────────┘
```

Public DNS: both subdomains CNAME to `home.epetersons.com`. NPM
fronts everything; Cloudflare is not in this path.

## Key design decisions

- **`cache_agents=False`** — user JWTs rotate every 48h and contexts
  differ per request, so we rebuild the agent each turn. Construction
  is cheap; Bedrock is the expensive part.
- **Session_id comes from the verifier, not the request body** —
  prevents spoofing.
- **Ratings are per-user** — the recipe-level `rating` field on
  Mealie's `/api/recipes/{id}` is always null; real data lives under
  `/api/users/self/ratings`. `top_rated_recipes` joins that with the
  recipe detail endpoint.
- **The DB wins over prompts on disk** — `PgPromptStore.seed_from_dir`
  only writes rows that don't exist yet, so editing `prompts/*.md` doesn't
  change a running agent. Push the new body via `PUT /prompts/{name}`.
- **`/prompts` is admin-only** — the hostname is public (the recipes page
  loads `static/shim.js`), so the routes need
  `Authorization: Bearer $PROMPTS_ADMIN_TOKEN` and aren't registered at
  all without it. `/docs` and `/openapi.json` are off unless
  `STRANDS_PG_DOCS=1`.
- **`GIT_SHA` build-arg, not runtime** — `deploy/autodeploy.sh` sets the
  short commit SHA for `docker compose up -d --build`. `/api/health`
  reports it, so you can tell which commit is live.

## Tool registry (for the record)

| Tool | Source | What it does |
|---|---|---|
| `current_time` | strands-agents-tools | Anchors "today" / "tonight" etc. |
| `search_recipes` | tools/recipes.py | Semantic search (local pgvector) |
| `search_recipes_text` | tools/recipes.py | Mealie lexical search + tag/cookbook filter |
| `top_rated_recipes` | tools/recipes.py | User's ⭐ 4+ / favorites |
| `list_cookbooks` | tools/recipes.py | Mealie cookbooks (saved filters) |
| `get_recipe` | tools/recipes.py | Full recipe detail + notes + URL |
| `rate_recipe` | tools/recipe_writes.py | Per-user stars / favorite flag |
| `comment_recipe` | tools/recipe_writes.py | Dated review on the recipe thread |
| `append_recipe_note` | tools/recipe_writes.py | Append to recipe Notes (substitutions, batch results) |
| `create_recipe` | tools/recipe_writes.py | New recipe (name-first, then fill in) |
| `update_recipe` | tools/recipe_writes.py | Correct fields; `confirm` gate on shrinking lists |
| `list_meal_plan` | tools/mealplan.py | Upcoming scheduled meals |
| `meal_plan_history` | tools/mealplan.py | Recent cooked meals (anti-repeat) |
| `list_ingredients_for_meal_plan` | tools/mealplan.py | Flat ingredient dump for shopping-list build |
| `add_to_meal_plan` | tools/mealplan.py | Schedule a recipe; defaults to dinner |
| `delete_meal_plan_entry` | tools/mealplan.py | Fix duplicates |
| `list_shopping_lists` | tools/shopping.py | Which lists exist |
| `create_shopping_list` | tools/shopping.py | New list (Mealie ships with none) |
| `delete_shopping_list` | tools/shopping.py | Remove a whole list |
| `show_shopping_list` | tools/shopping.py | What's on a list |
| `add_to_shopping_list` | tools/shopping.py | Single item |
| `bulk_add_to_shopping_list` | tools/shopping.py | Many items, with grocery-search links |
| `check_shopping_item` | tools/shopping.py | Mark bought / unbought |
| `delete_shopping_item` | tools/shopping.py | Remove one |
| `clear_shopping_list` | tools/shopping.py | Wipe list (all or checked-only) |
| `web_search` | tools/web.py | Brave Search, last-resort general questions |
| `remember_personal` / `recall_personal` | strands_pg.memory_tools | Per-user facts |
| `remember_household` / `recall_household` | strands_pg.memory_tools | Shared household rules |

## Deploying changes

Push to `main`. CT 114 polls GitHub: `mealie-agent-autodeploy.timer` runs
`deploy/autodeploy.sh` on the LXC host every 2 minutes. If `origin/main`
moved since the last successful deploy (`/var/lib/mealie-agent-deployed`),
it fast-forwards and runs `docker compose up -d --build` with `GIT_SHA` set.
It runs on the host, so the rebuild can't kill it. No webhook, no deploy
endpoint. Verify with `curl https://mealie-agent.epetersons.com/api/health`
— the `commit` field should match the short SHA you pushed.

Manual deploy, or to skip the 2-minute wait:

```bash
ssh root@proxmox.epetersons.com 'pct exec 114 -- systemctl start mealie-agent-autodeploy'
ssh root@proxmox.epetersons.com 'pct exec 114 -- journalctl -u mealie-agent-autodeploy -n 50'
```

Start the unit rather than running the script: systemd waits for a timer
run that's already going, logs to the journal, and alerts if it fails.
`bootstrap-lxc.sh` installs the units on fresh LXCs; after that, unit
changes in `deploy/` are copied to `/etc/systemd/system/` by hand.

Prompt-only changes (no code): a deploy won't update an existing DB row.
Push it from CT 114 (back up the live row first; `cache_agents=False`, so
it takes effect on the next request):

```bash
cd /opt/mealie-agent
AUTH="Authorization: Bearer $(grep ^PROMPTS_ADMIN_TOKEN= .env | cut -d= -f2- | tr -d "\"'")"
curl -sf -H "$AUTH" http://127.0.0.1:8000/prompts/rules > /tmp/rules.live.json
python3 -c 'import json;print(json.dumps({"body":open("prompts/rules.md").read()}))' \
  | curl -sf -X PUT -H "$AUTH" -H 'Content-Type: application/json' \
      --data-binary @- http://127.0.0.1:8000/prompts/rules
```

## Upgrading the strands-pg framework

```bash
bash <(curl -sSL https://raw.githubusercontent.com/peterb154/strands-pgsql-agent-framework/main/install.sh) \
    . --refresh --ref v0.7.0
```

`--refresh` only touches `strands_pg/` and the framework-numbered
migrations (`001-099*.sql`). Your `app.py`, `tools/`, `prompts/`,
`Dockerfile` are left alone.

## Troubleshooting

```bash
# Agent container logs
ssh root@192.168.0.24 'docker logs --tail 100 mealie-agent-agent-1'

# Incremental sync timer
ssh root@192.168.0.24 'systemctl list-timers mealie-agent-sync --no-pager'
ssh root@192.168.0.24 'journalctl -u mealie-agent-sync.service --since "1 hour ago"'

# Full recipe resync (takes ~22 min for 5k+ recipes)
ssh root@192.168.0.24 'nohup docker compose -f /opt/mealie-agent/docker-compose.yml \
  exec -T agent python /app/scripts/sync_recipes.py --full \
  > /opt/mealie-agent/sync.log 2>&1 &'
```

NPM shim-injection gotcha (if the floating pill disappears): see
[`local_network/npm/`](https://github.com/peterb154/local_network/tree/main/npm).
The `--refresh` flag on upstream won't restore this — it's an NPM-side
patch, run the idempotent script there.

## License

MIT, same as the framework.
