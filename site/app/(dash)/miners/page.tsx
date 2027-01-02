import type { Metadata } from "next";
import { Miners } from "@/components/app/Miners";
import { APP_HOST, MINERS } from "@/lib/hosts";

export const metadata: Metadata = { title: "Miners", alternates: { canonical: `https://${APP_HOST}${MINERS}` } };

export default function MinersPage() {
  return <Miners />;
}
