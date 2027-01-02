import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { MinerSheet } from "@/components/app/MinerSheet";
import { APP_HOST } from "@/lib/hosts";
import { minerHref, uidOf } from "@/lib/miners";

type Props = { params: Promise<{ uid: string }> };

/** Rendered on the first visit, then cached like every page (an empty list asks for that). */
export async function generateStaticParams(): Promise<{ uid: string }[]> {
  return [];
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const uid = uidOf((await params).uid);
  return uid === null ? { title: "Miner" } : { title: `uid ${uid}`, alternates: { canonical: `https://${APP_HOST}${minerHref(uid)}` } };
}

export default async function MinerPage({ params }: Props) {
  const uid = uidOf((await params).uid);
  if (uid === null) notFound();
  return <MinerSheet key={uid} uid={uid} />;
}
