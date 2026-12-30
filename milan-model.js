// Milan 2030: the rules, the data and where every number comes from.
// Residents, jobs and city borders: City of Milan open data (CC BY). Other sources are named next to each number.
(function (root) {
  const DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  // The 9 official Municipi and 2 special places.
  // residents: city register, 31 Dec 2024. workers: private companies, ASIA 2010 (newest figure per area), of which shop staff.
  // students and travellers a day: estimates from university, station and airport totals. spots: parking places the city gives you (game rule).
  const P = [
    // label, short name, lat, lon, residents, workers, shopStaff, students, travellers, spots
    ['1', 'Duomo', 45.4650, 9.1880, 97930, 208503, 15340, 55000, 90000, 18], ['2', 'Centrale', 45.4970, 9.2130, 162228, 89669, 3833, 0, 320000, 22],
    ['3', 'Città Studi', 45.4800, 9.2370, 144210, 71819, 5435, 48000, 20000, 22], ['4', 'Porta Romana', 45.4490, 9.2370, 164211, 63400, 4363, 0, 30000, 24],
    ['5', 'Bocconi', 45.4320, 9.1920, 126089, 52301, 3301, 15000, 3000, 20], ['6', 'Navigli', 45.4430, 9.1470, 151575, 66569, 4755, 7000, 5000, 22],
    ['7', 'San Siro', 45.4710, 9.1100, 175116, 57724, 5848, 0, 3000, 26], ['8', 'CityLife', 45.4910, 9.1400, 196781, 73842, 4829, 0, 5000, 26],
    ['9', 'Garibaldi', 45.5000, 9.1840, 175025, 82145, 4389, 36764, 68000, 24], ['★', 'Bovisa', 45.5080, 9.1590, 13879, 5124, 242, 18000, 6000, 8],
    ['★', 'Linate', 45.4480, 9.2890, 0, 3000, 300, 0, 30400, 8]];
  const PLACES = P.map((p, id) => ({ id, label: p[0], name: p[1], lat: p[2], lon: p[3], residents: p[4], workers: p[5], staff: p[6], students: p[7], travellers: p[8], spots: p[9] }));
  // Electric cars in Milan: 11,948 in 2025 (3.3% of Italy's 365,091). Politecnico's Smart Mobility Report 2025 expects 3.1 million
  // plug-in cars in Italy in 2030, about 2.1 million of them fully electric. Same share for Milan: about 69,000 at the end of 2030.
  const EV_START = 52000, EV_END = 69000, CITY = 1407044, FLEET = 710000;      // 505 cars per 1,000 people (AMAT 2025)
  const evs = (p, day) => p.residents / CITY * (EV_START + (EV_END - EV_START) * day / 365);

  // price: thousand euro for one charging point, installed (Italian price guides 2026: AC 1.5-5, DC 50 22-35, DC 150-350 45-85).
  // sell: euro for one kWh (typical public prices in Italy, December 2026). real: average power a car really takes (estimate).
  const POWER = {
    7: { ac: 1, price: 3, sell: .66, real: 7 }, 11: { ac: 1, price: 4, sell: .66, real: 10 }, 22: { ac: 1, price: 5, sell: .66, real: 14 },
    50: { price: 35, sell: .71, real: 45 }, 150: { price: 65, sell: .79, real: 110 }, 300: { price: 85, sell: .79, real: 170 }
  };
  // Who charges: energy a driver wants (kWh) and how long the car stays (hours). Averages of public charging in Europe:
  // AC about 13-15 kWh and up to 5 h, at work 20 kWh and 4 h, DC 24 kWh in about half an hour.
  const NEED = { residents: { kwh: 15, stay: 10 }, workers: { kwh: 20, stay: 4.2 }, students: { kwh: 18, stay: 2 }, shoppers: { kwh: 13, stay: 1 }, travellers: { kwh: 24, stay: .25 } };
  const WHO = ['travellers', 'shoppers', 'students', 'workers', 'residents'];
  // Share of drivers who accept a charger of this kind (estimate).
  const WILL = { residents: [1, .45], workers: [1, .4], students: [1, .3], shoppers: [1, 1], travellers: [.1, 1] };
  // energy sold to one driver = power x parking time, never more than the driver wants
  const sold = (w, kw) => Math.min(NEED[w].kwh, POWER[kw].real * (POWER[kw].ac ? NEED[w].stay : w === 'travellers' ? NEED[w].stay * (kw === 300 ? 1 : .8) : NEED[w].stay));
  // Drivers one point can serve in a day of this phase. AC: the car blocks the point while it is parked. DC: charging time and 5 minutes to change.
  const HOURS = { residents: 13, workers: 6.5, students: 6, shoppers: 6, travellers: 5 };
  const rate = (w, kw) => POWER[kw].ac ? HOURS[w] / NEED[w].stay : 5 / (sold(w, kw) / POWER[kw].real + 1 / 12);
  const FILL = {}; const RATE = {}; for (const w of WHO) { FILL[w] = {}; RATE[w] = {}; for (const k in POWER) { FILL[w][k] = sold(w, +k) / NEED[w].kwh; RATE[w][k] = rate(w, +k); } }
  const VALUE = .8;                     // what an installed charger is still worth at the end of the year
  const PHASES = [['Weekdays', 12], ['Nights', 8], ['Weekend', 8]];
  const WEEK = PHASES.reduce((a, p) => a + p[1], 0), GREEN = .55;
  const WHEN = { residents: [.15, 1.5, .7], workers: [1.5, .05, .05], students: [1.5, .02, .1], shoppers: [.6, .1, 1.8], travellers: [1.1, .4, 1.1] };
  const SEASON = [1.03, 1.03, 1, 1, 1, .98, .9, .55, 1, 1.02, 1.03, 1.02];
  // Crises happen on real kinds of events seen in Milan in 2026. Their size is invented, except the strike (car traffic +15% in a study of 5 German cities).
  const EVENTS = [                      // from and to are days of the year, at: place ids
    { id: 'games', from: 36, to: 54, warn: 12, title: 'Big sports event', text: 'Thousands of visitors drive to San Siro and to the arena in Porta Romana.', tip: 'They are in a hurry.', at: [6, 3], add: { travellers: 26, shoppers: 14 } },
    { id: 'heat', from: 166, to: 194, title: 'Heatwave: power cut', text: 'The grid is overloaded. Chargers in San Siro and CityLife are off. Their drivers look around in the areas next door.', tip: 'Your mobile charger has its own battery.', at: [6, 7], off: true, move: [5, 8], part: .4 },
    { id: 'august', from: 213, to: 243, quiet: true, title: 'August', text: 'The city empties for the holidays.', at: [] },
    { id: 'flood', from: 252, to: 272, title: 'The Lambro floods', text: 'Porta Romana is closed to cars. Its drivers go to Città Studi and Bocconi.', tip: '', at: [3], off: true, move: [2, 4], part: .4 },
    { id: 'strike', from: 311, to: 326, title: 'A wave of metro strikes', text: 'Many more people take the car.', tip: 'Offices and stations feel it most.', at: [], all: { workers: 1.3, students: 1.3, travellers: 1.15, shoppers: 1.05 } },
    { id: 'xmas', from: 337, to: 358, title: 'Christmas shopping', text: 'Shops are full, offices are quieter.', tip: 'Duomo is the busiest.', at: [], good: true, all: { shoppers: 1.9, workers: .8, students: .5 } }];
  const START_MONEY = 1000, CUT = .2;
  let SHARE = .08;                      // your company's part of the market: the drivers who come to you

  // charges wanted per day, before the time of day and events
  function base(p, day) {
    const ev = evs(p, day) , part = (EV_START + (EV_END - EV_START) * day / 365) / FLEET;   // share of cars that are electric
    return {
      residents: ev * 4.7 * .39 / 15 * SHARE,          // 10,000 km a year, 0.17 kWh/km; 39% of energy from public chargers (Motus-E)
      workers: p.workers * .35 * part / 6 * SHARE,     // 35% come by car, one charge in 6 days (estimates)
      students: p.students * .1 * part / 6 * SHARE * 2,
      shoppers: p.staff * 20 * .25 * part / 10 * SHARE, // 20 visitors per shop worker, a quarter by car (estimates)
      travellers: p.travellers * (p.name === 'Centrale' ? .5 : 1) * (p.name === 'Linate' ? .4 : .08) * part * .3 * SHARE   // people by car or taxi (estimate)
    };
  }
  function monthOf(day) { let m = 0; day = Math.min(364.99, day); while (day >= DAYS[m]) day -= DAYS[m++]; return [m, Math.floor(day) + 1, day / DAYS[m]]; }

  function create() {
    return { day: 0, phase: 0, money: START_MONEY * (1 - CUT), sites: PLACES.map(() => []), mobile: null, sat: PLACES.map(() => 0), served: 0, wanted: 0,
      need: 0, spread: 0, time: 0, income: 0, spent: 0, lost: 0, months: MONTHS.map(() => ({ invested: 0, earned: 0 })), use: PLACES.map(() => []), busy: PLACES.map(() => 0), earned: PLACES.map(() => 0), month: { income: 0, good: 0, want: 0 }, now: 0, who: PLACES.map(() => null), miss: PLACES.map(() => Object.fromEntries(WHO.map(w => [w, 0]))), slow: PLACES.map(() => 0) };
  }
  const costOf = g => POWER[g.kw].price * g.n;
  const free = (s, id) => PLACES[id].spots - s.sites[id].reduce((a, g) => a + g.n, 0);   // parking places left
  const now = s => s.months[s.live ? monthOf(s.day)[0] : 0];
  function build(s, id, g) {
    const c = costOf(g); if (c > s.money + 1e-9 || g.n > free(s, id)) return false;
    const opens = s.live ? s.day + 30 : 0; s.money -= c; s.spent += c; now(s).invested += c;
    const same = s.sites[id].find(x => x.kw === g.kw && Math.abs(x.opens - opens) < 3);
    if (same) same.n += g.n; else s.sites[id].push({ ...g, opens, earned: 0, busy: 0 });
    return true;
  }
  const share = (s, g) => !s.live ? 1 : g.opens > s.day ? .9 : .5;     // how much of the price comes back
  function refund(s, g) { return costOf(g) * share(s, g); }
  function remove(s, id, k) {
    const g = s.sites[id][k], r = refund(s, g); s.money += r;
    if (s.live) s.lost += costOf(g) - r; else { s.spent -= r; now(s).invested -= r; }
    s.sites[id].splice(k, 1); return r;
  }
  const active = (s, e) => s.day >= e.from && s.day < e.to;

  function wants(s, phase) {
    const season = SEASON[monthOf(s.day)[0]], out = PLACES.map(p => { const b = base(p, s.day), o = {}; for (const w of WHO) { const k = w === 'students' && monthOf(s.day)[0] === 7 ? .1 : w === 'travellers' ? .5 + .5 * season : season; o[w] = b[w] * WHEN[w][phase] * k; } return o; });
    for (const e of EVENTS) if (active(s, e)) {
      if (e.add) for (const i of e.at) for (const w in e.add) out[i][w] += e.add[w] * WHEN[w][phase];
      if (e.all) for (const o of out) for (const w in e.all) o[w] *= e.all[w];
      if (e.move) for (const i of e.at) { for (const w of WHO) for (const k of e.move) out[k][w] += out[i][w] * e.part / 2 * (e.id === 'flood' ? 2 : 1); if (e.id === 'flood') for (const w of WHO) out[i][w] = 0; }
    }
    return out;
  }
  function groups(s, id) {
    const off = EVENTS.some(e => e.off && active(s, e) && e.at.includes(id));
    const g = off ? [] : s.sites[id].filter(x => x.opens <= s.day).map(x => ({ kw: x.kw, left: x.n, n: x.n, euro: 0, ref: x }));
    if (s.mobile === id) g.push({ kw: 150, left: 2, n: 2, euro: 0, mobile: 1 });
    return g;
  }
  function serve(want, gs) {
    let good = 0, total = 0, euro = 0; const who = {}, slow = {};
    for (const w of WHO) {
      let left = want[w]; total += left; who[w] = 0; slow[w] = 0;
      const ac = left * WILL[w][0], dc = left * WILL[w][1]; let acUsed = 0, dcUsed = 0;
      // people who park for long take a slow charger if there is one; the others take the fastest
      const long = w === 'residents' || w === 'workers' || w === 'students';
      for (const g of [...gs].sort((a, b) => long && !!POWER[a.kw].ac !== !!POWER[b.kw].ac ? (POWER[a.kw].ac ? -1 : 1) : FILL[w][b.kw] - FILL[w][a.kw] || a.kw - b.kw)) {
        const isAc = POWER[g.kw].ac, q = Math.max(0, Math.min(left, g.left * RATE[w][g.kw], isAc ? ac - acUsed : dc - dcUsed));
        g.left -= q / RATE[w][g.kw]; left -= q; isAc ? acUsed += q : dcUsed += q;
        const f = FILL[w][g.kw], e = q * f * NEED[w].kwh * POWER[g.kw].sell; good += q * f; who[w] += q * f; slow[w] += q * (1 - f); euro += e; g.euro += e;
      }
    }
    return { good, total, euro, who, slow };
  }
  // How one place does over a whole week: weekdays, nights and weekend together, so its colour stays calm.
  function week(s, want, id) {
    let good = 0, total = 0, euro = 0; const who = Object.fromEntries(WHO.map(w => [w, [0, 0, 0]])), acc = new Map();
    PHASES.forEach(([, len], ph) => {
      const gs = groups(s, id), r = serve(want[ph][id], gs), k = len / WEEK;
      for (const g of gs) { const f = 1 - g.left / g.n; let a = acc.get(g.ref); if (!a) acc.set(g.ref, a = [0, 0, 0]); a[0] += g.euro * k; a[1] += f * k; if (ph === s.phase) a[2] = f; }
      good += r.good * k; total += r.total * k; euro += r.euro * k;
      for (const w of WHO) { who[w][0] += r.who[w] * k; who[w][1] += want[ph][id][w] * k; who[w][2] += r.slow[w] * k; }
    });
    return { good, total, euro, who, acc };
  }
  // move the city forward by dt days
  function tick(s, dt) {
    const want = PHASES.map((_, ph) => wants(s, ph)); let good = 0, total = 0, euro = 0, even = 0;
    PLACES.forEach((p, i) => {
      const r = week(s, want, i), q = r.total > .01 ? r.good / r.total : s.sat[i];
      s.sat[i] += (q - s.sat[i]) * Math.min(1, dt / 2.5); s.who[i] = r.who; s.earned[i] += r.euro * dt / 1000;
      { let n = 0, f = 0; for (const g of s.sites[i]) { const a = r.acc.get(g); g.now = a ? a[2] : 0; g.busy += ((a ? a[1] : 0) - g.busy) * Math.min(1, dt / 4); if (a) g.earned += a[0] * dt / 1000; if (g.opens <= s.day) { n += g.n; f += g.busy * g.n; } } s.busy[i] = n ? f / n : 0; } for (const w of WHO) s.miss[i][w] += (r.who[w][1] - r.who[w][0]) * dt;
      good += r.good; total += r.total; euro += r.euro; even += Math.min(1, s.sat[i] / GREEN) / PLACES.length;
    });
    const k = euro * dt / 1000;
    s.money += k; s.income += k; s.month.income += k; s.months[monthOf(s.day)[0]].earned += k; s.month.good += good * dt; s.month.want += total * dt;
    s.served += good * dt; s.wanted += total * dt; s.spread += even * dt; s.time += dt; s.now += (good / Math.max(1, total) - s.now) * Math.min(1, dt / 2.5);
    s.day += dt;
  }
  const START = START_MONEY * (1 - CUT);
  const worth = s => s.money + VALUE * s.sites.reduce((a, l) => a + l.reduce((b, g) => b + costOf(g), 0), 0);
  const profit = s => worth(s) - START;
  const score = s => ({ profit: profit(s), served: s.wanted ? s.served / s.wanted : 0, back: s.spent ? profit(s) / s.spent : 0 });   // the winner has the highest profit
  // borders of the 9 Municipi (lon, lat), City of Milan open data ds379, simplified
  const GEO = {
    0: [9.1944,45.4795,9.1875,45.48,9.1822,45.4821,9.1726,45.4811,9.1649,45.4759,9.1617,45.4701,9.165,45.4676,9.1634,45.4613,9.1773,45.4529,9.2026,45.452,9.2077,45.4605,9.2064,45.474],
    1: [9.2239,45.5236,9.2192,45.5198,9.2065,45.5022,9.1989,45.5034,9.1914,45.4901,9.1993,45.4863,9.1975,45.481,9.1944,45.4795,9.2009,45.4765,9.2124,45.4879,9.2148,45.486,9.2179,45.4862,9.2262,45.4914,9.2315,45.4928,9.2561,45.5115,9.2682,45.5124,9.2685,45.5156,9.2621,45.5154,9.261,45.5198,9.2566,45.5179,9.2554,45.5204,9.2346,45.5175,9.2309,45.5232],
    2: [9.2687,45.5103,9.267,45.5124,9.2561,45.5115,9.2315,45.4928,9.2262,45.4914,9.2179,45.4862,9.2148,45.486,9.2124,45.4879,9.2009,45.4765,9.2064,45.474,9.207,45.4679,9.2324,45.4681,9.2427,45.4683,9.2554,45.4675,9.2672,45.4696,9.2663,45.4719,9.2602,45.4724,9.2604,45.4766,9.2646,45.4793,9.2649,45.4842,9.2591,45.4843,9.2584,45.489,9.2612,45.4904,9.262,45.495,9.2602,45.5002,9.2611,45.5045,9.2775,45.5034,9.278,45.5052,9.2716,45.5068],
    3: [9.2676,45.472,9.2672,45.4696,9.2554,45.4675,9.2427,45.4683,9.2324,45.4681,9.207,45.4679,9.2077,45.4605,9.2026,45.452,9.2127,45.4458,9.2131,45.4418,9.2192,45.4344,9.2404,45.4195,9.2456,45.423,9.2541,45.4236,9.2518,45.4256,9.2665,45.435,9.2668,45.4401,9.2674,45.4497,9.2637,45.4552,9.2645,45.4575,9.2694,45.4582,9.2728,45.4607,9.2713,45.4665,9.2726,45.4708],
    4: [9.1896,45.452,9.1787,45.4532,9.1759,45.4429,9.1727,45.443,9.1694,45.4344,9.1629,45.4287,9.1527,45.4152,9.1546,45.4161,9.1591,45.408,9.1559,45.4015,9.1644,45.4035,9.1666,45.4005,9.1708,45.4028,9.1736,45.4007,9.1729,45.3946,9.1811,45.3926,9.1857,45.3899,9.1905,45.3928,9.1927,45.3867,9.197,45.3877,9.2018,45.3916,9.1997,45.3947,9.2034,45.3975,9.2092,45.393,9.2096,45.3969,9.2188,45.3975,9.2165,45.4016,9.218,45.4072,9.223,45.4096,9.2265,45.4073,9.2435,45.41,9.2507,45.4145,9.2346,45.4226,9.2192,45.4344,9.2131,45.4418,9.2117,45.4464,9.2019,45.4524],
    5: [9.1398,45.4609,9.135,45.4622,9.1288,45.4611,9.1253,45.4602,9.1262,45.4586,9.0987,45.4516,9.1001,45.4486,9.1035,45.447,9.1066,45.4504,9.1104,45.4506,9.1135,45.4433,9.1152,45.4438,9.1207,45.4375,9.1282,45.426,9.132,45.4236,9.1302,45.4172,9.1333,45.4142,9.1448,45.4184,9.1482,45.4139,9.1527,45.4152,9.1629,45.4287,9.1694,45.4344,9.1727,45.443,9.1759,45.4429,9.1789,45.4524,9.1727,45.4563,9.1658,45.4595,9.1572,45.4566,9.1548,45.4589],
    6: [9.0731,45.506,9.0659,45.5052,9.0619,45.5023,9.0567,45.5054,9.0537,45.5038,9.0566,45.4977,9.0637,45.4928,9.0615,45.489,9.0668,45.4886,9.0657,45.4831,9.0753,45.4775,9.0747,45.4743,9.0778,45.4721,9.0729,45.4703,9.0756,45.4635,9.0725,45.4571,9.0665,45.4638,9.0537,45.4613,9.0447,45.4661,9.0429,45.4637,9.0495,45.4547,9.0497,45.4516,9.0406,45.4475,9.0541,45.4449,9.0542,45.4398,9.061,45.4344,9.0728,45.4338,9.0793,45.4385,9.0754,45.4425,9.0785,45.4441,9.0779,45.4524,9.0876,45.4534,9.0932,45.4524,9.1011,45.4469,9.0987,45.4516,9.1262,45.4586,9.1253,45.4602,9.135,45.4622,9.1548,45.4589,9.1572,45.4566,9.1658,45.4595,9.1634,45.4613,9.165,45.4676,9.1577,45.4686,9.1395,45.4823,9.1246,45.486,9.1181,45.4849,9.1182,45.4879,9.1126,45.4909,9.0945,45.4865,9.0775,45.4984],
    7: [9.0993,45.5313,9.0933,45.5294,9.0928,45.5264,9.0964,45.524,9.0927,45.5204,9.0989,45.5065,9.0916,45.5071,9.0901,45.4989,9.0836,45.4974,9.079,45.4966,9.0945,45.4865,9.1126,45.4909,9.1182,45.4879,9.1181,45.4849,9.1246,45.486,9.1395,45.4823,9.1577,45.4686,9.1643,45.4681,9.1617,45.4701,9.1653,45.4764,9.1726,45.4811,9.1818,45.482,9.1823,45.4868,9.1778,45.4897,9.1704,45.4914,9.1484,45.5037,9.1482,45.5078,9.1533,45.5101,9.1429,45.5221,9.1348,45.5209,9.1358,45.5243,9.1287,45.525,9.1238,45.5206,9.1129,45.5208,9.109,45.5241,9.1029,45.521,9.1009,45.5259],
    8: [9.1757,45.5356,9.1656,45.5358,9.1585,45.5335,9.1557,45.5288,9.1564,45.5264,9.1526,45.5257,9.151,45.523,9.1539,45.5186,9.1483,45.5186,9.1485,45.5219,9.1431,45.5218,9.1533,45.5101,9.1482,45.5078,9.1484,45.5037,9.1704,45.4914,9.1791,45.4891,9.1823,45.4868,9.1818,45.482,9.1876,45.48,9.1944,45.4795,9.1975,45.481,9.1993,45.4863,9.1914,45.4901,9.1989,45.5034,9.2065,45.5022,9.2226,45.5236,9.2198,45.5268,9.2167,45.5295,9.2061,45.5279,9.2012,45.5299,9.189,45.5271,9.183,45.5343]
  };
  const api = { NEED, FILL, RATE, VALUE, START, worth, profit, share, free, evs, DAYS, MONTHS, PLACES, POWER, PHASES, WHO, EVENTS, START_MONEY, CUT, GEO, create, build, remove, refund, costOf, active, wants, tick, score, monthOf, groups, serve, base, GREEN, week, set: o => { if (o.share) SHARE = o.share; } };
  if (typeof module !== 'undefined') module.exports = api; else root.Milan = api;
})(this);
