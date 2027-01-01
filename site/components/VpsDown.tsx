import s from "./Notice.module.css";

/** The honest state when there has never been good data to show (spec §3.4, §6). */
export function VpsDown({ url, reason }: { url: string; reason: string }) {
  return (
    <div className={s.notice} role="status">
      <p className={s.title}>The validator&rsquo;s public files are not reachable</p>
      <p className="small">
        This page tried <code>{url}</code> and got: {reason}. Nothing is shown in its place. The
        page tries again about once a minute.
      </p>
    </div>
  );
}
