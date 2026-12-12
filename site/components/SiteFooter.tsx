import { REPO_URL, repoPublic, vpsUrl } from "@/lib/config";
import s from "./SiteFooter.module.css";

export function SiteFooter() {
  return (
    <footer className={s.footer}>
      <div className={`wrap ${s.cols}`}>
        <div>
          <p>Ledgerline, a subnet built for the 2026 Bittensor Global Hackathon, Track 1.</p>
          <p>No analytics, no cookies, no third-party requests.</p>
          {repoPublic() && (
            <p>
              Source code: <a href={REPO_URL}>{REPO_URL.replace("https://", "")}</a>
            </p>
          )}
        </div>
        <p>
          Data comes from the validator&apos;s public files at <a href={`${vpsUrl()}/`}>{vpsUrl()}</a>:
          leaderboard.json, rounds/index.json, the round logs and their self-check results. Pages
          are refreshed about once a minute and say when their data was fetched.
        </p>
      </div>
    </footer>
  );
}
