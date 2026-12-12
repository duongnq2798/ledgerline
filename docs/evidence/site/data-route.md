# Round files served from the site's CDN (/data/rounds), 2026-12-12

Code: 7b1a95f and 4fb99ca, reviewed (opus), with one fix round. Deployed to production as
ledgerline-subnet-9mwzo735t (aliased to https://ledgerline-subnet.vercel.app).

| Check | Result |
|---|---|
| `GET /data/rounds/round-000109.json.gz`, 1st request | 200, `application/gzip`, no Content-Encoding, `x-vercel-cache: MISS`, site CSP present |
| Same URL, 2nd request | `x-vercel-cache: HIT`. The response shows `cache-control: public, max-age=31536000, immutable` because Vercel keeps `s-maxage` for its own CDN and does not pass it on |
| sha256 of that file, site vs VPS | identical (`43d7a06fb88a5c3c…`) |
| `GET /data/rounds/index.json` | 200, `cache-control: no-store`, byte-identical to the VPS copy |
| `index.json.bak`, `round-1.json.gz`, `..%2Fcli.py`, `ROUND-000109.JSON.GZ` | 404 each |
| `/verify`, `/rounds/109` recipe | `U=https://ledgerline-subnet.vercel.app/data` |
| Rounds 60..109 (50 files) through the site vs the VPS | 49 identical on the first pass. Round 68 failed once on the client (`curl: (92) HTTP/2 stream 1 was not closed cleanly`); a retry gave 200 MISS then HIT, sha identical (`6c9f1d39d4af0a77…`), 48505 bytes. The failure was not cached |

The one failure happened while the operator's own address was being rate-limited by the new
`LEDGERLINE-PUBLIC` chain (the DROP counter went from 145 to 325 during the comparison, which
fetched every file from the VPS directly as well). A likely cause is that the function's request to
the VPS stalled for about 10 s and the function was cut off before the route's own 10 s fetch timeout
could return a clean 502. This has not been confirmed.

## After the fix (b8d0b23, deployed as ledgerline-subnet-9ow2t3syt)

The route's VPS fetch timeout is now 8 s inside a 15 s function limit (`maxDuration`), so a slow
VPS ends in a clean 502 `no-store`. The public-port rate limit was raised to 5/s with a burst of 300
(see `public-ports-firewall.md`).

| Check | Result |
|---|---|
| Rounds 60..110 (51 files) through the site vs the VPS | 51 identical, no client errors |
| `/data/rounds/index.json`, `/` | 200, 200 |
| `LEDGERLINE-PUBLIC` DROP counter over 90 idle seconds | +0 |
| Sources in the `ll-public` hashlimit table | the operator's address and AWS addresses (Vercel functions, e.g. 54.160.202.7, 34.237.76.6), all with full credit |

The DROP counter showed 185 packets between the rule replacement and the end of the comparison.
Their source was not identified. None were dropped while idle, and the full comparison passed.
