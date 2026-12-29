// Milan 2030: the rules. Places are real, every number is invented.
(function (root) {
  const DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31];
  const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];
  // name, lat, lon, kind, people (thousand), electric cars, % homes with private parking, workers, shoppers, travellers (thousand a day)
  const P = [
    ['Centrale', 45.4860, 9.2040, 'hub', 14, 900, 25, 22, 10, 95], ['Cadorna', 45.4680, 9.1750, 'hub', 9, 800, 30, 18, 9, 48],
    ['Rogoredo', 45.4340, 9.2400, 'hub', 13, 700, 45, 9, 4, 40], ['Linate', 45.4490, 9.2780, 'airport', 2, 120, 80, 8, 2, 30],
    ['Porta Nuova', 45.4815, 9.1890, 'office', 8, 950, 60, 45, 16, 12], ['CityLife', 45.4780, 9.1560, 'office', 11, 1300, 75, 26, 22, 3],
    ['Bicocca', 45.5180, 9.2120, 'office', 18, 900, 50, 30, 14, 5], ['Duomo', 45.4640, 9.1910, 'shop', 7, 600, 20, 38, 85, 20],
    ['Buenos Aires', 45.4785, 9.2110, 'shop', 24, 1300, 18, 16, 48, 6], ['Portello', 45.4880, 9.1470, 'shop', 15, 1000, 60, 9, 34, 2],
    ['Bovisa', 45.5050, 9.1600, 'campus', 20, 850, 35, 21, 4, 7], ['Città Studi', 45.4775, 9.2300, 'campus', 32, 1500, 22, 27, 8, 5],
    ['Isola', 45.4900, 9.1860, 'home', 21, 1250, 20, 8, 9, 3], ['Navigli', 45.4510, 9.1740, 'home', 26, 1350, 15, 8, 20, 4],
    ['Porta Romana', 45.4510, 9.2040, 'home', 30, 1700, 25, 15, 9, 6], ['Lambrate', 45.4840, 9.2430, 'home', 22, 1000, 35, 8, 5, 14],
    ['San Siro', 45.4780, 9.1240, 'home', 34, 1500, 40, 5, 6, 6], ['Barona', 45.4350, 9.1550, 'home', 29, 1050, 45, 6, 5, 2],
    ['NoLo', 45.4960, 9.2200, 'home', 27, 1100, 18, 6, 7, 3], ['Giambellino', 45.4490, 9.1390, 'home', 31, 1150, 35, 6, 6, 2]];
  const PLACES = P.map((p, id) => ({ id, name: p[0], lat: p[1], lon: p[2], kind: p[3], people: p[4], cars: p[5], parking: p[6], workers: p[7], shoppers: p[8], travellers: p[9] }));

  // price: thousand euro for one socket. sell: euro for one kWh, close to typical public prices in Italy in December 2026.
  const POWER = {
    7: { ac: 1, price: 6, sell: .66 }, 11: { ac: 1, price: 8, sell: .66 }, 22: { ac: 1, price: 13, sell: .66 },
    50: { price: 55, sell: .71 }, 150: { price: 120, sell: .79 }, 300: { price: 210, sell: .79 }
  };
  const KWH = 25;                       // energy in one charge
  const VALUE = .8;                     // what an installed charger is still worth at the end of the year
  // How many drivers one socket can serve in a day. A car parked all night blocks the socket, whatever its power.
  const RATE = {
    residents: { 7: 1.3, 11: 1.35, 22: 1.4, 50: 5, 150: 9, 300: 11 }, workers: { 7: 1.3, 11: 1.6, 22: 1.8, 50: 5, 150: 9, 300: 11 },
    shoppers: { 7: 3, 11: 3.5, 22: 5, 50: 10, 150: 15, 300: 17 }, travellers: { 7: 2, 11: 2.5, 22: 4, 50: 11, 150: 25, 300: 36 }
  };
  const SOCKET = { 'Type 2': { share: 1, extra: 1 }, CCS2: { share: .9, extra: 1 }, CHAdeMO: { share: .1, extra: 1 }, Both: { share: 1, extra: 1.12 } };
  const PHASES = [['Weekdays', 12], ['Nights', 8], ['Weekend', 8]];
  const WEEK = PHASES.reduce((a, p) => a + p[1], 0), GREEN = .55;
  const WHO = ['travellers', 'shoppers', 'workers', 'residents'];
  const WHEN = { residents: [.15, 1.5, .7], workers: [1.5, .05, .05], shoppers: [.6, .1, 1.8], travellers: [1.1, .4, 1.1] };
  const FIT = {
    residents: { 7: 1, 11: 1, 22: .95, 50: .55, 150: .45, 300: .4 }, workers: { 7: 1, 11: 1, 22: 1, 50: .6, 150: .45, 300: .4 },
    shoppers: { 7: .3, 11: .45, 22: .9, 50: 1, 150: .9, 300: .85 }, travellers: { 7: .03, 11: .06, 22: .2, 50: .7, 150: 1, 300: 1 }
  };
  const SEASON = [1.08, 1.05, 1, .97, .96, .98, .9, .48, 1, 1.02, 1.06, 1.14];
  const EVENTS = [                      // from and to are days of the year
    { id: 'games', from: 36, to: 54, warn: 12, title: 'Big sports event', text: 'Thousands of visitors are driving to San Siro and Rogoredo.', tip: 'Travellers are in a hurry.', at: [16, 2], boost: { travellers: 5, shoppers: 2 } },
    { id: 'heat', from: 166, to: 194, title: 'Heatwave: power cut', text: 'The grid is overloaded. Chargers in San Siro, CityLife, Portello and Giambellino are off.', tip: 'Your mobile charger has its own battery.', at: [16, 5, 9, 19], off: true },
    { id: 'august', from: 213, to: 243, quiet: true, title: 'August', text: 'The city empties for the holidays.', at: [] },
    { id: 'flood', from: 252, to: 272, title: 'The Lambro floods', text: 'Lambrate and Linate are closed to cars. Their drivers look for a charger in Città Studi and Rogoredo.', tip: '', at: [15, 3], off: true, move: [11, 2] },
    { id: 'strike', from: 311, to: 326, title: 'Metro strike', text: 'No metro. Many more people take the car to work.', tip: 'Offices and stations feel it most.', at: [], all: { workers: 1.7, travellers: 1.3 } }];
  const START_MONEY = 2500, CUT = .2;
  const BEST_GAIN = 1.1;
  let SCALE = .26, MIX = { residents: .08, workers: 1.1, shoppers: 1.5, travellers: 2 };

  function rng(seed) { let s = seed; return () => (s = (s * 16807) % 2147483647) / 2147483647; }
  const local = (() => { const r = rng(2030); return PLACES.map(() => Object.fromEntries(WHO.map(w => [w, .78 + r() * .5]))); })();

  // charges wanted per day, before the time of day and events
  function base(p, day) {
    const grow = .85 + .4 * day / 365, l = local[p.id];
    return { residents: p.cars * (1 - p.parking / 100) * SCALE * MIX.residents * grow * l.residents, workers: p.workers * SCALE * MIX.workers * grow * l.workers,
      shoppers: p.shoppers * SCALE * MIX.shoppers * grow * l.shoppers, travellers: p.travellers * SCALE * MIX.travellers * grow * l.travellers };
  }
  function monthOf(day) { let m = 0; day = Math.min(364.99, day); while (day >= DAYS[m]) day -= DAYS[m++]; return [m, Math.floor(day) + 1, day / DAYS[m]]; }

  function create() {
    return { day: 0, phase: 0, money: START_MONEY * (1 - CUT), sites: PLACES.map(() => []), mobile: null, sat: PLACES.map(() => 0), served: 0, wanted: 0,
      need: 0, spread: 0, time: 0, income: 0, spent: 0, lost: 0, months: MONTHS.map(() => ({ invested: 0, earned: 0 })), use: PLACES.map(() => []), busy: PLACES.map(() => 0), earned: PLACES.map(() => 0), month: { income: 0, good: 0, want: 0 }, now: 0, who: PLACES.map(() => null), miss: PLACES.map(() => ({ travellers: 0, shoppers: 0, workers: 0, residents: 0 })) };
  }
  const costOf = g => POWER[g.kw].price * SOCKET[g.socket].extra * g.n;
  const now = s => s.months[s.live ? monthOf(s.day)[0] : 0];
  function build(s, id, g) {
    const c = costOf(g); if (c > s.money + 1e-9) return false;
    const opens = s.live ? s.day + 30 : 0; s.money -= c; s.spent += c; now(s).invested += c;
    const same = s.sites[id].find(x => x.kw === g.kw && x.socket === g.socket && Math.abs(x.opens - opens) < 3);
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
    const season = SEASON[monthOf(s.day)[0]], out = PLACES.map(p => { const b = base(p, s.day), o = {}; for (const w of WHO) o[w] = b[w] * WHEN[w][phase] * (w === 'travellers' ? .5 + .5 * season : season); return o; });
    for (const e of EVENTS) if (active(s, e)) {
      if (e.boost) for (const i of e.at) for (const w in e.boost) out[i][w] *= e.boost[w];
      if (e.all) for (const o of out) for (const w in e.all) o[w] *= e.all[w];
      if (e.move) e.at.forEach((i, k) => { for (const w of WHO) { out[e.move[k]][w] += out[i][w] * .7; out[i][w] = 0; } });
    }
    return out;
  }
  function groups(s, id) {
    const off = EVENTS.some(e => e.off && active(s, e) && e.at.includes(id));
    const g = off ? [] : s.sites[id].filter(x => x.opens <= s.day).map(x => ({ kw: x.kw, share: SOCKET[x.socket].share, left: x.n, n: x.n, euro: 0, ref: x }));
    if (s.mobile === id) g.push({ kw: 150, share: 1, left: 4, n: 4, euro: 0, mobile: 1 });
    return g;
  }
  function serve(want, gs) {
    let good = 0, total = 0, euro = 0; const who = {};
    for (const w of WHO) {
      let left = want[w]; total += left; who[w] = 0;
      const dcShare = gs.reduce((a, g) => Math.max(a, g.kw > 22 ? g.share : 0), 0), bothKinds = gs.some(g => g.kw > 22 && g.share === .9) && gs.some(g => g.kw > 22 && g.share === .1);
      for (const g of [...gs].sort((a, b) => FIT[w][b.kw] - FIT[w][a.kw] || a.kw - b.kw)) {
        const limit = g.kw > 22 ? want[w] * (bothKinds ? 1 : g.share) : left, fit = FIT[w][g.kw];
        const q = Math.min(left, g.left * RATE[w][g.kw], limit) * (fit < .35 ? fit : 1);
        g.left -= q / RATE[w][g.kw]; left -= q; good += q * fit; who[w] += q * fit; { const e = q * KWH * POWER[g.kw].sell; euro += e; g.euro += e; }
      }
    }
    return { good, total, euro, who };
  }
  // How one place does over a whole week: weekdays, nights and weekend together, so its colour stays calm.
  function week(s, want, id) {
    let good = 0, total = 0, euro = 0; const who = Object.fromEntries(WHO.map(w => [w, [0, 0]])), acc = new Map();
    PHASES.forEach(([, len], ph) => {
      const gs = groups(s, id), r = serve(want[ph][id], gs), k = len / WEEK;
      for (const g of gs) { const f = 1 - g.left / g.n; let a = acc.get(g.ref); if (!a) acc.set(g.ref, a = [0, 0, 0]); a[0] += g.euro * k; a[1] += f * k; if (ph === s.phase) a[2] = f; }
      good += r.good * k; total += r.total * k; euro += r.euro * k;
      for (const w of WHO) { who[w][0] += r.who[w] * k; who[w][1] += want[ph][id][w] * k; }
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
  function score(s) {
    const need = s.wanted ? s.served / s.wanted : 0, spread = s.time ? s.spread / s.time : 0, gain = profit(s) / START;
    const money = Math.max(0, Math.min(1, gain / BEST_GAIN));
    return { need, spread, money, gain, total: 50 * money + 25 * need + 25 * spread };
  }
  const api = { KWH, VALUE, START, worth, profit, share, DAYS, MONTHS, PLACES, POWER, SOCKET, PHASES, WHO, EVENTS, START_MONEY, CUT, create, build, remove, refund, costOf, active, wants, tick, score, monthOf, groups, serve, base, GREEN, week, set: o => { if (o.scale) SCALE = o.scale; if (o.mix) MIX = o.mix; } };
  if (typeof module !== 'undefined') module.exports = api; else root.Milan = api;
})(this);
