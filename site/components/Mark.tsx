/** The mark: three rules of a ledger page, the middle one shorter and verified-green (spec §4).
 * Drawn on a 16-unit grid so it stays crisp as a 16 px favicon. Same geometry as app/icon.svg
 * and ledgerline/brand.py MARK_SVG. */
export function Mark({ size = 20 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 16 16" aria-hidden="true" focusable="false">
      <rect x="2" y="2" width="12" height="2" fill="currentColor" />
      <rect x="2" y="7" width="8" height="2" fill="var(--verified)" />
      <rect x="2" y="12" width="12" height="2" fill="currentColor" />
    </svg>
  );
}
