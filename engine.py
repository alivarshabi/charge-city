"""Game rules and hidden demand for Charge City. All data is synthetic."""
import random

W, H, N = 5, 4, 20
BASE = {"office": 4.9, "dense": 3.9, "suburb": 2.1, "mall": 4.2, "hub": 5.3}
EV = {"low": 0.8, "normal": 1.0, "high": 1.25}
CHARGER = {"slow": {"price": 8, "cars": 3}, "fast": {"price": 20, "cars": 9}}
OPEN_PRICE, MAX_CHARGERS, REACH = 8, 6, 3
COINS_PER_YEAR = 100
UNSERVED, DETOUR, BUILD, GUESS = 6, 2, 1.5, 8      # cost weights
GROWTH = 1.2                            # what the algorithm assumes

POS = [(x, y) for y in range(H) for x in range(W)]


def steps(a, b):
    return abs(POS[a][0] - POS[b][0]) + abs(POS[a][1] - POS[b][1])


PAIRS = sorted((steps(i, j), i, j) for i in range(N) for j in range(N) if steps(i, j) <= REACH)


class City:
    def __init__(self, name, seed, years, layout, ev, stations, focus):
        self.name, self.years, self.focus = name, years, focus
        self.names = [d[0] for d in layout]
        self.types = [d[1] for d in layout]
        self.ev = ev
        self.start = {j: dict(s) for j, s in stations.items()}
        self.clue = [BASE[t] * EV[e] for t, e in zip(self.types, ev)]
        r = random.Random(seed)
        local = [r.lognormvariate(0, 0.35) for _ in range(N)]
        level, self.demand = 1.0, []
        for _ in range(years + 1):
            self.demand.append([max(1, round(c * h * level * r.lognormvariate(0, 0.08)))
                                for c, h in zip(self.clue, local)])
            level *= r.uniform(1.12, 1.30)
        self._bench = None

    def first_known(self):
        return {j: [0, self.demand[0][j]] for j in self.start}

    def learn(self, known, stations, year):
        """Demand becomes visible where there is a station or a guess was made."""
        for j in set(stations) | set(self.focus[year - 1]):
            known[j] = [year, self.demand[year][j]]

    def benchmark(self):
        """(average random cost, algorithm result), worked out once per city."""
        if self._bench is None:
            rnd = [play(self, "random", k)["total"] for k in range(80)]
            self._bench = (sum(rnd) / len(rnd), play(self, "algorithm"))
        return self._bench

    def score(self, total):
        rnd, algo = self.benchmark()
        return max(0, round(100 * (rnd - total) / (rnd - algo["total"])))


def capacity(s):
    return s["slow"] * CHARGER["slow"]["cars"] + s["fast"] * CHARGER["fast"]["cars"]


def price(stations, j, kind):
    return CHARGER[kind]["price"] + (0 if j in stations else OPEN_PRICE)


def can_build(stations, j, kind, coins):
    s = stations.get(j, {"slow": 0, "fast": 0})
    return s["slow"] + s["fast"] < MAX_CHARGERS and price(stations, j, kind) <= coins


def with_charger(stations, j, kind):
    new = {k: dict(v) for k, v in stations.items()}
    new.setdefault(j, {"slow": 0, "fast": 0})[kind] += 1
    return new


def drive(demand, stations):
    """Cars go to the nearest station with free capacity."""
    left = list(demand)
    free = {j: capacity(s) for j, s in stations.items()}
    detour, flows = 0, []
    for d, i, j in PAIRS:
        if free.get(j, 0) > 0 and left[i] > 0:
            q = min(free[j], left[i])
            free[j] -= q
            left[i] -= q
            detour += q * d
            flows.append([i, j, q])
    return detour, sum(left), flows


def year_costs(city, year, stations, spent, guesses):
    detour, unserved, flows = drive(city.demand[year], stations)
    miss = sum(abs(guesses[i] - city.demand[year][i]) for i in city.focus[year - 1])
    costs = {"detour": detour * DETOUR, "unserved": unserved * UNSERVED,
             "build": spent * BUILD, "guess": miss * GUESS}
    return costs, unserved, flows


def estimate(city, known, year):
    lvl = [v / (city.clue[j] * GROWTH ** y) for j, (y, v) in known.items()]
    lvl = sum(lvl) / len(lvl)
    return [known[j][1] * GROWTH ** (year - known[j][0]) if j in known
            else city.clue[j] * GROWTH ** year * lvl for j in range(N)]


