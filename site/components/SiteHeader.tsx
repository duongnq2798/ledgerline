import Link from "next/link";
import { REPO_URL, repoPublic } from "@/lib/config";
import { Mark } from "./Mark";
import s from "./SiteHeader.module.css";

export type Section = "home" | "leaderboard" | "rounds" | "verify" | "try";

const LINKS: [Exclude<Section, "home">, string, string][] = [
  ["leaderboard", "/leaderboard", "Leaderboard"],
  ["rounds", "/rounds", "Rounds"],
  ["verify", "/verify", "Verify"],
  ["try", "/try", "Try it"],
];

/** Rendered by each page (not the layout) so the current page is marked without client JS. */
export function SiteHeader({ current }: { current: Section }) {
  return (
    <header className={s.header}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className={`wrap ${s.bar}`}>
        <Link className={s.brand} href="/" aria-current={current === "home" ? "page" : undefined}>
          <Mark />
          Ledgerline
        </Link>
        <nav className={s.nav} aria-label="Main">
          <ul>
            {LINKS.map(([key, href, label]) => (
              <li key={key}>
                <Link href={href} aria-current={current === key ? "page" : undefined}>
                  {label}
                </Link>
              </li>
            ))}
            {repoPublic() && (
              <li>
                <a href={REPO_URL}>GitHub</a>
              </li>
            )}
          </ul>
        </nav>
      </div>
    </header>
  );
}
