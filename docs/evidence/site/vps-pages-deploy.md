# VPS pages deploy evidence (Plan 6 Task 7 pages live)

Deployed 2026-12-12 on the user's request ("Deploy các trang VPS mới lên luôn"). The tree
shipped is `10acf68`, which is `feat/site` with `feat/gateway-anchors` (`d9b125d`) merged in, so it
keeps the write-stall guard that was already live (`da859c8`).

## Before

- `/root/ledgerline/app/DEPLOYED_SHA` = `da859c8d512cfdbc9ae935f0912f0fecc5696048`
- Code that changed against it: `ledgerline/brand.py` (new), `ledgerline/gateway/pages.py`,
  `ledgerline/selfcheck.py`, `ledgerline/validator/logs.py`. These are the HTML-producing
  functions only (Plan 6 D20). `ledgerline/gateway/conn.py` is identical, and
  `deploy/requirements.lock.txt` did not change.
- Merged tree, locally: ruff `All checks passed!`; pytest `1 failed, 1100 passed, 13 skipped`.
  The one failure, `tests/anchors/test_pool.py::test_anchors_build_cli_renders_pages_at_print_scale`
  (a Plan 5 print render the merge does not touch), passed when re-run on its own (`1 passed in 4.01s`).
  It looks like a timeout under load.

## Deploy

```
$ LEDGERLINE_DEPLOY_CONFIRM=ledgerline-vps scripts/deploy_push.sh ledgerline-vps 10acf68
deployed 10acf689a75164dd6a4288ecad6012d996b85e92
installed: selfcheck.PAGE_FORMAT 2, brand.SITE_URL https://ledgerline-subnet.vercel.app,
           gateway/conn.py WRITE_STALL_S = 10.0
```

The restart came right after round 113 finished (04:47:16, VPS clock). It covered only the three
programs whose pages changed. The nine miners and `public` kept running.

```
$ supervisorctl -c supervisord.conf restart gateway selfcheck validator
gateway: stopped / selfcheck: stopped / validator: stopped
gateway: started / selfcheck: started / validator: started
all 13 programs RUNNING; data/heartbeat.json rewritten 05:06:44
```

## After

| Page | Check | Result |
|---|---|---|
| Gateway `http://77.216.230.5:8101/` | new brand (site link, `div.scroll`) | 200, present |
| Gateway `/health` | answers | `{"ok":true,"trusted_miners":2,"published_round":109,"budget_left_today":200}` |
| Round pages `http://77.216.230.5:8100/rounds/` | `PAGE_FORMAT` 2 rewrite | 94 of 94 round pages in the new format; `index.html` has the site link |
| Round 108 page | stamp | `class="stamp MATCH"` |
| First round under the new code | validator + self-check | `round 114 done: 9 miners, commit=True, weights=set` (05:17:16); round 109 published; its `check.json` verdict `MATCH` (05:18:15), page stamp `MATCH` |
| Leaderboard `http://77.216.230.5:8100/` | rewritten by the restarted validator after round 114 | 05:17:16, site link present, `div.scroll`, 70 `class="n"` number cells |
| Public site `https://ledgerline-subnet.vercel.app/` | still reads the VPS files | `in round 108` on the first revalidated read (it reads JSON, not these pages) |

## Rollback

Redeploy the previous tree, then restart the same three programs:

```
LEDGERLINE_DEPLOY_CONFIRM=ledgerline-vps scripts/deploy_push.sh ledgerline-vps da859c8
supervisorctl -c supervisord.conf restart gateway selfcheck validator
```

`PAGE_FORMAT` drops back to `"1"`, so the self-check rewrites the round pages in the old look.