def algorithm_plan(e, start, coins, years_left):
    """Best single purchase again and again, then try swapping purchases."""
    worth = 1 + 0.6 * years_left              # a charger built now also helps in later years

    def value(plan):
        st, spent = start, 0
        for j, k in plan:
            if not can_build(st, j, k, coins - spent):
                return None
            spent += price(st, j, k)
            st = with_charger(st, j, k)
        d, u, _ = drive(e, st)
        return (d * DETOUR + u * UNSERVED) * worth + BUILD * spent, spent, st

    def fill(plan):
        while True:
            now, spent, st = value(plan)
            best, pick = 1e-9, None
            for j in range(N):
                for k in CHARGER:
                    v = value(plan + [(j, k)])
                    if v and (now - v[0]) / (v[1] - spent) > best:
                        best, pick = (now - v[0]) / (v[1] - spent), (j, k)
            if pick is None:
                return plan
            plan = plan + [pick]

    plan = fill([])
    better = True
    while better:
        better = False
        now = value(plan)[0]
        for i in range(len(plan)):
            rest = plan[:i] + plan[i + 1:]
            for first in [()] + [((j, k),) for j in range(N) for k in CHARGER]:
                trial = rest + list(first)
                v = value(trial)
                if v and v[0] < now - 1e-6:
                    plan, better = fill(trial), True
                    break
            if better:
                break
    return plan


def play(city, who, seed=0):
    """Computer players: random, busiest, algorithm, oracle."""
    r = random.Random(seed)
    st = {j: dict(s) for j, s in city.start.items()}
    known, coins, total, parts = city.first_known(), 0, 0, []
    for year in range(1, city.years + 1):
        coins += COINS_PER_YEAR
        truth = city.demand[year]
        e = truth if who == "oracle" else estimate(city, known, year)
        plan, trial, left = [], st, coins
        if who in ("random", "busiest"):
            while True:
                opts = [(j, k) for j in range(N) for k in CHARGER if can_build(trial, j, k, left)]
                if not opts:
                    break
                if who == "random":
                    pick = r.choice(opts)
                else:
                    pick = max(opts, key=lambda o: (e[o[0]] - capacity(trial.get(o[0], {"slow": 0, "fast": 0})), o[1] == "fast"))
                left -= price(trial, *pick)
                trial = with_charger(trial, *pick)
                plan.append(pick)
        else:
            plan = algorithm_plan(e, st, coins, city.years - year)
        spent = 0
        for j, k in plan:
            spent += price(st, j, k)
            st = with_charger(st, j, k)
        coins -= spent
        g = [t * r.uniform(0.4, 1.6) for t in truth] if who == "random" else [round(x) for x in e]
        costs, _, _ = year_costs(city, year, st, spent, g)
        parts.append(costs)
        total += sum(costs.values())
        city.learn(known, st, year)
    return {"total": total, "stations": st, "years": parts}


MAIN = [("Northfield", "suburb"), ("Lantern Row", "dense"), ("Central Station", "hub"), ("Mulberry", "dense"), ("Airfield Park", "suburb"),
        ("Canal Side", "dense"), ("Bank Quarter", "office"), ("Tower Square", "office"), ("The Arcade", "mall"), ("Eastgate", "dense"),
        ("Orchard Hill", "suburb"), ("Old Market", "dense"), ("Science Park", "office"), ("South Terminal", "hub"), ("Brickworks", "dense"),
        ("Willow End", "suburb"), ("Ring Mall", "mall"), ("Riverside", "dense"), ("Meadowbank", "suburb"), ("Fairview", "suburb")]
MAIN_EV = ["normal", "normal", "normal", "high", "normal", "low", "high", "high", "normal", "low",
           "high", "normal", "high", "normal", "low", "low", "normal", "high", "normal", "high"]
MAIN_ST = {2: {"slow": 1, "fast": 1}, 5: {"slow": 3, "fast": 0}, 7: {"slow": 2, "fast": 0},
           14: {"slow": 1, "fast": 0}, 16: {"slow": 2, "fast": 0}, 19: {"slow": 3, "fast": 0}}
MAIN_FOCUS = [[2, 5, 8, 12], [7, 13, 10, 17], [16, 6, 9, 3]]


def main_city(seed):
    return City("Voltara", seed, 3, MAIN, MAIN_EV, MAIN_ST, MAIN_FOCUS)


def practice_city():
    lay = list(reversed(MAIN))
    lay = [("Practice " + str(i + 1), t) for i, (_, t) in enumerate(lay)]
    return City("Practice town", 142, 1, lay, list(reversed(MAIN_EV)),
                {1: {"slow": 2, "fast": 0}, 7: {"slow": 1, "fast": 1}, 12: {"slow": 2, "fast": 0}, 18: {"slow": 1, "fast": 0}},
                [[7, 12, 6, 17]])


MAIN_SEED = 40
CITIES = {"ranked": main_city(MAIN_SEED), "practice": practice_city()}
