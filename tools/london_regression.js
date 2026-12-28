// Dumps every London figure, ranking and link the app produces, across modes and filters, to compare before and after a change.
const { chromium } = require('playwright');
const crypto = require('crypto');
(async () => {
  const b = await chromium.launch(); const out = {};
  for (const f of process.argv.slice(2)) {
    const p = await b.newPage({viewport: {width:1280,height:850}});
    await p.goto('file://' + f + '#buy'); await p.waitForTimeout(1500);
    const dump = await p.evaluate(() => {
      const res = [];
      const snap = tag => { for (const lv of ["borough", "district"]) { state.level = lv; state.sel = lv === "borough" ? "Southwark" : "SE15"; render();
        const rows = view(), duo = duoScores(rows);
        res.push([tag, lv, rows.map(r => [r.a.key, r.v, r.fits, r.token, r.thin, r.bad.map(x => x.miss), (allIn(r.a) || {}).total, duo.get(r.a) || null, rmLink(r.a, lv === "district", false), rmLink(r.a, lv === "district", true), r.a.tt]),
          document.getElementById("map-title").textContent, document.getElementById("list-body").innerText, document.getElementById("detail").innerText, document.getElementById("legend").innerText]); } };
      state.star = ["d:SE15", "b:Camden"];
      for (const m of ["trend", "buy", "rent"]) { state.mode = m; snap(m); }
      state.mode = "buy"; state.dest = "bank"; state.maxMin = 40; state.near.st = 800; state.avoid.crime = true; state.type = "F"; snap("filters");
      state.duo.on = true; state.dest2 = "waterloo"; state.maxMin2 = 50; snap("duo"); state.duo.on = false; state.byPrio = true; snap("prio"); state.byPrio = false; state.byCost = true; snap("cost");
      state.mode = "rent"; state.beds = "any"; snap("rent-any"); state.bbeds = "2"; state.mode = "buy"; snap("bbeds");
      res.push(["short", document.getElementById("short").innerText]);
      return JSON.stringify(res);
    });
    out[f] = dump; console.log(f.split("/").pop(), dump.length, crypto.createHash("sha1").update(dump).digest("hex"));
    await p.close();
  }
  const [a, c] = Object.values(out);
  if (a !== c) { const A = JSON.parse(a), C = JSON.parse(c); for (let i = 0; i < A.length; i++) if (JSON.stringify(A[i]) !== JSON.stringify(C[i])) { console.log("DIFF in", A[i][0], A[i][1]); for (let k = 2; k < A[i].length; k++) if (JSON.stringify(A[i][k]) !== JSON.stringify(C[i][k])) { const x = JSON.stringify(A[i][k]), y = JSON.stringify(C[i][k]); let j = 0; while (x[j] === y[j]) j++; console.log(" field", k, "\n  before:", x.slice(Math.max(0, j - 80), j + 160), "\n  after: ", y.slice(Math.max(0, j - 80), j + 160)); } break; } }
  else console.log("IDENTICAL");
  await b.close();
})();
