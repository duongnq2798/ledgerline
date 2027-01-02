import type { Metadata } from "next";
import type { ReactNode } from "react";
import { DeskProvider } from "@/components/app/DeskProvider";
import { Shell } from "@/components/app/Shell";
import s from "@/components/app/App.module.css";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";
import { VpsDown } from "@/components/VpsDown";
import history from "@/content/history.json";
import { homeUrl } from "@/lib/config";
import type { History } from "@/lib/desk";
import { APP } from "@/lib/hosts";
import { getDesk, getRecentStamps, getRoundIndex } from "@/lib/vps";

export const revalidate = 60;
export const metadata: Metadata = {
  title: { default: "Dashboard", template: "%s | Ledgerline dashboard" },
  description: "Every miner of Bittensor testnet subnet 697: its share, its skill, each answer it gave and what to fix, read live from the public round logs.",
};

/** Every page of the dashboard draws from one desk, read here. */
export default async function DashboardLayout({ children }: { children: ReactNode }) {
  const index = await getRoundIndex();
  const desk = index.ok ? await getDesk(index, await getRecentStamps(index.data), history.to) : null;
  if (!desk)
    return (
      <>
        <SiteHeader current="home" />
        <main id="main" className={s.down}>
          <h1>Dashboard</h1>
          <VpsDown url={index.url} reason={index.ok ? "no round log could be read" : index.reason} />
          <p>
            <a href={APP}>Try again</a>
          </p>
        </main>
        <SiteFooter />
      </>
    );
  return (
    <DeskProvider initial={desk} history={history as History}>
      <Shell home={homeUrl()}>{children}</Shell>
    </DeskProvider>
  );
}
