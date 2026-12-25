import Link from "next/link";
import { dataUrl, MINING_URL, REPO_URL, VIDEO_LINK } from "@/lib/config";
import s from "./SiteFooter.module.css";

/** The mast (design/v2/c): the wordmark large on ink, the real links under it, then the credit and
 * licence. Each page says where its own data came from. */
export function SiteFooter() {
  return (
    <footer className={s.mast}>
      <div className="container">
        <p className={s.word} aria-hidden="true">
          Ledgerline
        </p>
        <nav aria-label="Footer">
          <ul className={s.links}>
            <li>
              <Link href="/leaderboard">Leaderboard</Link>
            </li>
            <li>
              <Link href="/rounds">Rounds</Link>
            </li>
            <li>
              <Link href="/verify">Verify</Link>
            </li>
            <li>
              <Link href="/try">Try an invoice</Link>
            </li>
            <li>
              <Link href="/be-the-miner">Be the miner</Link>
            </li>
            <li>
              <a href={REPO_URL}>GitHub</a>
            </li>
            <li>
              <a href={`${REPO_URL}#readme`}>README</a>
            </li>
            <li>
              <Link href="/docs">Docs</Link>
            </li>
            <li>
              <Link href={MINING_URL}>Miner guide</Link>
            </li>
            <li>
              <a href={`${dataUrl()}/rounds/index.json`}>Round files</a>
            </li>
            <li>
              <a href={VIDEO_LINK}>Demo video</a>
            </li>
          </ul>
        </nav>
        <div className={s.legal}>
          <p>
            Built for the 2026 Bittensor Global Hackathon, Track 1. <a href={`${REPO_URL}/blob/main/LICENSE`}>MIT License</a>. No
            analytics, no cookies, no third-party requests.
          </p>
          <p>
            Questions go to <a href={`${REPO_URL}/issues`}>GitHub issues</a>.
          </p>
        </div>
      </div>
    </footer>
  );
}
