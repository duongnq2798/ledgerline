"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import type { ReactNode } from "react";
import { FoldMenu } from "@/components/FoldMenu";
import { Status } from "@/components/live/LiveDesk";
import d from "@/components/live/LiveDesk.module.css";
import { useNow } from "@/components/live/useNow";
import { Mark } from "@/components/Mark";
import { REPO_URL } from "@/lib/config";
import { clockAt, countdown } from "@/lib/desk";
import { APP, MINERS, pagePath } from "@/lib/hosts";
import s from "./App.module.css";
import { useLive } from "./DeskProvider";

/** 16-unit line icons, drawn for the dashboard: ruled lines, as in the mark. */
const ICONS = {
  overview: "M2 3.500h12M2 8h7M2 12.500h12",
  miners: "M5 5h6v6H5zM6.500 2v3M9.500 2v3M6.500 11v3M9.500 11v3M2 6.500h3M2 9.500h3M11 6.500h3M11 9.500h3",
  rounds: "M8 2a6 6 0 1 0 6 6M8 4.500V8l2.500 1.500M11 2.500l3 .2-.3 3",
  verify: "M2.500 8.500 6 12l7.500-8",
  score: "M3 2.500h10v11H3zM5.500 6h5M5.500 8.500h2.500M9.500 11l1 1 1.800-2.300",
  run: "M2.500 3h11v10h-11zM5 6l2 2-2 2M8.500 10H11",
  invoice: "M4 2v12l1.500-1L7 14l1-1 1 1 1.500-1 1.500 1V2zM6 5.500h4M6 8h4",
  docs: "M8 4C6.500 2.800 4.500 2.500 2.500 2.500v10C4.500 12.500 6.500 12.800 8 14c1.500-1.200 3.500-1.500 5.500-1.500v-10C11.500 2.500 9.500 2.800 8 4zM8 4v10",
} as const;

function Icon({ name }: { name: keyof typeof ICONS }) {
  return (
    <svg className={s.icon} viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <path d={ICONS[name]} />
    </svg>
  );
}

interface Item {
  href: string;
  label: string;
  icon: keyof typeof ICONS;
}
/** The dashboard's own pages, then the site's pages it leads to. */
const GROUPS: { title: string | null; items: Item[] }[] = [
  {
    title: null,
    items: [
      { href: APP, label: "Overview", icon: "overview" },
      { href: MINERS, label: "Miners", icon: "miners" },
    ],
  },
  {
    title: "Check the math",
    items: [
      { href: "/rounds", label: "Rounds", icon: "rounds" },
      { href: "/verify", label: "Verify a round", icon: "verify" },
      { href: "/be-the-miner", label: "Score an answer", icon: "score" },
    ],
  },
  {
    title: "Take part",
    items: [
      { href: "/docs/mining", label: "Run a miner", icon: "run" },
      { href: "/try", label: "Try an invoice", icon: "invoice" },
      { href: "/docs", label: "Docs", icon: "docs" },
    ],
  },
];

/** The menu item a path belongs to. */
export const isCurrent = (href: string, path: string): boolean => path === href || (href !== APP && path.startsWith(`${href}/`));

function Nav({ path, label }: { path: string; label: string }) {
  return (
    <nav className={s.nav} aria-label={label}>
      {GROUPS.map((g) => (
        <div key={g.title ?? "own"}>
          {g.title && <p>{g.title}</p>}
          <ul>
            {g.items.map((x) => (
              <li key={x.href}>
                {x.href === APP || x.href === MINERS ? (
                  <Link href={x.href} aria-current={isCurrent(x.href, path) ? "page" : undefined}>
                    <Icon name={x.icon} />
                    {x.label}
                  </Link>
                ) : (
                  // The main site: another host in production, so a plain link.
                  <a href={x.href}>
                    <Icon name={x.icon} />
                    {x.label}
                  </a>
                )}
              </li>
            ))}
          </ul>
        </div>
      ))}
    </nav>
  );
}

/** The newest rounds as pages of a ledger: public ones written, sealed ones blank, the next one
 * filling as its start comes near. */
function RoundStrip() {
  const { desk } = useLive();
  const now = useNow(Date.parse(desk.fetchedAt));
  const c = clockAt(desk.anchor, desk.open, now);
  const left = c.nextAt - now;
  const done = Math.min(1, Math.max(0, 1 - left / (desk.anchor.delta * 3000)));
  return (
    <div className={s.net}>
      <p>
        <i aria-hidden="true" />
        Bittensor testnet, 697
      </p>
      <div className={s.pages} aria-hidden="true">
        {desk.chain.map(([r, , word]) => (
          <span key={r} data-page="public" data-bad={word === "MISMATCH" || undefined} />
        ))}
        {c.sealed.map((r) => (
          <span key={r} data-page="sealed" />
        ))}
        <span data-page="next">
          <i style={{ transform: `scaleY(${done})` }} />
        </span>
      </div>
      <p>
        Round {c.next} in <b>{countdown(left)}</b>
      </p>
    </div>
  );
}

function Brand() {
  return (
    <Link className={s.brand} href={APP}>
      <Mark size={22} />
      <b>Ledgerline</b>
    </Link>
  );
}

function crumbs(path: string): { href: string; label: string }[] {
  const miners = { href: MINERS, label: "Miners" };
  const uid = /\/miners\/(\d+)$/.exec(path)?.[1];
  if (uid) return [miners, { href: path, label: `uid ${uid}` }];
  return path.startsWith(miners.href) ? [miners] : [{ href: APP, label: "Overview" }];
}

/** The dashboard's frame: a menu that stays, a bar that says where you are and how fresh the data is,
 * and the page. Below 64rem the menu folds into the bar. */
export function Shell({ home, children }: { home: string; children: ReactNode }) {
  const path = pagePath(usePathname());
  const { desk, fresh, settled } = useLive();
  const trail = crumbs(path);
  return (
    <div className={`${d.desk} ${s.shell}`}>
      <a className={`skip ${s.skip}`} href="#main">
        Skip to content
      </a>
      <aside className={s.side} aria-label="Menu">
        <Brand />
        <RoundStrip />
        <Nav path={path} label="Dashboard" />
        <p className={s.sideFoot}>
          <a href={home}>Main site</a>
          <a href={REPO_URL}>GitHub</a>
        </p>
      </aside>
      <div className={s.page}>
        <header className={s.bar}>
          <div className={s.barBrand}>
            <Brand />
          </div>
          <nav className={s.crumbs} aria-label="Breadcrumb">
            <ol>
              {trail.map((x, i) => (
                <li key={x.href}>{i === trail.length - 1 ? <span aria-current="page">{x.label}</span> : <Link href={x.href}>{x.label}</Link>}</li>
              ))}
            </ol>
          </nav>
          <div className={s.barEnd}>
            <Status desk={desk} fresh={fresh} settled={settled} />
            <a className={s.cta} href="/docs/mining">
              Run a miner
            </a>
          </div>
          <FoldMenu className={s.menu}>
            <summary>
              <span className={s.whenShut}>Menu</span>
              <span className={s.whenOpen}>Close</span>
            </summary>
            <div className={s.sheetMenu}>
              <Nav path={path} label="Dashboard, folded" />
              <p className={s.sideFoot}>
                <a href={home}>Main site</a>
                <a href={REPO_URL}>GitHub</a>
              </p>
            </div>
          </FoldMenu>
        </header>
        <main id="main" className={s.main}>
          {children}
        </main>
      </div>
    </div>
  );
}
