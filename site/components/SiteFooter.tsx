import Link from "next/link";
import { dataUrl, MINING_URL, REPO_URL, VIDEO_LINK } from "@/lib/config";
import s from "./SiteFooter.module.css";

/** The mast (design/v2/c): what the site is, its pages in four groups by what a visitor came to do,
 * then the wordmark large on ink and the credit. Each page says where its own data came from. */
export function SiteFooter() {
  return (
    <footer className={s.mast}>
      <div className="container">
        <div className={s.top}>
          <div className={s.about}>
            <p>Invoices and receipts into JSON, with every score open to recompute.</p>
            <p className={s.net}>Bittensor testnet, netuid 697</p>
          </div>
          <nav className={s.groups} aria-label="Footer">
            <div>
              <h2 id="foot-check">Check</h2>
              <ul aria-labelledby="foot-check">
                <li>
                  <Link href="/leaderboard">Leaderboard</Link>
                </li>
                <li>
                  <Link href="/rounds">Rounds</Link>
                </li>
                <li>
                  <Link href="/verify">Verify a round</Link>
                </li>
                <li>
                  <a href={`${dataUrl()}/rounds/index.json`}>Round files (JSON)</a>
                </li>
              </ul>
            </div>
            <div>
              <h2 id="foot-try">Try</h2>
              <ul aria-labelledby="foot-try">
                <li>
                  <Link href="/try">Try an invoice</Link>
                </li>
                <li>
                  <Link href="/be-the-miner">Score an answer</Link>
                </li>
                <li>
                  <a href={VIDEO_LINK}>Demo video</a>
                </li>
              </ul>
            </div>
            <div>
              <h2 id="foot-mine">Mine</h2>
              <ul aria-labelledby="foot-mine">
                <li>
                  <Link href={MINING_URL}>Run a miner</Link>
                </li>
                <li>
                  <Link href="/docs/scoring">Scoring and pay</Link>
                </li>
                <li>
                  <Link href="/docs/faq">Miner FAQ</Link>
                </li>
                <li>
                  <Link href="/docs/troubleshooting">Troubleshooting</Link>
                </li>
              </ul>
            </div>
            <div>
              <h2 id="foot-project">Project</h2>
              <ul aria-labelledby="foot-project">
                <li>
                  <Link href="/docs">Docs</Link>
                </li>
                <li>
                  <Link href="/docs/mechanism">Attacks and limits</Link>
                </li>
                <li>
                  <Link href="/docs/roadmap">Roadmap</Link>
                </li>
                <li>
                  <Link href="/docs/security">Security</Link>
                </li>
                <li>
                  <a href={REPO_URL}>GitHub</a>
                </li>
                <li>
                  <a href={`${REPO_URL}#readme`}>README</a>
                </li>
              </ul>
            </div>
          </nav>
        </div>
        <div className={s.wordBox} aria-hidden="true">
          <p className={s.word}>Ledgerline</p>
        </div>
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
