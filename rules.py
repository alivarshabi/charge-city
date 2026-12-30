"""Milan 2030: the same rules as milan-model.js. The server replays every game with them, so a result cannot be made up.
Change both files together; test_rules.py compares them."""
import random

DAYS = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
TICKS, PLAN = 720, 180
# residents, workers, shop staff, students, travellers
PEOPLE = [(97930, 208503, 15340, 55000, 90000), (162228, 89669, 3833, 0, 320000), (144210, 71819, 5435, 48000, 20000),
          (164211, 63400, 4363, 0, 30000), (126089, 52301, 3301, 15000, 3000), (151575, 66569, 4755, 7000, 5000),
          (175116, 57724, 5848, 0, 3000), (196781, 73842, 4829, 0, 5000), (175025, 82145, 4389, 36764, 68000),
          (13879, 5124, 242, 18000, 6000), (0, 3000, 300, 0, 30400)]
NAMES = ["Duomo", "Centrale", "Città Studi", "Porta Romana", "Bocconi", "Navigli", "San Siro", "CityLife", "Garibaldi", "Bovisa", "Linate"]
KW, AC = [7, 11, 22, 50, 150, 300], 3
PRICE, SELL, REAL = [6, 7, 8, 40, 80, 120], [.66, .66, .66, .71, .79, .79], [7, 10, 14, 45, 110, 170]
VALUE, BACK, MOBILE, SHARE = .8, .5, 2, .08
EV_START, EV_END, CITY, FLEET = 52000, 69000, 1407044, 710000
START_MONEY, CUT = 4000, .2
START = START_MONEY * (1 - CUT)
WHO = ["travellers", "shoppers", "students", "workers", "residents"]
D = {"travellers": dict(kwh=24, stay=.25, hours=5, ac=.1, dc=1, long=0, when=(1.1, .4, 1.1)),
     "shoppers": dict(kwh=13, stay=1, hours=6, ac=1, dc=1, long=0, when=(.6, .1, 1.8)),
     "students": dict(kwh=18, stay=2, hours=6, ac=1, dc=.3, long=1, when=(1.5, .02, .1)),
     "workers": dict(kwh=20, stay=4.2, hours=6.5, ac=1, dc=.4, long=1, when=(1.5, .05, .05)),
     "residents": dict(kwh=15, stay=10, hours=13, ac=1, dc=.45, long=1, when=(.15, 1.5, .7))}
PHASE = (12, 8, 8)
SEASON = [1.03, 1.03, 1, 1, 1, .98, .9, .55, 1, 1.02, 1.03, 1.02]


def _sold(w, k):
    return min(D[w]["kwh"], REAL[k] * D[w]["stay"] * (.8 if w == "travellers" and k in (3, 4) else 1))


FILL = {w: [_sold(w, k) / D[w]["kwh"] for k in range(6)] for w in WHO}
RATE = {w: [D[w]["hours"] / D[w]["stay"] if k < AC else 5 / (_sold(w, k) / REAL[k] + 1 / 12) for k in range(6)] for w in WHO}
ORDER = {w: sorted(range(6), key=lambda k: ((0 if k < AC else 1) if D[w]["long"] else 0, -FILL[w][k], k)) for w in WHO}


def month_of(day):
    m, day = 0, min(364.99, day)
    while day >= DAYS[m]:
        day -= DAYS[m]
        m += 1
    return m


def day_of(tick):
    return tick * 365 / TICKS


def base(i, m):
    res, work, staff, stud, trav = PEOPLE[i]
    ev = EV_START + (EV_END - EV_START) * (m + .5) / 12
    part = ev / FLEET
    return {"travellers": trav * (.5 if i == 1 else 1) * (.4 if i == 10 else .08) * part * .3 * SHARE,
            "shoppers": staff * 20 * .25 * part / 10 * SHARE, "students": stud * .1 * part / 6 * SHARE * 2,
            "workers": work * .35 * part / 6 * SHARE, "residents": res / CITY * ev * 4.7 * .39 / 15 * SHARE}


def wants(m, events):
    all_ph = []
    for ph in range(3):
        out = []
        for i in range(11):
            b = base(i, m)
            out.append({w: b[w] * D[w]["when"][ph] * (.1 if w == "students" and m == 7 else .5 + .5 * SEASON[m] if w == "travellers" else SEASON[m]) for w in WHO})
        for e in events:
            if e.get("add"):
                for i in e["at"]:
                    for w in WHO:
                        out[i][w] += e["add"].get(w, 0) * D[w]["when"][ph]
            if e.get("all"):
                for o in out:
                    for w in WHO:
                        o[w] *= e["all"].get(w, 1)
            if e.get("move"):
                for i in e["at"]:
                    for w in WHO:
                        for k in e["move"]:
                            out[k][w] += out[i][w] * e["part"]
                    if e.get("empty"):
                        for w in WHO:
                            out[i][w] = 0
            if e.get("mul"):
                for i in e["at"]:
                    for w in WHO:
                        out[i][w] *= e["mul"].get(w, 1)
        all_ph.append(out)
    return all_ph


