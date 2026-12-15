# Call for outside miners: posts

Drafts for the people who run the project to post. Nothing here is posted automatically. Every
number is from 2026-12-14 (round 202); refresh them on the day you post.

Links used:

- guide: https://github.com/duongnq2798/ledgerline/blob/main/docs/mining.md
- site: https://ledgerlinesubnet.com
- leaderboard: https://ledgerlinesubnet.com/leaderboard

Before posting, decide who answers questions and whether we hand out test TAO (the guide says
"ask us in the hackathon Telegram group"). Registration burn was 0.0005 tTAO on 2026-12-14.

## Hackathon Telegram group (English)

> Looking for 2-3 people to mine on our testnet subnet (Ledgerline, netuid 697) this week.
>
> The task: invoice and receipt images in, JSON out. Every 30 minutes the validator renders 8
> fresh documents with exact truth, sends them to every miner and scores the answers. Anyone can
> recompute every round from the published logs.
>
> Right now all 10 miners are ours, so the first outside miner gets real competition data and a
> clean read on how its vision model does against an auditable scorer.
>
> You need Linux/macOS (or WSL2), a public port and a vision model (an API key or a local model).
> `ledgerline miner-check` scores your miner against the real judge before you register, so you
> spend nothing until it works. Registration costs about 0.0005 tTAO; if you have none, reply
> here and we'll help.
>
> Guide (30 min): https://github.com/duongnq2798/ledgerline/blob/main/docs/mining.md

## Bittensor Discord: our own channel #t・ledgerline・697 only (English, shorter)

The server's moderators allow recruiting only in the subnet's own channel. Never post this in
other Bittensor channels or other subnets' channels. A longer, casual version was posted in
#t・ledgerline・697 on 2026-12-15.

> Testnet netuid 697 (Ledgerline) is open to outside miners. Document images to JSON, scored
> against exact generated truth, every round recomputable from public logs. Today every miner is
> ours, so you'd be the first outside one.
>
> `ledgerline miner-check` runs the validator's own judge on your miner locally before you
> register. Burn about 0.0005 tTAO.
> Guide: https://github.com/duongnq2798/ledgerline/blob/main/docs/mining.md

## Vietnamese communities (Tiếng Việt)

> Mình đang tìm 2–3 bạn chạy thử miner trên subnet testnet của nhóm (Ledgerline, netuid 697).
>
> Bài toán: ảnh hóa đơn, biên lai vào, JSON ra (có cả hóa đơn điện tử Việt Nam). Cứ 30 phút
> validator tạo 8 tài liệu mới có đáp án chính xác, gửi cho mọi miner và chấm điểm. Ai cũng tự tính
> lại được từng vòng từ log công khai.
>
> Hiện cả 10 miner đều là của nhóm, nên miner bên ngoài đầu tiên sẽ có dữ liệu cạnh tranh thật.
>
> Cần: Linux/macOS (hoặc WSL2), một cổng mở ra internet, và một mô hình đọc ảnh (API key hoặc chạy
> trên máy). Lệnh `ledgerline miner-check` chấm miner của bạn bằng đúng bộ chấm của validator trước
> khi đăng ký, nên chưa tốn gì cho đến khi chạy ổn. Phí đăng ký khoảng 0.0005 tTAO; chưa có thì nhắn
> mình.
>
> Hướng dẫn (khoảng 30 phút): https://github.com/duongnq2798/ledgerline/blob/main/docs/mining.md

## X (one post)

> Ledgerline (Bittensor testnet, netuid 697) is open to outside miners.
>
> Invoice photo in, JSON out. 8 fresh documents with exact truth every 30 min, and every round
> recomputable from public logs.
>
> Every miner is ours today. Be the first who isn't. Test locally against the real judge before
> you register:
> https://github.com/duongnq2798/ledgerline/blob/main/docs/mining.md

## When someone joins

- Watch for their hotkey in the next published round (`http://77.216.230.5:8100/rounds/`), about
  2.5 hours after their `serve-axon`.
- If their scores are 0, the `reason` field says why (see guide section 7).
- With their consent, record the hotkey and first scored round in
  [docs/evidence](../../evidence/), and update the README line "No third-party miner has
  competed yet" and the judges' table.
