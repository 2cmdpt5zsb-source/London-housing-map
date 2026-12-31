// Automated checks of every cost formula in the page. Run: node tests/costs.js   (needs Playwright's Chromium)
const { chromium } = require('playwright'), path = require('path');
(async () => {
  const b = await chromium.launch(), p = await b.newPage(); const errs = []; p.on('pageerror', e => errs.push(e.message));
  await p.goto('file://' + path.resolve(__dirname, '..', 'index.html') + '#buy'); await p.waitForTimeout(1500);
  const fails = await p.evaluate(() => {
    const f = [], eq = (name, got, want, tol = 0.5) => { if (!(Math.abs(got - want) <= tol)) f.push(name + ": got " + got + ", expected " + want); };
    state.intro = false; state.wiz = false; state.region = "london"; state.mode = "buy"; state.level = "district";
    // Mortgage: standard repayment formula. £400,000, 10% deposit, 5%, 25 years = £2,104.52 a month
    state.mort = {dep: 10, rate: 5, term: 25}; eq("mortgage", monthly(400000), 2104.52, 0.01);
    state.mort.rate = 0; eq("mortgage at 0%", monthly(400000), 1200, 0.01); state.mort.rate = 5;
    // Stamp duty, main home in England: 0% to £125k, 2% to £250k, 5% to £925k, 10% to £1.5m, 12% above
    state.cost.ftb = false; eq("duty 125k", sdlt(125000), 0); eq("duty 250k", sdlt(250000), 2500); eq("duty 500k", sdlt(500000), 15000); eq("duty 1m", sdlt(1000000), 43750); eq("duty 2m", sdlt(2000000), 153750);
    // First-time buyer relief: 0% to £300k, 5% to £500k; no relief above £500k
    eq("gov.uk example 295k", sdlt(295000), 4750);   // worked example on gov.uk/stamp-duty-land-tax/residential-property-rates
    // Additional property: 5% on top of every band from £40,000. gov.uk example: £300,000 = £20,000
    state.cost.extra = true; eq("additional 300k", sdlt(300000), 20000); eq("additional 39k", sdlt(39000), 0); state.cost.extra = false;
    // Published check figure for the repayment formula: £100,000 at 5% over 25 years = £584.59
    state.mort = {dep: 0, rate: 5, term: 25}; eq("mortgage 100k", monthly(100000), 584.59, 0.01); state.mort = {dep: 10, rate: 5, term: 25};
    // Bank of England averages apply only when the rate is left on automatic
    state.mort.auto = true; eq("auto rate 10% deposit", mRate(), 5.55, 0.001); state.mort.dep = 25; eq("auto rate 25% deposit", mRate(), 5.30, 0.001); state.mort.dep = 5; eq("auto rate 5% deposit, 2-year fix", mRate(), 5.82, 0.001); state.mort = {dep: 10, rate: 5, term: 25};
    state.cost.ftb = true; eq("gov.uk ftb example 500k", sdlt(500000), 10000); eq("ftb 300k", sdlt(300000), 0); eq("ftb 450k", sdlt(450000), 7500); eq("ftb 600k", sdlt(600000), 20000); state.cost.ftb = false;
    // Affordability: loan as a multiple of income (4.5 times is the Bank of England yardstick) and rent as a share of gross income (30% is the ONS yardstick)
    state.mort = {dep: 10, rate: 5, term: 25}; state.cost.inc = 80000; state.cost.debt = 0; eq("max price at 4.5x, 10% deposit", maxPrice(), 400000, 0.01); eq("rate + 1 point", monthlyAt(400000, 6), 2319.49, 0.01);
    { const A0 = AREAS.district.find(x => buyVal(x)[0] != null), pr = buyVal(A0)[0], g = affordOf(A0); eq("loan multiple", g.mult, pr * 0.9 / 80000, 1e-9); if (g.ok !== (pr <= 400000)) f.push("within-lending flag must match 4.5 times income"); eq("share of income", g.share, monthly(pr) / (80000 / 12) * 100, 1e-6); }
    state.cost.inc = null; if (affordOf(AREAS.district[0]) !== null) f.push("no income entered must give no verdict"); if (maxPrice() !== null) f.push("no income must give no maximum price");
    state.mode = "rent"; state.cost.inc = 60000; { const A1 = AREAS.district.find(x => rentOf(x)[0] != null), r = rentOf(A1)[0], g = affordOf(A1); eq("rent share", g.share, r / 5000 * 100, 1e-6); if (g.ok !== (r <= 1500)) f.push("rent flag must match 30% of gross income"); } state.mode = "buy"; state.cost.inc = null;
    // Typical flat charges are a guide only: shown for flats with no service charge entered, never added to the total, and gone once the user enters their own
    { state.type = "F"; state.cost.sc = null; state.cost.gr = null; const A2 = AREAS.district.find(x => allIn(x, true) && buyVal(x)[0] != null), ai = allIn(A2, true), g = leaseGuide(A2, ai); if (!g.includes("£1,865")) f.push("flat guide should quote the London median service charge"); if (!g.includes(gbp(Math.round(ai.total + (1865 + 240) / 12)))) f.push("flat guide total must be the total plus the two medians over 12"); if (!ai.missing.includes("service charge")) f.push("service charge must stay listed as missing");
      state.cost.sc = 1200; state.cost.gr = 0; if (leaseGuide(A2, allIn(A2, true)) !== "") f.push("no guide once both charges are entered"); state.cost.sc = null; state.cost.gr = null; state.type = "A"; if (leaseGuide(A2, allIn(A2, true)) !== "") f.push("no flat guide unless flats are selected"); }
    // Affordability wording: debts stop a plain "within" verdict; extreme deposits make no "homes up to" claim; schools and crime change read as intended
    { state.mode = "buy"; state.type = "A"; state.mort = {dep: 10, rate: 5, term: 25}; state.cost.inc = 500000; state.cost.debt = 0; const A3 = AREAS.district.find(x => buyVal(x)[0] != null && buyVal(x)[0] < 900000); let h = affordHTML(A3);
      if (!h.includes("Within typical mortgage lending")) f.push("high income, no debts should read within"); state.cost.debt = 9000; h = affordHTML(A3); if (h.includes("Within typical mortgage lending") || !h.includes("before your other repayments")) f.push("debts must not give a plain within verdict");
      state.cost.debt = 0; state.mort.dep = 95; if (affordHTML(A3).includes("points to homes up to")) f.push("no homes-up-to claim at a 95% deposit"); state.mort.dep = 0; if (!affordHTML(A3).includes("no deposit are rare")) f.push("0% deposit needs its warning"); state.mort = {dep: 10, rate: 5, term: 25}; state.cost.inc = null; }
    { const R = window.LHM_SCHOOLRES; if (R.england.ks2 !== 65) f.push("primary comparator should be mainstream schools (65)"); if (schoolRes("142263") !== "") f.push("a published 0% must show no result"); if (schoolRes("no-such-urn") !== "") f.push("unknown school must show nothing");
      const pu = Object.keys(R.schools).find(u => R.schools[u][0] === "P" && R.schools[u][1] != null), su = Object.keys(R.schools).find(u => R.schools[u][0] === "S" && R.schools[u][1] != null); if (!schoolRes(pu).startsWith(R.schools[pu][1] + "% met the expected standard")) f.push("primary result wording"); if (!schoolRes(su).includes("Attainment 8 score " + R.schools[su][1] + " out of 90") || !schoolRes(su).includes("provisional")) f.push("secondary result wording"); }
    { const C = window.LHM_CRIMECHANGE, ks = Object.keys(C.areas).filter(k => k.startsWith("d:") && AREAS.district.some(x => x.key === k.slice(2))), find = fn => { const k = ks.find(k => C.areas[k][0] != null && fn(C.areas[k])); return k && AREAS.district.find(x => x.key === k.slice(2)); };
      const flat = find(v => Math.abs(v[0]) < 5), up = find(v => v[0] >= 5), down = find(v => v[0] <= -5); if (flat && !crimeChangeRow(flat).includes("little change")) f.push("under 5% must read little change"); if (up && !crimeChangeRow(up).includes("up about " + Math.round(C.areas["d:" + up.key][0]) + "%")) f.push("crime rise wording"); if (down && !crimeChangeRow(down).includes("down about")) f.push("crime fall wording");
      if (/\bsafe|unsafe/i.test(crimeChangeRow(up || flat))) f.push("crime change must not say safe or unsafe"); if (!crimeChangeRow(up || flat).includes("not in risk")) f.push("crime change must say it is not a change in risk"); }
    // Train reliability: shown from the regulator's station figures; a station with no figure says "No data", never 0
    { const P = window.LHM_RAILPERF, T = window.LHM_BELTTRAINS, d = ALL.district.find(x => x.cb && x.stn && T.st[x.stn[0]] && P.st[x.stn[0]] && P.st[x.stn[0]][0] != null), h = trainsHTML(d, true); if (!h.includes(Math.round(P.st[d.stn[0]][0]) + "%") || !h.includes("% cancelled")) f.push("train reliability should show for " + d.stn[0]);
      const nul = Object.keys(P.st).find(k => P.st[k][0] == null), d2 = nul && ALL.district.find(x => x.cb && x.stn && x.stn[0] === nul && T.st[nul]); if (d2 && !trainsHTML(d2, true).includes("No data")) f.push("a station with no punctuality figure must say No data"); if (Object.values(P.st).some(v => v[0] === 0)) f.push("no station should carry a zero punctuality"); }
    // Aircraft noise: a figure where mapped, "outside the mapped contours" where none, and no row at all where there are too few homes to say
    { const N = window.LHM_AIRNOISE, g = k => ALL.district.find(x => x.key === k); if (!airRow(g("TW3")).includes("% of homes")) f.push("TW3 should show aircraft noise"); if (!airRow(g("BR1")).includes("outside the mapped contours")) f.push("BR1 should read outside the mapped contours"); const nk = N.none.find(k => k.startsWith("d:") && g(k.slice(2))); if (nk && airRow(g(nk.slice(2))) !== "") f.push("too few homes: no aircraft row"); }
    // Yearly travel hours: minutes each way x 2 x office days x weeks. 3 days x 46 weeks = 138 days (the Peterborough test case pattern)
    eq("year hours", yearHours(92, {days: 3, weeks: 46}), 423); eq("year hours 34", yearHours(34, {days: 3, weeks: 46}), 156); if (yearHours(null, {days: 3, weeks: 46}) !== null) f.push("unknown journey must stay unknown");
    // Cost per office day from a typed yearly ticket: £8,584 over 138 days = £62.20 (the Peterborough test case figure)
    eq("per office day", Math.round(8584 / (3 * 46) * 100) / 100, 62.20, 0.001);
    state.dest = "bank"; state.dest2 = "canary"; state.work = {days: 3, weeks: 46, fare: 8584}; state.work2 = {days: 2, weeks: 46, fare: null}; const yh = yearHTML(AREAS.district.find(x => x.key === "SE15"));
    if (!yh.includes("£62.20 per office day")) f.push("typed fare should show £62.20 per office day"); if (!yh.includes("not known")) f.push("a blank fare must read not known"); if (!yh.includes("Who compromises")) f.push("two people should get a who-compromises line");
    state.dest = ""; state.dest2 = "";
    // Monthly total: sum of its parts; an unknown cost is listed as missing and never counted as zero
    const a = AREAS.district.find(x => x.key === "SE15"); Object.assign(state.cost, {sc: null, gr: null, ins: null, mnt: null, other: 0, cards: 1, stay: 7});
    let o = allIn(a); eq("total is sum", o.total, o.housing + o.tax + o.travel + o.energy + o.duty); if (o.missing.length !== 4) f.push("four unknown costs should be listed as missing, got " + o.missing.length);
    eq("duty spread", o.duty, sdlt(o.price) / 84, 0.01); eq("housing is mortgage", o.housing, monthly(o.price), 0.01);
    const base = o.total; Object.assign(state.cost, {sc: 2400, gr: 0, ins: 300, mnt: 1200, other: 50}); o = allIn(a);
    eq("named costs added", o.total - base, 2400 / 12 + 0 + 300 / 12 + 1200 / 12 + 50, 0.01); if (o.missing.length) f.push("nothing should be missing once all four are entered (0 counts as known)");
    state.mode = "rent"; o = allIn(a); if (o.own.length || o.duty) f.push("rent total must not include ownership costs or stamp duty"); eq("rent total", o.total, o.housing + o.tax + o.travel + o.energy + o.other, 0.01);
    // Commute limit is strict: 60 means 60
    state.mode = "buy"; state.dest = "bank"; state.maxMin = 30; state.how = "pt"; state.off = false; render();
    for (const x of AREAS.district) { const t = tripMin(x, "bank"), c = criteria(x).find(c => c.k === "commute"); if (c.ok !== (t != null && t <= 30)) { f.push("strict limit broken at " + x.key + " (" + t + " min)"); break; } }
    return f;
  });
  await b.close(); fails.push(...errs.map(e => "page error: " + e));
  console.log(fails.length ? "FAILED\n" + fails.join("\n") : "All cost checks passed"); process.exit(fails.length ? 1 : 0);
})();
