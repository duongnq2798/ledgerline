import type { Who } from "@/lib/desk";

/** Categorical slots on the desk's dark card (#1B1815), checked with the palette validator: all
 * five pass contrast, colour-vision separation and the lightness band. A miner keeps its colour in
 * every panel; copies wear their original's. */
const OURS: Record<string, string> = { "VLM-b": "#FC6B33", VLM: "#3D9BE0" };
const OUTSIDE = ["#B58900", "#C46BD6", "#2AA876"];
export const QUIET = "#7D756D";

/** hotkey -> colour. Outside miners take the last three slots in the order given (those in the record
 * first, so a newcomer never repaints them); later ones go quiet. */
export function colours(who: readonly Who[]): Map<string, string> {
  const outside = who.filter((w) => w.kind === "outside");
  return new Map(
    who.map((w) => [
      w.hotkey,
      w.kind === "outside"
        ? (OUTSIDE[outside.indexOf(w)] ?? QUIET)
        : w.kind === "copy"
          ? OURS.VLM!
          : (OURS[w.name] ?? QUIET),
    ]),
  );
}
