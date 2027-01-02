import type { Metadata } from "next";
import { Overview } from "@/components/app/Overview";
import { APP_HOST } from "@/lib/hosts";

export const metadata: Metadata = {
  title: { absolute: "Overview | Ledgerline dashboard" },
  alternates: { canonical: `https://${APP_HOST}/` },
};

export default function OverviewPage() {
  return <Overview />;
}
