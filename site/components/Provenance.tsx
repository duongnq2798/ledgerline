import { formatUtc } from "@/lib/format";
import { LiveLine } from "./AsOf";
import s from "./Provenance.module.css";

export interface Source {
  label: string;
  url: string;
  fetchedAt: string;
}

/** Where a live block's data came from (spec §3.2): one line, "Live · fetched 16:39 UTC · 4
 * sources", an inline note for any source that is stale, and a disclosure listing each source
 * with its URL and fetch time. */
export function Provenance({ fetchedAt, sources }: { fetchedAt: string; sources: Source[] }) {
  const renderedAt = Date.now();
  return (
    <div className={s.provenance}>
      <p className={s.line}>
        <LiveLine at={fetchedAt} sources={sources.map(({ label, fetchedAt }) => ({ label, fetchedAt }))} renderedAt={renderedAt} />
      </p>
      <details className={s.details}>
        <summary>Sources</summary>
        <ul className={s.list}>
          {sources.map((x) => (
            <li key={x.label}>
              <span className={s.label}>{x.label}</span>
              <a href={x.url}>{x.url}</a>, <span className={s.time}>fetched {formatUtc(x.fetchedAt)}</span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
