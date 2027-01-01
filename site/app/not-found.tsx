import type { Metadata } from "next";
import Link from "next/link";
import { PageHead } from "@/components/PageHead";
import { SiteFooter } from "@/components/SiteFooter";
import { SiteHeader } from "@/components/SiteHeader";

export const metadata: Metadata = { title: "Not found" };

export default function NotFound() {
  return (
    <>
      <SiteHeader current="home" />
      <main id="main" className="wrap">
        <PageHead title="Not found">
          There is no page here. A round number that is not in the published index has no page either.
        </PageHead>
        <p>
          <Link href="/rounds">Published rounds</Link>
        </p>
      </main>
      <SiteFooter />
    </>
  );
}
