import Link from "next/link";
import s from "@/components/app/App.module.css";
import d from "@/components/live/LiveDesk.module.css";
import { MINERS } from "@/lib/hosts";

/** Inside the dashboard's own frame: the root not-found page brings a second header and footer. */
export default function DashboardNotFound() {
  return (
    <div className={`${d.card} ${s.empty}`}>
      <h1>No miner at this address</h1>
      <p>A miner’s page ends in its uid, a whole number from 0 to 65535. To look one up by hotkey, use the list.</p>
      <Link href={MINERS}>See all miners</Link>
    </div>
  );
}
