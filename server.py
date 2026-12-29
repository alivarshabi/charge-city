"""Charge City server. Needs only Python 3.9 or newer, nothing to install.

  python server.py                         start on http://localhost:8000
  python server.py --lan                   also reachable from the same Wi-Fi
  python server.py --export results.csv    save all results to a file
  python server.py --new-password NAME     give a player a new password
  python server.py --delete-all            erase all players and results
"""
import argparse, csv, hashlib, hmac, json, os, re, secrets, sqlite3, sys, time
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import engine as E

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("CHARGE_DB", os.path.join(HERE, "players.db"))
YEAR_SECONDS = {1: 180, 2: 120, 3: 120}     # change the time limits here
GRACE = 8                                   # seconds allowed for a slow connection
FIELDS = ["Mobility", "Energy", "Management", "Computer science or data", "Other engineering", "Design or architecture", "Other"]
SESSION_DAYS = 30
PAGES = {"/": ("index.html", "text/html; charset=utf-8"), "/index.html": ("index.html", "text/html; charset=utf-8"),
         "/demo": ("milan.html", "text/html; charset=utf-8"), "/milan-model.js": ("milan-model.js", "text/javascript; charset=utf-8")}

SCHEMA = """
CREATE TABLE IF NOT EXISTS players(id INTEGER PRIMARY KEY, name TEXT UNIQUE COLLATE NOCASE, field TEXT, salt BLOB, pw BLOB, created REAL);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, player INTEGER, expires REAL);
CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY, player INTEGER, mode TEXT, official INTEGER, state TEXT, score INTEGER,
  started REAL, finished REAL, play_seconds REAL DEFAULT 0, fun INTEGER, clear INTEGER, comment TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_official ON games(player) WHERE official=1;
"""


def db():
    c = sqlite3.connect(DB, timeout=10, isolation_level=None)
    c.row_factory = sqlite3.Row
    return c


def hash_pw(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)


def token_id(t):
    return hashlib.sha256(t.encode()).hexdigest()


class Oops(Exception):
    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code


FAILS = {}


def throttle(name):
    now = time.time()
    FAILS[name] = [t for t in FAILS.get(name, []) if now - t < 300]
    if len(FAILS[name]) >= 10:
        raise Oops("Too many tries. Wait five minutes and try again.", 429)


# ---------- game state ----------

def fresh_state(mode):
    city = E.CITIES[mode]
    s = {"year": 1, "phase": "plan", "coins": E.COINS_PER_YEAR, "stations": city.start, "known": city.first_known(),
         "results": [], "deadline": None, "opened": time.time()}
    if mode == "ranked":
        s["deadline"] = time.time() + YEAR_SECONDS[1]
    return s


def load(row):
    s = json.loads(row["state"])
    s["stations"] = {int(k): v for k, v in s["stations"].items()}
    s["known"] = {int(k): v for k, v in s["known"].items()}
    return s


def default_guess(city, s, i):
    return s["known"][i][1] if i in s["known"] else round(city.clue[i] * E.GROWTH ** (s["year"] - 1))


def view(row):
    """What the player may see. Hidden demand never leaves the server."""
    s, mode = load(row), row["mode"]
    city, y = E.CITIES[mode], s["year"]
    tiles = []
    for i in range(E.N):
        mid = city.clue[i] * E.GROWTH ** (y - 1)
        tiles.append({"name": city.names[i], "type": city.types[i], "ev": city.ev[i], "station": s["stations"].get(i),
                      "known": s["known"].get(i), "typical": [max(1, round(mid * .7)), round(mid * 1.4)],
                      "guess": default_guess(city, s, i)})
    out = {"id": row["id"], "mode": mode, "official": row["official"], "city": city.name, "years": city.years, "year": y,
           "phase": s["phase"], "coins": s["coins"], "tiles": tiles, "focus": city.focus[y - 1], "results": s["results"],
           "seconds": None if s["deadline"] is None else max(0, s["deadline"] - time.time())}
    if s["phase"] == "done":
        _, algo = city.benchmark()
        out.update(score=row["score"], total=sum(sum(r["costs"].values()) for r in s["results"]),
                   algorithm={"total": algo["total"], "stations": algo["stations"],
                              "costs": {k: sum(p[k] for p in algo["years"]) for k in algo["years"][0]}},
                   rated=row["fun"] is not None)
    return out