def serve(want3, i, n, mobile, off):
    good = want_all = euro = 0
    for ph in range(3):
        ln = PHASE[ph] / 28
        left = [(0 if off else x) + (MOBILE if mobile and k == 4 else 0) for k, x in enumerate(n)]
        for w in WHO:
            d, want = D[w], want3[ph][i][w]
            rest, ac, dc = want, want * d["ac"], want * d["dc"]
            for k in ORDER[w]:
                if left[k] <= 0:
                    continue
                q = max(0, min(rest, left[k] * RATE[w][k], ac if k < AC else dc))
                if q <= 0:
                    continue
                left[k] -= q / RATE[w][k]
                rest -= q
                if k < AC:
                    ac -= q
                else:
                    dc -= q
                f = FILL[w][k]
                good += q * f * ln
                euro += q * f * d["kwh"] * SELL[k] * ln
            want_all += want * ln
    return good, want_all, euro


class Bad(Exception):
    pass


def replay(actions, events, upto=TICKS):
    """Play a saved game again. An action is [tick, area, kind, number]; tick -1 means planning, kind 6 is the mobile charger."""
    n, money, invested, income, good, want = [[0] * 6 for _ in range(11)], START, 0, 0, 0, 0
    mobile, at, dt = -1, 0, 365 / TICKS
    wkey, want3, keys, now = None, None, [None] * 11, [None] * 11

    def act(a, live):
        nonlocal money, invested, mobile
        _, i, k, d = a
        if k == 6:
            mobile = i
            return
        if d > 0:
            c = PRICE[k] * d
            if c > money + 1e-6:
                raise Bad("not enough money")
            money -= c
            invested += c
        else:
            if n[i][k] + d < 0:
                raise Bad("nothing to remove")
            c = PRICE[k] * -d * (BACK if live else 1)
            money += c
            invested -= c
        n[i][k] += d

    for t in range(-1, upto):
        while at < len(actions) and actions[at][0] <= t:
            act(actions[at], t >= 0)
            at += 1
        if t < 0:
            continue
        day = day_of(t)
        m, on = month_of(day), [e for e in events if e["from"] <= day < e["to"]]
        wk = (m, tuple(e["id"] for e in on))
        if wk != wkey:
            wkey, want3 = wk, wants(m, on)
        e_all = 0
        for i in range(11):
            key = (wk, tuple(n[i]), mobile == i)
            if key != keys[i]:
                keys[i] = key
                now[i] = serve(want3, i, n[i], mobile == i, any(e.get("off") and i in e["at"] for e in on))
            g, w, eu = now[i]
            e_all += eu * dt / 1000
            good += g * dt
            want += w * dt
        money += e_all
        income += e_all
    worth = money + sum(VALUE * PRICE[k] * l[k] for l in n for k in range(6))
    return {"profit": worth - START, "invested": invested, "income": income, "money": money, "served": good / want if want else 0, "chargers": n}


def crises(rng=None):
    """Dates and places of the crises. Every game gets its own set; in the contest everybody gets the same one."""
    r = rng or random.SystemRandom()
    out = []

    def add(name, first, last, days, **k):
        a = r.randint(first, last)
        out.append(dict(id=name, **{"from": a, "to": min(365, a + days)}, **k))
    # whole city or one area, up or down, short or for the rest of the year
    add("games", 28, 44, 21, at=r.choice([[6, 3], [6, 8], [6, 4], [6, 1]]), warn=12, add=dict(travellers=55, shoppers=30))
    big = r.sample([0, 2, 3, 5, 7, 8], 4)
    add("rival", 66, 84, 365, at=[big[0]], mul=dict(travellers=.4, shoppers=.4, workers=.6, residents=.6, students=.6))
    near = {0: [2, 5], 1: [2, 8], 2: [1, 3], 3: [2, 4], 4: [3, 5], 5: [4, 6], 6: [5, 7], 7: [6, 8], 8: [7, 1]}
    add("works", 98, 116, 80, at=[big[1]], move=near[big[1]], part=.3, mul={w: .4 for w in WHO})
    a = r.choice([[6, 7], [5, 4], [8, 1], [2, 3], [0, 1]])
    add("heat", 178, 196, 28, at=a, off=1, move=[x for x in (near[a[0]] + near[a[1]]) if x not in a][:2], part=.25)
    out.append(dict(id="august", at=[], **{"from": 213, "to": 243}))
    add("taxis", 244, 252, 365, at=r.sample([1, 2, 3, 7, 8, 10], 3), add=dict(travellers=42))
    river, x = r.choice([("Lambro", 3), ("Lambro", 2), ("Seveso", 8), ("Seveso", 1)])
    add("flood", 262, 276, 20, river=river, at=[x], off=1, empty=1, move=near[x], part=.45)
    add("bonus", 283, 290, 365, at=[], all=dict(residents=1.35, workers=1.2))
    add("strike", 304, 318, 15, at=[], all=dict(workers=1.3, students=1.3, travellers=1.15, shoppers=1.05))
    add("xmas", 337, 337, 21, at=[], all=dict(shoppers=1.9, workers=.8, students=.5))
    return out
