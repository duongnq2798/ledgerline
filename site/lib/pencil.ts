/** Pencil marks for a scanned page: a loop drawn round a box by hand, in two passes that do not
 * quite meet, as the auditor's pencil does. The idea is rough-notation's (MIT); the path is fixed by
 * the box, so the server and every visit draw the same one. */
export type Box = readonly [x: number, y: number, width: number, height: number];

/** A small number in [-1, 1) that depends on n alone. */
const wobble = (n: number) => {
  const v = Math.sin(n * 127.1 + 311.7) * 43758.5453;
  return (v - Math.floor(v)) * 2 - 1;
};

const r1 = (n: number) => Math.round(n * 10) / 10;

/** A loop of 1.1 turns round the box, as one SVG path. `pass` 0 and 1 give the two strokes. */
export function loop([x, y, w, h]: Box, pass = 0): string {
  const cx = x + w / 2;
  const cy = y + h / 2;
  const rx = w / 2 + 8 + pass * 2;
  const ry = h / 2 + 2.5 + pass * 0.5;
  const steps = 10;
  const from = -2.5 + pass * 0.35;
  const points = Array.from({ length: steps + 2 }, (_, i) => {
    const a = from + (i / steps) * Math.PI * 2;
    const n = x + y * 3 + i * 7 + pass * 101;
    const grow = 1 + (i / steps) * 0.05;
    return [cx + Math.cos(a) * rx * grow + wobble(n) * 1.6, cy + Math.sin(a) * ry * grow + wobble(n + 1) * 1.4] as const;
  });
  // Catmull-Rom through the points, written as cubic curves.
  let d = `M${r1(points[0]![0])} ${r1(points[0]![1])}`;
  for (let i = 0; i < points.length - 1; i++) {
    const [p0, p1, p2, p3] = [points[Math.max(0, i - 1)]!, points[i]!, points[i + 1]!, points[Math.min(points.length - 1, i + 2)]!];
    d += `C${r1(p1[0] + (p2[0] - p0[0]) / 6)} ${r1(p1[1] + (p2[1] - p0[1]) / 6)} ${r1(p2[0] - (p3[0] - p1[0]) / 6)} ${r1(p2[1] - (p3[1] - p1[1]) / 6)} ${r1(p2[0])} ${r1(p2[1])}`;
  }
  return d;
}

/** A line drawn under a box, for print too tight for a loop. `pass` 0 and 1 give the two strokes. */
export function underline([x, y, w, h]: Box, pass = 0): string {
  const n = x + y * 3 + pass * 101;
  const at = y + h + 1.5 + pass * 2;
  const from = x - 2 + pass * 7;
  const to = x + w + 5 - pass * 4;
  return `M${r1(from)} ${r1(at + wobble(n) * 0.6)}Q${r1((from + to) / 2)} ${r1(at - 0.9 + wobble(n + 1) * 0.5)} ${r1(to)} ${r1(at + wobble(n + 2) * 0.8)}`;
}
