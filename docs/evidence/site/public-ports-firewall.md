# Firewall limits on the public ports 8100 and 8101 (2026-12-12)

Applied on the user's request ("Làm cả hai"), as `deploy/README.md` section 9 describes. The rules
were saved first to `/root/ledgerline/run/iptables-before-public-<UTC>.txt` on the VPS. Before the
change, `INPUT` (policy ACCEPT) held one rule, the jump to `LEDGERLINE-MINERS`. conntrack was
already loaded and in use (750 of 262144 entries). Docker is present; its traffic goes through
FORWARD.

After (`iptables -S INPUT`, `iptables -S LEDGERLINE-PUBLIC`):

```
-P INPUT ACCEPT
-A INPUT -p tcp -m tcp --dport 8091:8099 -j LEDGERLINE-MINERS
-A INPUT -p tcp -m multiport --dports 8100,8101 -j LEDGERLINE-PUBLIC
-N LEDGERLINE-PUBLIC
-A LEDGERLINE-PUBLIC -i lo -j RETURN
-A LEDGERLINE-PUBLIC -s 77.216.230.5/32 -j RETURN
-A LEDGERLINE-PUBLIC -p tcp -m tcp --tcp-flags FIN,SYN,RST,ACK SYN -m connlimit --connlimit-above 32 --connlimit-mask 32 --connlimit-saddr -j REJECT --reject-with tcp-reset
-A LEDGERLINE-PUBLIC -p tcp -m tcp --tcp-flags FIN,SYN,RST,ACK SYN -m hashlimit --hashlimit-above 1/sec --hashlimit-burst 120 --hashlimit-mode srcip --hashlimit-name ll-public --hashlimit-htable-expire 120000 -j DROP
-A LEDGERLINE-PUBLIC -j RETURN
```

## Checks from outside (operator's machine)

| Check | Result |
|---|---|
| `GET :8101/health` | `{"ok":true,"trusted_miners":2,"published_round":109,"budget_left_today":200}` |
| `GET :8100/rounds/index.json` | 200 |
| 40 connections held open at once to 8100 | 32 opened, 8 refused (TCP reset) |
| 150 new connections in a row to 8100 | 139 connected, 11 dropped once the burst was spent (138 s, because each dropped SYN waited out a 2 s timeout) |
| `/health` again after the probe | ok |
| Public site `/` after revalidating | `in round 109` |
| Public site `/try` | gateway `Open` |

Counters after the probe: REJECT 53 packets, DROP 145 packets (SYN retransmits included),
RETURN 1409.

## Rate raised later the same day

After a transient failure of the site's `/data/rounds` route while the operator's address was being
throttled (see `data-route.md`), rule 4 was replaced, keeping the connection limit:

```
iptables -R LEDGERLINE-PUBLIC 4 -p tcp --syn -m hashlimit --hashlimit-name ll-public --hashlimit-mode srcip --hashlimit-above 5/second --hashlimit-burst 300 --hashlimit-htable-expire 120000 -j DROP
-A LEDGERLINE-PUBLIC -p tcp -m tcp --tcp-flags FIN,SYN,RST,ACK SYN -m hashlimit --hashlimit-above 5/sec --hashlimit-burst 300 --hashlimit-mode srcip --hashlimit-name ll-public --hashlimit-htable-expire 120000 -j DROP
```