def run_year(c, row, body):
    s, city = load(row), E.CITIES[row["mode"]]
    y, now = s["year"], time.time()
    if s["phase"] != "plan" or body.get("year") != y:
        raise Oops("This year has already been played.", 409)
    late = s["deadline"] is not None and now > s["deadline"] + GRACE
    given = {} if late else body.get("guesses") or {}
    guesses = {}
    for i in city.focus[y - 1]:
        g = given.get(str(i), default_guess(city, s, i))
        if isinstance(g, bool) or not isinstance(g, int) or not 0 <= g <= 99:
            raise Oops("A guess must be a whole number from 0 to 99.")
        guesses[i] = g
    builds = [] if late else body.get("builds") or []
    if not isinstance(builds, list) or len(builds) > 60:
        raise Oops("That building plan is not valid.")
    st, coins, spent = s["stations"], s["coins"], 0
    for b in builds:
        if not (isinstance(b, list) and len(b) == 2 and isinstance(b[0], int) and 0 <= b[0] < E.N and b[1] in E.CHARGER):
            raise Oops("That building plan is not valid.")
        if not E.can_build(st, b[0], b[1], coins):
            raise Oops("That plan costs more coins than you have, or a site is full.")
        p = E.price(st, *b)
        coins, spent, st = coins - p, spent + p, E.with_charger(st, *b)
    costs, unserved, flows = E.year_costs(city, y, st, spent, guesses)
    city.learn(s["known"], st, y)
    s["results"].append({"year": y, "costs": costs, "unserved": unserved, "total_cars": sum(city.demand[y]), "flows": flows,
                         "spent": spent, "late": late, "guesses": [[i, guesses[i], city.demand[y][i]] for i in guesses]})
    s.update(stations=st, coins=coins)
    limit = now if s["deadline"] is None else min(now, s["deadline"])
    secs = row["play_seconds"] + max(0, limit - s["opened"])
    score = finished = None
    if y == city.years:
        s["phase"], finished = "done", now
        score = city.score(sum(sum(r["costs"].values()) for r in s["results"]))
    else:
        s["phase"] = "review"
    s["deadline"] = None
    c.execute("UPDATE games SET state=?,score=?,finished=?,play_seconds=? WHERE id=?", (json.dumps(s), score, finished, secs, row["id"]))


def next_year(c, row):
    s = load(row)
    if s["phase"] != "review":
        raise Oops("There is no next year to start.", 409)
    s["year"] += 1
    s.update(phase="plan", coins=s["coins"] + E.COINS_PER_YEAR, opened=time.time())
    if row["mode"] == "ranked":
        s["deadline"] = time.time() + YEAR_SECONDS[s["year"]]
    c.execute("UPDATE games SET state=? WHERE id=?", (json.dumps(s), row["id"]))


# ---------- web ----------

