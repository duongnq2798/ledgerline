import Link from "next/link";
import type { ReactNode } from "react";
import { DOC_GROUPS, DOCS } from "@/lib/docs";
import s from "./DocsShell.module.css";

/** The docs frame: the page list on the left (folded into a <details> on narrow screens, so it
 * needs no script), the page in the middle, and "On this page" on the right from wide screens up. */
export function DocsShell({
  current,
  toc,
  children,
}: {
  current: string;
  toc?: { id: string; text: string }[];
  children: ReactNode;
}) {
  const list = (
    <nav aria-label="Docs">
      <ul className={s.groups}>
        <li>
          <Link href="/docs" aria-current={current === "" ? "page" : undefined}>
            Start here
          </Link>
        </li>
        {DOC_GROUPS.map((g) => (
          <li key={g}>
            <span className={s.group}>{g}</span>
            <ul>
              {DOCS.filter((d) => d.group === g).map((d) => (
                <li key={d.slug}>
                  <Link href={`/docs/${d.slug}`} aria-current={current === d.slug ? "page" : undefined}>
                    {d.title}
                  </Link>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ul>
    </nav>
  );
  return (
    <div className={`wrap ${s.shell}`}>
      <aside className={s.side}>
        <details className={s.fold}>
          <summary>Docs pages</summary>
          {list}
        </details>
        <div className={s.full}>{list}</div>
      </aside>
      <div className={s.main}>{children}</div>
      {toc && toc.length > 1 && (
        <aside className={s.toc} aria-labelledby="toc-head">
          <p id="toc-head" className={s.tocHead}>
            On this page
          </p>
          <ul>
            {toc.map((t) => (
              <li key={t.id}>
                <a href={`#${t.id}`}>{t.text}</a>
              </li>
            ))}
          </ul>
        </aside>
      )}
    </div>
  );
}
