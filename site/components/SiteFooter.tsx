import Link from "next/link";
import { REPO_URL, repoPublic } from "@/lib/config";
import s from "./SiteFooter.module.css";

/** Two compact rows: the links, then the credit and licence. Each page says where its own data
 * came from; the closing call to action is the home page's. */
export function SiteFooter() {
  const pub = repoPublic();
  return (
    <footer className={s.footer}>
      <div className={`wrap ${s.rows}`}>
        <nav aria-label="Footer">
          <ul className={s.links}>
            {pub && (
              <>
                <li>
                  <a href={REPO_URL}>GitHub</a>
                </li>
                <li>
                  <a href={`${REPO_URL}#readme`}>README</a>
                </li>
              </>
            )}
            <li>
              <Link href="/verify">Verify</Link>
            </li>
            <li>
              <Link href="/rounds">Rounds</Link>
            </li>
          </ul>
        </nav>
        <p className={s.credit}>
          Built for the 2026 Bittensor Global Hackathon, Track 1.{" "}
          {pub ? <a href={`${REPO_URL}/blob/main/LICENSE`}>MIT License</a> : "MIT License"}. No
          analytics, no cookies, no third-party requests.
        </p>
      </div>
    </footer>
  );
}