class Web(BaseHTTPRequestHandler):
    server_version, sys_version = "ChargeCity", ""
    timeout = 30

    def log_message(self, *a):
        pass

    def send(self, code, data, kind="application/json; charset=utf-8", cookie=None):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if cookie is not None:
            safe = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            age = SESSION_DAYS * 86400 if cookie else 0
            self.send_header("Set-Cookie", f"cc={cookie}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}{safe}")
        self.end_headers()
        self.wfile.write(raw)

    def token(self):
        try:
            m = SimpleCookie(self.headers.get("Cookie", "")).get("cc")
        except Exception:
            m = None
        return m.value if m else ""

    def player(self, c, need=True):
        p = c.execute("SELECT p.* FROM sessions s JOIN players p ON p.id=s.player WHERE s.token=? AND s.expires>?",
                      (token_id(self.token()), time.time())).fetchone()
        if need and not p:
            raise Oops("Please log in first.", 401)
        return p

    def handle_api(self, method):
        cookie, body = None, {}
        c = db()
        try:
            if method == "POST":
                if "application/json" not in self.headers.get("Content-Type", ""):
                    raise Oops("Send JSON.", 415)
                try:
                    size = int(self.headers.get("Content-Length", 0))
                except ValueError:
                    raise Oops("Bad request.")
                if not 0 <= size <= 20_000:
                    raise Oops("That is too much data.", 413)
                try:
                    body = json.loads(self.rfile.read(size) or b"{}")
                except ValueError:
                    raise Oops("Bad request.")
                if not isinstance(body, dict):
                    raise Oops("Bad request.")
            out = self.route(c, method, self.path.split("?")[0], body)
            if isinstance(out, tuple):
                out, cookie = out
            self.send(200, out, cookie=cookie)
        except Oops as e:
            if c.in_transaction:
                c.execute("ROLLBACK")
            self.send(e.code, {"error": str(e)})
        except Exception as e:
            if c.in_transaction:
                c.execute("ROLLBACK")
            print("error:", repr(e), file=sys.stderr)
            self.send(500, {"error": "Something went wrong on the server. Try again."})
        finally:
            c.close()

    def me(self, c, p):
        games = c.execute("SELECT * FROM games WHERE player=? ORDER BY id DESC", (p["id"],)).fetchall()
        official = next((g for g in games if g["official"]), None)
        open_game = next((g for g in games if g["finished"] is None), None)
        return {"name": p["name"], "field": p["field"], "best": official["score"] if official else None,
                "official_used": official is not None, "practised": any(g["mode"] == "practice" for g in games),
                "open": open_game["mode"] if open_game else None}

    def login(self, c, pid):
        t = secrets.token_urlsafe(32)
        c.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
        c.execute("INSERT INTO sessions VALUES(?,?,?)", (token_id(t), pid, time.time() + SESSION_DAYS * 86400))
        return t

    def route(self, c, method, path, b):
        if (method, path) == ("GET", "/api/me"):
            p = self.player(c, need=False)
            return {"me": self.me(c, p) if p else None, "fields": FIELDS, "limits": YEAR_SECONDS}
        if (method, path) == ("POST", "/api/register"):
            name, pw = str(b.get("name", "")).strip(), str(b.get("password", ""))
            if not re.fullmatch(r"[\w .\-]{2,20}", name):
                raise Oops("Use 2 to 20 letters or numbers for your player name.")
            if not 6 <= len(pw) <= 100:
                raise Oops("The password needs at least 6 characters.")
            if b.get("field") not in FIELDS:
                raise Oops("Choose your field.")
            if b.get("agree") is not True:
                raise Oops("Tick the box to agree before you play.")
            salt = secrets.token_bytes(16)
            try:
                pid = c.execute("INSERT INTO players(name,field,salt,pw,created) VALUES(?,?,?,?,?)",
                                (name, b["field"], salt, hash_pw(pw, salt), time.time())).lastrowid
            except sqlite3.IntegrityError:
                raise Oops("That player name is taken. Choose another one.", 409)
            return {"ok": True}, self.login(c, pid)
        if (method, path) == ("POST", "/api/login"):
            name = str(b.get("name", "")).strip()[:40]
            throttle(name.lower())
            p = c.execute("SELECT * FROM players WHERE name=?", (name,)).fetchone()
            good = hash_pw(str(b.get("password", ""))[:100], p["salt"] if p else b"x" * 16)
            if not p or not hmac.compare_digest(good, p["pw"]):
                FAILS.setdefault(name.lower(), []).append(time.time())
                raise Oops("The name or password is not right.", 401)
            return {"ok": True}, self.login(c, p["id"])
        if (method, path) == ("GET", "/api/leaderboard"):
            p = self.player(c, need=False)
            rows = c.execute("SELECT p.id,p.name,p.field,g.score FROM games g JOIN players p ON p.id=g.player "
                             "WHERE g.official=1 AND g.finished IS NOT NULL ORDER BY g.score DESC,g.finished").fetchall()
            out, rank = [], 0
            for n, r in enumerate(rows, 1):
                if not out or r["score"] != out[-1]["score"]:
                    rank = n
                out.append({"rank": rank, "name": r["name"], "field": r["field"], "score": r["score"], "you": bool(p and p["id"] == r["id"])})
            return {"rows": [r for i, r in enumerate(out) if i < 50 or r["you"]], "players": len(out)}

        p = self.player(c)
        if (method, path) == ("POST", "/api/logout"):
            c.execute("DELETE FROM sessions WHERE token=?", (token_id(self.token()),))
            return {"ok": True}, ""
        if (method, path) == ("POST", "/api/delete-account"):
            c.execute("BEGIN IMMEDIATE")
            for q in ("DELETE FROM games WHERE player=?", "DELETE FROM sessions WHERE player=?", "DELETE FROM players WHERE id=?"):
                c.execute(q, (p["id"],))
            c.execute("COMMIT")
            return {"ok": True}, ""
        if (method, path) == ("POST", "/api/game/start"):
            mode = b.get("mode")
            if mode not in E.CITIES:
                raise Oops("Unknown game.")
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT * FROM games WHERE player=? AND mode=? AND finished IS NULL ORDER BY id DESC", (p["id"], mode)).fetchone()
            if not row:
                first = mode == "ranked" and not c.execute("SELECT 1 FROM games WHERE player=? AND official=1", (p["id"],)).fetchone()
                gid = c.execute("INSERT INTO games(player,mode,official,state,started) VALUES(?,?,?,?,?)",
                                (p["id"], mode, int(first), json.dumps(fresh_state(mode)), time.time())).lastrowid
                row = c.execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
            c.execute("COMMIT")
            return view(row)
        if method == "POST" and path in ("/api/game/run", "/api/game/next", "/api/game/rate"):
            c.execute("BEGIN IMMEDIATE")
            gid = b.get("id")
            row = c.execute("SELECT * FROM games WHERE id=? AND player=?", (gid if isinstance(gid, int) else 0, p["id"])).fetchone()
            if not row:
                raise Oops("Game not found.", 404)
            if path.endswith("run"):
                run_year(c, row, b)
            elif path.endswith("next"):
                next_year(c, row)
            else:
                if row["finished"] is None or any(b.get(k) not in (1, 2, 3, 4, 5) for k in ("fun", "clear")):
                    raise Oops("Choose a number for both questions.")
                c.execute("UPDATE games SET fun=?,clear=?,comment=? WHERE id=?", (b["fun"], b["clear"], str(b.get("comment", ""))[:500], row["id"]))
            row = c.execute("SELECT * FROM games WHERE id=?", (row["id"],)).fetchone()
            c.execute("COMMIT")
            return view(row)
        raise Oops("Not found.", 404)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/api/"):
            return self.handle_api("GET")
        if path == "/demo/":
            path = "/demo"
        if path in PAGES:
            name, kind = PAGES[path]
            with open(os.path.join(HERE, name), "rb") as f:
                return self.send(200, f.read(), kind)
        self.send(404, b"Not found", "text/plain")

    def do_POST(self):
        self.handle_api("POST")


