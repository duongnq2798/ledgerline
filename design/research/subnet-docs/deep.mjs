import { chromium } from "file:///C:/Users/eric/node_modules/playwright/index.mjs";
const pages = [
 ["ridges-incentive","https://docs.ridges.ai/incentive-mechanism"],
 ["ridges-miner-faq","https://docs.ridges.ai/guides/miner-faq"],
 ["ridges-error-codes","https://docs.ridges.ai/guides/error-codes"],
 ["ridges-roadmap","https://docs.ridges.ai/roadmap"],
 ["lium-penalties","https://docs.lium.io/providers/rewards/penalties"],
 ["lium-calculator","https://docs.lium.io/providers/rewards/calculator"],
 ["lium-scams","https://docs.lium.io/security/official-support-and-scams"],
 ["chutes-miner-scoring","https://chutes.ai/docs/miner-resources/scoring/"],
 ["targon-miner","https://docs.targon.com/providers/miner/"],
 ["bt-mining","https://www.bittensor.com/docs/guides/mining"],
 ["templar-incentive","https://docs.tplr.ai/incentive-design"],
 ["tensorplex-mech","https://docs.tensorplex.ai/tensorplex-docs/tensorplex-dojo-bittensor-subnet/subnet-mechanism"],
];
const b = await chromium.launch();
const ctx = await b.newContext({ viewport: { width: 1440, height: 900 } });
for (const [n,u] of pages) { const p = await ctx.newPage(); try { await p.goto(u,{waitUntil:"domcontentloaded",timeout:45000}); await p.waitForTimeout(3000); await p.screenshot({path:`shots/deep-${n}.jpg`,type:"jpeg",quality:72}); console.log("ok",n);} catch(e){console.log("fail",n,String(e).slice(0,80));} await p.close(); }
await b.close();
