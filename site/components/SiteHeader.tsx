import Link from "next/link";
import { MINING_URL, REPO_URL } from "@/lib/config";
import { Mark } from "./Mark";
import s from "./SiteHeader.module.css";

export type Section = "home" | "leaderboard" | "rounds" | "verify" | "try" | "miner" | "docs";

const LINKS: [Exclude<Section, "home">, string, string][] = [
  ["leaderboard", "/leaderboard", "Leaderboard"],
  ["rounds", "/rounds", "Rounds"],
  ["verify", "/verify", "Verify"],
  ["try", "/try", "Try an invoice"],
  ["miner", "/be-the-miner", "Be the miner"],
  ["docs", "/docs", "Docs"],
];

function Links({ current }: { current: Section }) {
  return (
    <>
      {LINKS.map(([key, href, label]) => (
        <li key={key}>
          <Link href={href} aria-current={current === key ? "page" : undefined}>
            {label}
          </Link>
        </li>
      ))}
      <li>
        <a href={REPO_URL} aria-label="GitHub repository">
          GitHub
        </a>
      </li>
    </>
  );
}

/** The slab: an ink bar across the top of every page (design/v2/c). Rendered by each page (not the
 * layout) so the current page is marked without client JS. The wordmark shows at every width;
 * below 68rem the links fold into a native <details> menu, so the menu needs no script either. */
export function SiteHeader({ current }: { current: Section }) {
  return (
    <header className={s.slab}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className={`container ${s.bar}`}>
        <Link className={s.brand} href="/" aria-current={current === "home" ? "page" : undefined}>
          <Mark />
          <b className={s.wordmark}>Ledgerline</b>
          <span className={s.net}>subnet 697, testnet</span>
        </Link>
        <nav className={s.nav} aria-label="Main">
          <ul>
            <Links current={current} />
          </ul>
        </nav>
        <a className={s.cta} href={MINING_URL}>
          Run a miner
        </a>
        <details className={s.menu}>
          <summary>Menu</summary>
          <nav aria-label="Main, folded">
            <ul>
              <Links current={current} />
              <li>
                <a href={MINING_URL}>Run a miner</a>
              </li>
            </ul>
          </nav>
        </details>
      </div>
    </header>
  );
}