def export(path):
    c = db()
    rows = c.execute("SELECT p.name,p.field,g.mode,g.official,g.score,g.play_seconds,g.fun,g.clear,g.comment,g.finished "
                     "FROM games g JOIN players p ON p.id=g.player WHERE g.finished IS NOT NULL ORDER BY g.id").fetchall()
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["player", "field", "game", "official", "score", "seconds_planning", "fun_1_5", "clear_1_5", "comment", "finished"])
        for r in rows:
            r = list(r)
            for k in (0, 8):                       # stop spreadsheets from running text as a formula
                if r[k] and str(r[k])[0] in "=+-@":
                    r[k] = "'" + r[k]
            r[5] = round(r[5])
            r[9] = time.strftime("%Y-%m-%d %H:%M", time.localtime(r[9]))
            w.writerow(r)
    print(f"Saved {len(rows)} finished games to {path}")


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"          # on Windows this would let two servers share a port
    request_queue_size = 64


def main():
    a = argparse.ArgumentParser(description="Charge City")
    a.add_argument("--port", type=int, default=8000)
    a.add_argument("--lan", action="store_true")
    a.add_argument("--export", metavar="FILE")
    a.add_argument("--new-password", metavar="NAME")
    a.add_argument("--delete-all", action="store_true")
    o = a.parse_args()
    c = db()
    c.executescript(SCHEMA)
    if o.export:
        return export(o.export)
    if o.new_password:
        pw, salt = secrets.token_hex(4), secrets.token_bytes(16)
        p = c.execute("SELECT id FROM players WHERE name=?", (o.new_password,)).fetchone()
        if not p:
            return print("No player with that name.")
        c.execute("UPDATE players SET salt=?,pw=? WHERE id=?", (salt, hash_pw(pw, salt), p["id"]))
        c.execute("DELETE FROM sessions WHERE player=?", (p["id"],))
        return print("New password:", pw)
    if o.delete_all:
        if input("Erase all players and results? Type yes: ").strip().lower() == "yes":
            c.executescript("DELETE FROM games;DELETE FROM sessions;DELETE FROM players;VACUUM;")
            print("Erased.")
        return
    c.execute("PRAGMA journal_mode=WAL")
    c.close()
    for city in E.CITIES.values():
        city.benchmark()
    try:
        s = Server(("0.0.0.0" if o.lan else "127.0.0.1", o.port), Web)
    except OSError:
        return print(f"Port {o.port} is already in use. Close the other window, or try: python server.py --port 8010")
    print(f"\n  Charge City is running:  http://localhost:{o.port}\n  Keep this window open while people play. Press Ctrl+C to stop.\n")
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    main()
