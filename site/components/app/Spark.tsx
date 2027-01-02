import s from "./App.module.css";

/** A small line over the desk's rounds, 0 at the foot and 1 at the top; a missed round is a gap. */
export function Spark({ values, colour }: { values: readonly (number | null)[]; colour: string }) {
  let pen = false;
  const d = values
    .map((v, i) => {
      if (v === null) {
        pen = false;
        return "";
      }
      const alone = !pen && (values[i + 1] ?? null) === null; // a single round is a dot
      const step = `${pen ? "L" : "M"}${i} ${(1 - v).toFixed(3)}${alone ? "h0.01" : ""}`;
      pen = true;
      return step;
    })
    .join("");
  return (
    <svg className={s.spark} viewBox={`0 -0.05 ${Math.max(1, values.length - 1)} 1.1`} preserveAspectRatio="none" aria-hidden="true">
      <path d={d} style={{ stroke: colour }} />
    </svg>
  );
}
