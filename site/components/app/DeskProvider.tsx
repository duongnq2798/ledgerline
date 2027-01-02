"use client";

import { createContext, type ReactNode, useContext, useMemo } from "react";
import { colours } from "@/components/live/color";
import { useDesk } from "@/components/live/LiveDesk";
import { type Desk, everyone, type History } from "@/lib/desk";

export interface Live {
  desk: Desk;
  fresh: boolean;
  settled: boolean;
  history: History;
  paint: ReadonlyMap<string, string>;
}
const Context = createContext<Live | null>(null);

/** The dashboard's one feed: the layout holds it, so moving between its pages starts no new reading
 * and every panel shows the same round. */
export function DeskProvider({ initial, history, children }: { initial: Desk; history: History; children: ReactNode }) {
  const { desk, fresh, settled } = useDesk(initial);
  const paint = useMemo(() => colours(everyone(desk, history)), [desk.rounds, desk.past, history]);
  const value = useMemo(() => ({ desk, fresh, settled, history, paint }), [desk, fresh, settled, history, paint]);
  return <Context value={value}>{children}</Context>;
}

export function useLive(): Live {
  const live = useContext(Context);
  if (!live) throw new Error("outside the dashboard's layout");
  return live;
}
