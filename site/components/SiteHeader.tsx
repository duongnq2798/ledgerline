import Link from "next/link";
import { MINING_URL, REPO_URL } from "@/lib/config";
import { APP } from "@/lib/hosts";
import { FoldMenu } from "./FoldMenu";
import { Mark } from "./Mark";
import s from "./SiteHeader.module.css";

export type Section = "home" | "leaderboard" | "rounds" | "verify" | "try" | "miner" | "docs";

const LINKS: [Exclude<Section, "home">, string, string][] = [
  ["leaderboard", "/leaderboard", "Leaderboard"],
  ["rounds", "/rounds", "Rounds"],
  ["verify", "/verify", "Verify"],
  ["try", "/try", "Try an invoice"],
  ["miner", "/be-the-miner", "Score an answer"],
  ["docs", "/docs", "Docs"],
];

function Links({ current }: { current: Section }) {
  return (
    <>
      <li>
        {/* On its own host (lib/hosts.ts), so a plain link. */}
        <a href={APP}>Dashboard</a>
      </li>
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
 * layout) so the current page is marked without client JS. It stays in reach while the page scrolls,
 * except on /be-the-miner, whose document and button bar already hold the top and the bottom. The
 * wordmark shows at every width; below 74rem the links fold into a native <details> menu. */
export function SiteHeader({ current }: { current: Section }) {
  return (
    <header className={current === "miner" ? s.slab : `${s.slab} ${s.stay}`} data-stay={current === "miner" ? undefined : ""}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className={`container ${s.bar}`}>
        <Link className={s.brand} href="/" prefetch={current === "home" ? false : undefined} aria-current={current === "home" ? "page" : undefined}>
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
        <FoldMenu className={s.menu}>
          <summary>
            <span className={s.whenShut}>Menu</span>
            <span className={s.whenOpen}>Close</span>
          </summary>
          <nav aria-label="Main, folded">
            <ul>
              <Links current={current} />
              <li className={s.main}>
                <a href={MINING_URL}>Run a miner</a>
              </li>
            </ul>
          </nav>
        </FoldMenu>
      </div>
    </header>
  );
}
