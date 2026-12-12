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

/** GitHub's mark (Octicons mark-github, MIT), drawn in the text colour. */
function GitHubMark() {
  return (
    <svg width="18" height="18" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path
        fill="currentColor"
        d="M8 0c4.42 0 8 3.58 8 8a8.013 8.013 0 0 1-5.45 7.59c-.4.08-.55-.17-.55-.38 0-.27.01-1.13.01-2.2 0-.75-.25-1.23-.54-1.48 1.78-.2 3.65-.88 3.65-3.95 0-.88-.31-1.59-.82-2.15.08-.2.36-1.02-.08-2.12 0 0-.67-.22-2.2.82-.64-.18-1.32-.27-2-.27-.68 0-1.36.09-2 .27-1.53-1.03-2.2-.82-2.2-.82-.44 1.1-.16 1.92-.08 2.12-.51.56-.82 1.28-.82 2.15 0 3.06 1.86 3.75 3.64 3.95-.23.2-.44.55-.51 1.07-.46.21-1.61.55-2.33-.66-.15-.24-.6-.83-1.23-.82-.67.01-.27.38.01.53.34.19.73.9.82 1.13.16.45.68 1.31 2.69.94 0 .67.01 1.3.01 1.49 0 .21-.15.45-.55.38A7.995 7.995 0 0 1 0 8c0-4.42 3.58-8 8-8Z"
      />
    </svg>
  );
}

/** Rendered by each page (not the layout) so the current page is marked without client JS. One
 * row at every width: below 30rem the wordmark is hidden from sight (it stays the link's name)
 * and, if the links still do not fit, they scroll sideways inside the nav instead of wrapping. */
export function SiteHeader({ current }: { current: Section }) {
  return (
    <header className={s.header}>
      <a className="skip" href="#main">
        Skip to content
      </a>
      <div className={`wrap ${s.bar}`}>
        <Link className={s.brand} href="/" aria-current={current === "home" ? "page" : undefined}>
          <Mark />
          <span className={s.wordmark}>Ledgerline</span>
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
                <a className={s.icon} href={REPO_URL} aria-label="GitHub repository">
                  <GitHubMark />
                </a>
              </li>
            )}
          </ul>
        </nav>
      </div>
    </header>
  );
}
