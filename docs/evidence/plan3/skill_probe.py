import gzip, json
from ledgerline.score.aggregate import stratum_skill
for r in (38, 39):
    lg = json.load(gzip.open(f"data/rounds/round-{r:06d}.json.gz"))
    w = lg.get("weights") or {}
    rec = (w.get("receipt") or {}).get("extrinsic_id")
    print(f"round {r} formula {lg['formula']} weights.status {w.get('status')} u16 {w.get('u16')} receipt {rec}")
    ps = lg["post_state"]
    ref = ps["baseline"]["ema"]["syn"]
    print(f"  baseline ema syn {ref}")
    for hk in ("5Fc21cpq6qfVkJ1pQQm8V9qrqQKQWWR5cTY3ySTNNGzWoRau", "5HEKPcmbsbhmV1VJxHBYNYUPVnAfuHGCVoghxoBHb6PyYT6C",
               "5H3sCUWoFUdQK8TXZpMh8CTTyUXJaPhb4N1adKvrt9X18zFD"):
        t = ps["miners"][hk]
        a = t["ema"]["syn"]
        print(f"  {hk[:8]} n {t['n']['syn']} ema {a} stratum_skill {stratum_skill(a, ref)} logged skill {lg['skills'].get(hk)}")
