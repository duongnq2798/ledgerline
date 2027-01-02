/** The dashboard's own address, app.ledgerlinesubnet.com, served by the same deployment as the main
 * site. Every page has one address: the dashboard's two sections on the app host, all others on the
 * main one. Other hosts (localhost, a preview, the vercel.app name) serve everything as it is. */

export const MAIN_HOST = "ledgerlinesubnet.com";
export const APP_HOST = "app.ledgerlinesubnet.com";

/** The dashboard's overview: the root of the app host, /app everywhere else. */
export const APP = "/app";
export const MINERS = "/miners";

/** The main site's sections. test/hosts.test.ts holds this list against the folders in app/. */
export const MAIN_SECTIONS = ["leaderboard", "rounds", "verify", "try", "be-the-miner", "docs", "llms.txt", "sitemap.xml"];

/** The address bar says "/" on the app host and "/app" elsewhere: one page, one name. */
export const pagePath = (path: string): string => (path === "/" ? APP : path);

const on = (host: string) => [{ type: "host" as const, value: host }];

/** next.config.ts. All temporary (307): a browser keeps a permanent one for good. */
export const hostRedirects = () => [
  { source: APP, has: on(APP_HOST), destination: "/", permanent: false },
  ...MAIN_SECTIONS.map((x) => ({ source: `/${x}/:path*`, has: on(APP_HOST), destination: `https://${MAIN_HOST}/${x}/:path*`, permanent: false })),
  { source: APP, has: on(MAIN_HOST), destination: `https://${APP_HOST}/`, permanent: false },
  { source: `${MINERS}/:path*`, has: on(MAIN_HOST), destination: `https://${APP_HOST}${MINERS}/:path*`, permanent: false },
];

/** Before the files: the main site's home page also lives at "/". */
export const hostRewrites = () => [{ source: "/", has: on(APP_HOST), destination: APP }];
