// Milan 2030: the rules, the data and where every number comes from.
// rules.py is the same model in Python: the server uses it to check every result. Change both together.
// Residents, jobs and city borders: City of Milan open data (CC BY). Other sources are named next to each number.
(function (root) {
  const DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  const TICKS = 720, PLAN = 180;        // one tick is one second: 12 months of one minute, after 3 minutes of planning
  // residents: city register, 31 Dec 2024. workers: private companies, ASIA 2010 (newest figure per area), staff: shop workers among them.
  // students and travellers a day: estimates from university, station and airport totals.
  const P = [
    ['Duomo', 45.4650, 9.1880, 97930, 208503, 15340, 55000, 90000, 'Municipio 1'], ['Centrale', 45.4970, 9.2130, 162228, 89669, 3833, 0, 320000, 'Municipio 2'],
    ['Città Studi', 45.4800, 9.2370, 144210, 71819, 5435, 48000, 20000, 'Municipio 3'], ['Porta Romana', 45.4490, 9.2370, 164211, 63400, 4363, 0, 30000, 'Municipio 4'],
    ['Bocconi', 45.4320, 9.1920, 126089, 52301, 3301, 15000, 3000, 'Municipio 5'], ['Navigli', 45.4430, 9.1470, 151575, 66569, 4755, 7000, 5000, 'Municipio 6'],
    ['San Siro', 45.4710, 9.1100, 175116, 57724, 5848, 0, 3000, 'Municipio 7'], ['CityLife', 45.4910, 9.1400, 196781, 73842, 4829, 0, 5000, 'Municipio 8'],
    ['Garibaldi', 45.5000, 9.1840, 175025, 82145, 4389, 36764, 68000, 'Municipio 9'], ['Bovisa', 45.5080, 9.1590, 13879, 5124, 242, 18000, 6000, 'Campus, inside Municipio 9'],
    ['Linate', 45.4480, 9.2890, 0, 3000, 300, 0, 30400, 'Airport, outside the city']];
  const PLACES = P.map((p, id) => ({ id, name: p[0], lat: p[1], lon: p[2], residents: p[3], workers: p[4], staff: p[5], students: p[6], travellers: p[7], kind: p[8] }));
  // Electric cars in Milan: 11,948 in 2025 (3.3% of Italy's 365,091). Politecnico's Smart Mobility Report 2025 expects 3.1 million
  // plug-in cars in Italy in 2030, about 2.1 million of them fully electric. Same share for Milan: about 69,000 at the end of 2030.
  const EV_START = 52000, EV_END = 69000, CITY = 1407044, FLEET = 710000;      // 505 cars per 1,000 people (AMAT 2025)
  const cars = m => EV_START + (EV_END - EV_START) * (m + .5) / 12;

  // price: thousand euro, one charger installed. AC: ICCT Italy 2022 (6.7 on average, split by grid cost). DC: between ICCT and the 2026 price guides,
  // close to the maximum costs that the Italian state accepts for subsidies.
  // sell: euro for one kWh (typical public prices in Italy, December 2026). real: average power a car really takes, kW (estimate).
  const KW = [7, 11, 22, 50, 150, 300], AC = 3;                                // the first three are AC
  const PRICE = [6, 7, 8, 40, 80, 120], SELL = [.66, .66, .66, .71, .79, .79], REAL = [7, 10, 14, 45, 110, 170];
  const VALUE = .8;                     // what an installed charger is still worth at the end of the year
  const BACK = .5;                      // what you get back for a charger you remove during the year
  const MOBILE = 2;                     // the mobile charger: two DC 150 points with their own battery

  // Drivers. kwh: energy they want. stay: hours parked. Averages of public charging in Europe, rounded.
  // hours: how long in a day such drivers come. ac, dc: share who accept this kind of charger (estimate).
  const WHO = ['travellers', 'shoppers', 'students', 'workers', 'residents'];
  const D = {
    travellers: { kwh: 24, stay: .25, hours: 5, ac: .1, dc: 1, long: 0, when: [1.1, .4, 1.1] }, shoppers: { kwh: 13, stay: 1, hours: 6, ac: 1, dc: 1, long: 0, when: [.6, .1, 1.8] },
    students: { kwh: 18, stay: 2, hours: 6, ac: 1, dc: .3, long: 1, when: [1.5, .02, .1] }, workers: { kwh: 20, stay: 4.2, hours: 6.5, ac: 1, dc: .4, long: 1, when: [1.5, .05, .05] },
    residents: { kwh: 15, stay: 10, hours: 13, ac: 1, dc: .45, long: 1, when: [.15, 1.5, .7] } };
  const PHASES = [['Weekdays', 12], ['Nights', 8], ['Weekend', 8]], WEEK = 28, GREEN = .55;
  // energy sold to one driver = power x parking time, never more than the driver wants
  const sold = (w, k) => Math.min(D[w].kwh, REAL[k] * D[w].stay * (w === 'travellers' && (k === 3 || k === 4) ? .8 : 1));
  const FILL = {}, RATE = {}, ORDER = {};
  for (const w of WHO) {
    FILL[w] = KW.map((_, k) => sold(w, k) / D[w].kwh);
    // drivers one point can serve in a day. AC: the car blocks the point while parked. DC: charging time and 5 minutes to change.
    RATE[w] = KW.map((_, k) => k < AC ? D[w].hours / D[w].stay : 5 / (sold(w, k) / REAL[k] + 1 / 12));
    // people who park for long take AC first, the others take the fastest
    ORDER[w] = [0, 1, 2, 3, 4, 5].sort((a, b) => D[w].long && (a < AC) !== (b < AC) ? (a < AC ? -1 : 1) : FILL[w][b] - FILL[w][a] || a - b);
  }
  const SEASON = [1.03, 1.03, 1, 1, 1, .98, .9, .55, 1, 1.02, 1.03, 1.02];
  const SHARE = .08;                    // your company's part of the market
  const START_MONEY = 4000, CUT = .2;   // about what the cheapest plan needs to serve all of Milan in January, then a cut

  // Default crises, used only for tests. In a real game the server sends its own dates and places.
  const EVENTS = [
    { id: 'games', from: 36, to: 54, warn: 12, at: [6, 3], add: { travellers: 26, shoppers: 14 } },
    { id: 'heat', from: 166, to: 194, at: [6, 7], off: 1, move: [5, 8], part: .2 },
    { id: 'august', from: 213, to: 243, at: [] },
    { id: 'flood', from: 252, to: 272, at: [3], off: 1, empty: 1, move: [2, 4], part: .4 },
    { id: 'strike', from: 311, to: 326, at: [], all: { workers: 1.3, students: 1.3, travellers: 1.15, shoppers: 1.05 } },
    { id: 'xmas', from: 337, to: 358, at: [], all: { shoppers: 1.9, workers: .8, students: .5 } }];

  function monthOf(day) { let m = 0; day = Math.min(364.99, day); while (day >= DAYS[m]) day -= DAYS[m++]; return [m, Math.floor(day) + 1]; }
  const dayOf = tick => tick * 365 / TICKS;

  // charges wanted per day in a normal month, before the time of day and events
  function base(p, m) {
    const ev = cars(m), part = ev / FLEET;           // share of cars that are electric
    return {
      travellers: p.travellers * (p.id === 1 ? .5 : 1) * (p.id === 10 ? .4 : .08) * part * .3 * SHARE,   // people by car or taxi (estimate)
      shoppers: p.staff * 20 * .25 * part / 10 * SHARE,   // 20 visitors per shop worker, a quarter by car (estimates)
      students: p.students * .1 * part / 6 * SHARE * 2,
      workers: p.workers * .35 * part / 6 * SHARE,        // 35% come by car, one charge in 6 days (estimates)
      residents: p.residents / CITY * ev * 4.7 * .39 / 15 * SHARE   // 10,000 km a year, 0.17 kWh/km; 39% of energy from public chargers (Motus-E)
    };
  }

  function create(events) {
    return { tick: 0, live: false, money: START_MONEY * (1 - CUT), n: PLACES.map(() => [0, 0, 0, 0, 0, 0]), mobile: -1, events: events || EVENTS,
      invested: 0, income: 0, good: 0, want: 0, months: MONTHS.map(() => ({ invested: 0, earned: 0, good: 0, want: 0 })),
      earned: PLACES.map(() => 0), miss: PLACES.map(() => Object.fromEntries(WHO.map(w => [w, 0]))), now: PLACES.map(() => null), key: PLACES.map(() => ''), want3: null, wkey: '' };
  }
  const START = START_MONEY * (1 - CUT);
  // change the number of chargers of one kind. Returns false if it is not possible.
  function change(s, i, k, d) {
    if (!d) return false;
    const m = s.live ? monthOf(dayOf(s.tick))[0] : -1;
    if (d > 0) { const c = PRICE[k] * d; if (c > s.money + 1e-6) return false; s.money -= c; s.invested += c; if (m >= 0) s.months[m].invested += c; }
    else { if (s.n[i][k] + d < 0) return false; const c = PRICE[k] * -d * (s.live ? BACK : 1); s.money += c; s.invested -= c; if (m >= 0) s.months[m].invested -= c; }
    s.n[i][k] += d; return true;
  }
  // an action is [tick, area, kind, number]; kind 6 moves the mobile charger
  function act(s, a) { if (a[2] === 6) { s.mobile = a[1]; return true; } return change(s, a[1], a[2], a[3]); }

  const activeAt = (e, day) => day >= e.from && day < e.to;
  const active = (s, e) => activeAt(e, dayOf(s.tick));
  // what every area wants in each part of the week; it changes only with the month and the events
  function wants(m, events) {
    return PHASES.map((_, ph) => {
      const out = PLACES.map(p => { const b = base(p, m), o = {}; for (const w of WHO) o[w] = b[w] * D[w].when[ph] * (w === 'students' && m === 7 ? .1 : w === 'travellers' ? .5 + .5 * SEASON[m] : SEASON[m]); return o; });
      for (const e of events) {
        if (e.add) for (const i of e.at) for (const w of WHO) out[i][w] += (e.add[w] || 0) * D[w].when[ph];
        if (e.all) for (const o of out) for (const w of WHO) o[w] *= e.all[w] || 1;
        if (e.move) for (const i of e.at) { for (const w of WHO) for (const k of e.move) out[k][w] += out[i][w] * e.part; if (e.empty) for (const w of WHO) out[i][w] = 0; }
        if (e.mul) for (const i of e.at) for (const w of WHO) out[i][w] *= e.mul[w] ?? 1;
      }
      return out;
    });
  }
  // how one area does in a normal week of this moment
  function serve(want3, i, n, mobile, off) {
    const r = { good: 0, want: 0, euro: 0, who: {}, use: PHASES.map(() => [0, 0, 0, 0, 0, 0]) }; for (const w of WHO) r.who[w] = [0, 0, 0];
    for (let ph = 0; ph < 3; ph++) {
      const len = PHASES[ph][1] / WEEK, have = n.map((x, k) => (off ? 0 : x) + (mobile && k === 4 ? MOBILE : 0)), left = have.slice();
      for (const w of WHO) {
        const want = want3[ph][i][w]; let rest = want, ac = want * D[w].ac, dc = want * D[w].dc;
        for (const k of ORDER[w]) {
          if (left[k] <= 0) continue;
          const q = Math.max(0, Math.min(rest, left[k] * RATE[w][k], k < AC ? ac : dc)); if (q <= 0) continue;
          left[k] -= q / RATE[w][k]; rest -= q; if (k < AC) ac -= q; else dc -= q;
          const f = FILL[w][k]; r.good += q * f * len; r.who[w][0] += q * f * len; r.who[w][2] += q * (1 - f) * len; r.euro += q * f * D[w].kwh * SELL[k] * len;
        }
        r.want += want * len; r.who[w][1] += want * len;
      }
      for (let k = 0; k < 6; k++) r.use[ph][k] = have[k] ? 1 - left[k] / have[k] : 0;
    }
    return r;
  }
  function look(s) {                    // refresh the areas where something changed
    const day = dayOf(s.tick), m = monthOf(day)[0], on = s.events.filter(e => activeAt(e, day)), wk = m + '|' + on.map(e => e.id).join();
    if (wk !== s.wkey) { s.wkey = wk; s.want3 = wants(m, on); }
    for (let i = 0; i < PLACES.length; i++) {
      const key = wk + '|' + s.n[i].join() + '|' + (s.mobile === i);
      if (key !== s.key[i]) { s.key[i] = key; s.now[i] = serve(s.want3, i, s.n[i], s.mobile === i, on.some(e => e.off && e.at.includes(i))); }
    }
    return m;
  }
  function step(s) {                    // one second of the year
    const m = look(s), dt = 365 / TICKS, M = s.months[m]; let euro = 0, good = 0, want = 0;
    for (let i = 0; i < PLACES.length; i++) { const r = s.now[i], e = r.euro * dt / 1000; euro += e; good += r.good * dt; want += r.want * dt; s.earned[i] += e; for (const w of WHO) s.miss[i][w] += (r.who[w][1] - r.who[w][0]) * dt; }
    s.money += euro; s.income += euro; M.earned += euro; s.good += good; s.want += want; M.good += good; M.want += want; s.tick++;
  }
  function worth(s) { let v = s.money; for (const l of s.n) for (let k = 0; k < 6; k++) v += VALUE * PRICE[k] * l[k]; return v; }
  const profit = s => worth(s) - START;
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
  const api = { DAYS, MONTHS, TICKS, PLAN, PLACES, KW, AC, PRICE, SELL, REAL, VALUE, BACK, START, START_MONEY, CUT, WHO, D, PHASES, GREEN, FILL, RATE, EVENTS, SHARE, GEO,
    cars, monthOf, dayOf, base, create, change, act, active, wants, serve, look, step, worth, profit };
  if (typeof module !== 'undefined') module.exports = api; else root.Milan = api;
})(this);
