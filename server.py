"""Milan 2030 server. Needs only Python 3.9 or newer, nothing to install.

  python server.py                       start on http://localhost:8000
  python server.py --lan                 also reachable from the same Wi-Fi
  python server.py --make-admin EMAIL    make this player an admin (after signing up)
  python server.py --export players.csv  save players and results to a file
  python server.py --delete-all          erase all players and results
"""
import argparse, csv, glob, hashlib, hmac, io, json, os, re, secrets, sqlite3, sys, time
from datetime import date
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import rules as R

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.environ.get("CHARGE_DB", os.path.join(HERE, "milan.db"))
SESSION_DAYS = 30
SLOW = 60                       # seconds: an action may reach the server this late (bad connection)
GENDERS = ["Woman", "Man", "Prefer not to answer"]
LEVELS = ["Bachelor", "Master", "PhD", "Working", "Other"]
FIELDS = ["Mobility Engineering", "Energy Engineering", "Management Engineering", "Electrical Engineering", "Mechanical Engineering",
          "Computer Science or Data", "Civil or Environmental Engineering", "Architecture or Design", "Economics or Business", "Other"]
HTML, JS = "text/html; charset=utf-8", "text/javascript; charset=utf-8"
PAGES = {"/": ("milan.html", HTML), "/demo": ("milan.html", HTML), "/admin": ("admin.html", HTML), "/milan-model.js": ("milan-model.js", JS), "/milan-lang.js": ("milan-lang.js", JS), "/preview.png": ("preview.png", "image/png"),
         "/milan-2030-guide-en.pdf": ("milan-2030-guide-en.pdf", "application/pdf"), "/milan-2030-guide-it.pdf": ("milan-2030-guide-it.pdf", "application/pdf")}
KEEP_YEARS = 2                  # accounts that nobody used for this long are erased
RULES = 2                       # version of the game rules; results of older versions cannot be compared and are not shown to players
BACKUPS = 7                     # daily copies of the database that stay on the server
EMAIL = re.compile(r"[^@\s<>\"']+@[^@\s<>\"']+\.[^@\s<>\"']{2,}")
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"

SCHEMA = """
CREATE TABLE IF NOT EXISTS players(id INTEGER PRIMARY KEY, email TEXT UNIQUE COLLATE NOCASE, first TEXT, last TEXT, birth TEXT, gender TEXT,
  field TEXT, university TEXT, level TEXT, salt BLOB, pw BLOB, status TEXT, admin INTEGER DEFAULT 0, created REAL, seen REAL, reset TEXT, reset_until REAL);
CREATE TABLE IF NOT EXISTS sessions(token TEXT PRIMARY KEY, player INTEGER, expires REAL);
CREATE TABLE IF NOT EXISTS games(id INTEGER PRIMARY KEY, player INTEGER, mode TEXT, official INTEGER DEFAULT 0, contest INTEGER, events TEXT, actions TEXT DEFAULT '[]',
  created REAL, go REAL, tick INTEGER DEFAULT 0, live REAL DEFAULT 0, finished REAL, complete INTEGER, profit REAL, result TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS one_official ON games(player,contest) WHERE official=1;
CREATE INDEX IF NOT EXISTS by_player ON games(player);
CREATE TABLE IF NOT EXISTS log(id INTEGER PRIMARY KEY, at REAL, player INTEGER, what TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS feedback(id INTEGER PRIMARY KEY, at REAL, player INTEGER, hard TEXT, clear TEXT, text TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
"""


def db():
    c = sqlite3.connect(DB, timeout=15, isolation_level=None)
    c.row_factory = sqlite3.Row
    return c


def setup():
    c = db()
    c.executescript(SCHEMA)
    have = {r["name"] for r in c.execute("PRAGMA table_info(players)")}
    if "rules" not in {r["name"] for r in c.execute("PRAGMA table_info(games)")}:
        c.execute("ALTER TABLE games ADD COLUMN rules INTEGER DEFAULT 1")
    for col in ("linkedin TEXT DEFAULT ''", "show_li INTEGER DEFAULT 0"):       # columns that came later
        if col.split()[0] not in have:
            c.execute("ALTER TABLE players ADD COLUMN " + col)
    c.close()


def hash_pw(pw, salt):
    return hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, 200_000)


def token_id(t):
    return hashlib.sha256(t.encode()).hexdigest()


def setting(c, key, default=None):
    r = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return json.loads(r["value"]) if r else default


def put(c, key, value):
    c.execute("INSERT INTO settings VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, json.dumps(value)))


def note(c, player, what, detail=""):
    c.execute("INSERT INTO log(at,player,what,detail) VALUES(?,?,?,?)", (time.time(), player, what, str(detail)[:300]))


def contest_now(c):
    """The contest settings, and whether it is open at this moment."""
    k = {"open": False, "n": 0, "from": None, "to": None, **setting(c, "contest", {})}
    now = time.time()
    k["on"] = bool(k["open"] or (k["from"] and k["to"] and k["from"] <= now < k["to"]))
    return k


UNI = {"polimi": "Politecnico di Milano", "politecnico": "Politecnico di Milano", "politecnicomilano": "Politecnico di Milano", "polytechnicuniversityofmilan": "Politecnico di Milano",
       "bocconi": "Università Bocconi", "universitabocconi": "Università Bocconi", "bocconiuniversity": "Università Bocconi", "unimi": "Università degli Studi di Milano",
       "statale": "Università degli Studi di Milano", "universityofmilan": "Università degli Studi di Milano", "bicocca": "Università di Milano-Bicocca", "unimib": "Università di Milano-Bicocca",
       "universityofmilanobicocca": "Università di Milano-Bicocca", "polito": "Politecnico di Torino", "cattolica": "Università Cattolica", "sapienza": "Sapienza Università di Roma"}


def plain(v):
    v = "".join(ch for ch in __import__("unicodedata").normalize("NFKD", v.lower()) if ch.isalnum())
    return v


UNI.update({plain(v): v for v in list(UNI.values())})


def linkedin(b):
    """Returns the profile name from a LinkedIn link, or an empty text."""
    v = str(b.get("linkedin") or "").strip()
    if not v:
        return ""
    m = re.fullmatch(r"(?:https?://)?(?:[a-z]{2,3}\.)?linkedin\.com/in/([^/?#\s<>\"']{2,100})/?(?:[?#].*)?", v, re.I) or re.fullmatch(r"@?([\w-]{3,100})", v)
    if not m:
        raise Oops("Please check your LinkedIn link. It looks like linkedin.com/in/your-name.")
    return m.group(1)


def shown(events, tick):
    """Crises stay secret: the page gets each one only shortly before it needs it."""
    return [e for e in events if (e["from"] - e.get("warn", 0)) * R.TICKS / 365 <= tick + 25]


def daily(c):
    """Once a day: copy the database and erase accounts that nobody has used for a long time."""
    today = time.strftime("%Y-%m-%d")
    if setting(c, "daily") == today:
        return
    put(c, "daily", today)
    folder = DB + "-backups"
    os.makedirs(folder, exist_ok=True)
    copy = sqlite3.connect(os.path.join(folder, today + ".db"))
    c.backup(copy)
    copy.close()
    for old in sorted(glob.glob(os.path.join(folder, "*.db")))[:-BACKUPS]:
        os.remove(old)
    for r in c.execute("SELECT id FROM players WHERE admin=0 AND seen<?", (time.time() - KEEP_YEARS * 365 * 86400,)).fetchall():
        for q in ("games", "sessions", "log", "feedback"):
            c.execute(f"DELETE FROM {q} WHERE player=?", (r["id"],))
        c.execute("DELETE FROM players WHERE id=?", (r["id"],))


class Oops(Exception):
    def __init__(self, text, code=400):
        super().__init__(text)
        self.code = code


FAILS = {}


def throttle(key, most=10, span=300):
    now = time.time()
    FAILS[key] = [t for t in FAILS.get(key, []) if now - t < span]
    if len(FAILS[key]) >= most:
        raise Oops("Too many tries. Wait a few minutes and try again.", 429)


def text(b, key, label, most=60):
    v = re.sub(r"\s+", " ", str(b.get(key, ""))).strip()
    if not 1 <= len(v) <= most or any(ord(ch) < 32 or ch in "<>" for ch in v):
        raise Oops(f"Please fill in: {label}.")
    return v


def details(b):
    """The details a player or an admin may change."""
    if b.get("field") not in FIELDS or b.get("level") not in LEVELS:
        raise Oops("Please choose an answer in every list.")
    return (text(b, "first", "first name", 40), text(b, "last", "last name", 40), b["field"], text(b, "university", "university or company", 80), b["level"], linkedin(b), int(b.get("show_li") is True))


def check_pw(b):
    pw = str(b.get("password", ""))
    if not 8 <= len(pw) <= 100:
        raise Oops("The password needs at least 8 characters.")
    if pw != str(b.get("password2", "")):
        raise Oops("The two passwords are not the same.")
    return pw


# ---------- games ----------

def tick_now(g, now=None):
    """The second of the year this game has reached. -1 while planning."""
    if g["go"] is None:
        return -1
    return max(0, min(R.TICKS, int((now or time.time()) - g["go"])))


def start_clock(c, g, now):
    """Planning ends after three minutes, whether the player is there or not."""
    if g["go"] is None and now >= g["created"] + R.PLAN:
        c.execute("UPDATE games SET go=? WHERE id=?", (g["created"] + R.PLAN, g["id"]))
        g = c.execute("SELECT * FROM games WHERE id=?", (g["id"],)).fetchone()
    return g


def close_game(c, g, tick):
    """Play the saved actions again with the server's own rules and store that result."""
    try:
        r = R.replay(json.loads(g["actions"]), json.loads(g["events"]), tick)
    except R.Bad:                                   # cannot happen with actions that were checked before
        r = {"profit": 0, "invested": 0, "income": 0, "money": 0, "served": 0, "chargers": []}
    full = tick >= R.TICKS
    c.execute("UPDATE games SET finished=?,complete=?,tick=?,profit=?,live=?,result=? WHERE id=? AND finished IS NULL",
              (time.time(), int(full), tick, r["profit"], r["profit"], json.dumps(r), g["id"]))
    note(c, g["player"], "finished a game" if full else "stopped a game", f"{g['mode']}, earned {round(r['profit'])}k")
    return r


def sweep(c):
    """Close games whose year is over but whose player went away."""
    now = time.time()
    for g in c.execute("SELECT * FROM games WHERE finished IS NULL AND COALESCE(go,created+?)<?", (R.PLAN, now - R.TICKS - SLOW)).fetchall():
        close_game(c, start_clock(c, g, now), R.TICKS)


def view(g, now):
    return {"id": g["id"], "mode": g["mode"], "official": g["official"], "events": shown(json.loads(g["events"]), tick_now(g, now)), "actions": json.loads(g["actions"]),
            "plan": max(0, g["created"] + R.PLAN - now) if g["go"] is None else 0, "since": None if g["go"] is None else now - g["go"],
            "finished": g["finished"] is not None}


def check_actions(g, new, now):
    """Accept only actions that are possible, in order, and not older than the connection allows."""
    if not isinstance(new, list) or len(new) > 400:
        raise Oops("Those actions are not valid.")
    old, t_now = json.loads(g["actions"]), tick_now(g, now)
    if len(old) + len(new) > 5000:
        raise Oops("Too many actions in one game.")
    last = old[-1][0] if old else -1
    for a in new:
        if not (isinstance(a, list) and len(a) == 4 and all(type(x) is int for x in a)):
            raise Oops("Those actions are not valid.")
        t, i, k, d = a
        if not (last <= t < R.TICKS and 0 <= i < 11 and 0 <= k <= 6 and d and -500 <= d <= 500):
            raise Oops("Those actions are not valid.", 409)
        if t > t_now + 3 or (t_now >= 0 and t < t_now - SLOW):
            raise Oops("The connection was lost for too long.", 409)
        last = t
    allofit = old + new
    if new:
        try:
            R.replay(allofit, json.loads(g["events"]), max(0, min(R.TICKS, last + 1)))
        except R.Bad:
            raise Oops("That was not possible.", 409)
    return allofit


# ---------- web ----------

class Web(BaseHTTPRequestHandler):
    server_version, sys_version = "Milan2030", ""
    timeout = 30

    def log_message(self, *a):
        pass

    def send(self, code, data, kind="application/json; charset=utf-8", cookie=None, name=None):
        raw = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        if cookie is not None:
            safe = "; Secure" if self.headers.get("X-Forwarded-Proto") == "https" else ""
            age = SESSION_DAYS * 86400 if cookie else 0
            self.send_header("Set-Cookie", f"m30={cookie}; Path=/; HttpOnly; SameSite=Lax; Max-Age={age}{safe}")
        self.end_headers()
        self.wfile.write(raw)

    def token(self):
        try:
            m = SimpleCookie(self.headers.get("Cookie", "")).get("m30")
        except Exception:
            m = None
        return m.value if m else ""

    def player(self, c, need=True):
        p = c.execute("SELECT p.* FROM sessions s JOIN players p ON p.id=s.player WHERE s.token=? AND s.expires>?",
                      (token_id(self.token()), time.time())).fetchone()
        if need and not p:
            raise Oops("Please log in first.", 401)
        if p and time.time() - (p["seen"] or 0) > 60:
            c.execute("UPDATE players SET seen=? WHERE id=?", (time.time(), p["id"]))
        return p

    def login(self, c, pid):
        t = secrets.token_urlsafe(32)
        c.execute("DELETE FROM sessions WHERE expires<?", (time.time(),))
        c.execute("INSERT INTO sessions VALUES(?,?,?)", (token_id(t), pid, time.time() + SESSION_DAYS * 86400))
        return t

    def handle_api(self, method):
        cookie, body, c = None, {}, db()
        try:
            if method == "POST":
                if "application/json" not in self.headers.get("Content-Type", ""):
                    raise Oops("Send JSON.", 415)
                try:
                    size = int(self.headers.get("Content-Length", 0))
                except ValueError:
                    raise Oops("Bad request.")
                if not 0 <= size <= 60_000:
                    raise Oops("That is too much data.", 413)
                try:
                    body = json.loads(self.rfile.read(size) or b"{}")
                except ValueError:
                    raise Oops("Bad request.")
                if not isinstance(body, dict):
                    raise Oops("Bad request.")
            path = self.path.split("?")[0]
            if method == "GET" and path == "/api/admin/export":
                self.admin(c)
                return self.send(200, export_text(c).encode("utf-8-sig"), "text/csv; charset=utf-8", name="milan-2030-players.csv")
            if method == "GET" and path == "/api/admin/backup":
                self.admin(c)
                tmp = DB + ".download"
                copy = sqlite3.connect(tmp)
                c.backup(copy)
                copy.execute("DELETE FROM sessions")
                copy.commit()
                copy.close()
                with open(tmp, "rb") as f:
                    raw = f.read()
                os.remove(tmp)
                put(c, "backup", time.time())
                return self.send(200, raw, "application/octet-stream", name=time.strftime("milan-2030-backup-%Y-%m-%d.db"))
            if method == "GET" and path == "/api/data.xlsx":
                self.allowed(self.player(c))
                with open(os.path.join(HERE, "milan-2030-data.xlsx"), "rb") as f:
                    return self.send(200, f.read(), XLSX, name="milan-2030-data.xlsx")
            out = self.route(c, method, path, body)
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

    def allowed(self, p):
        if p["status"] != "approved":
            raise Oops("Your account is waiting for approval.", 403)

    def admin(self, c):
        p = self.player(c)
        if not p["admin"]:
            raise Oops("Only for admins.", 403)
        return p

    def me(self, c, p):
        contest = contest_now(c)
        rows = c.execute("SELECT * FROM games WHERE player=? AND rules=? ORDER BY id DESC", (p["id"], RULES)).fetchall()
        done = [g for g in rows if g["complete"]]
        prac = [g["profit"] for g in done if g["mode"] == "practice"]
        off = next((g for g in rows if g["official"] and g["contest"] == contest["n"]), None)
        now = time.time()
        going = next((g for g in rows if g["finished"] is None and now < (g["go"] or g["created"] + R.PLAN) + R.TICKS), None)
        rank = players = None
        if off and off["complete"]:
            board = c.execute("SELECT profit FROM games WHERE official=1 AND contest=? AND complete=1 AND rules=?", (contest["n"], RULES)).fetchall()
            players, rank = len(board), 1 + sum(b["profit"] > off["profit"] for b in board)
        return {"first": p["first"], "last": p["last"], "email": p["email"], "status": p["status"], "admin": p["admin"], "university": p["university"],
                "field": p["field"], "level": p["level"], "birth": p["birth"], "gender": p["gender"], "linkedin": p["linkedin"], "show_li": p["show_li"],
                "feedback": bool(c.execute("SELECT 1 FROM feedback WHERE player=?", (p["id"],)).fetchone()), "practice": {"count": sum(g["mode"] == "practice" for g in rows), "best": max(prac) if prac else None},
                "contest": {"open": contest["on"], "in": contest["from"] - now if contest["from"] and contest["from"] > now else None, "played": off is not None, "rank": rank, "players": players, "game": off["id"] if off else None},
                "going": {"id": going["id"], "mode": going["mode"]} if going else None,
                "games": [{"id": g["id"], "mode": g["mode"], "at": g["created"], "complete": g["complete"], "profit": g["profit"], "official": g["official"],
                           "result": json.loads(g["result"]) if g["result"] else None} for g in rows if g["finished"]][:60]}

    def board(self, c, mode, me):
        sweep(c)
        contest = contest_now(c)
        now, rows = time.time(), {}
        if mode == "contest":
            q = c.execute(f"SELECT g.*,p.first,p.last,p.university,p.linkedin,p.show_li FROM games g JOIN players p ON p.id=g.player WHERE g.rules={RULES} AND g.official=1 AND g.contest=? "
                          "AND p.status='approved' AND (g.complete=1 OR g.finished IS NULL)", (contest["n"],))
        else:
            q = c.execute(f"SELECT g.*,p.first,p.last,p.university,p.linkedin,p.show_li FROM games g JOIN players p ON p.id=g.player WHERE g.rules={RULES} AND g.mode='practice' "
                          "AND p.status='approved' AND (g.complete=1 OR (g.finished IS NULL AND g.created>?))", (now - R.PLAN - R.TICKS - SLOW,))
        for g in q:
            live = g["finished"] is None
            # best finished game counts; a game that is running now is shown on its own line
            key = (g["player"], live)
            v = g["live"] if live else g["profit"]
            if key not in rows or v > rows[key]["profit"] or (live and g["id"] > rows[key]["id"]):
                rows[key] = {"id": g["id"], "name": f"{g['first']} {g['last']}", "university": UNI.get(plain(g["university"]), g["university"]), "li": g["linkedin"] if g["show_li"] else "", "profit": v, "live": live,
                             "tick": tick_now(g, now) if live else R.TICKS, "you": bool(me and me["id"] == g["player"])}
        out = sorted(rows.values(), key=lambda r: -r["profit"])
        for n, r in enumerate(out, 1):
            r["rank"] = n
            del r["id"]
        # universities: the average of their three best finished players
        unis = {}
        for r in out:
            if not r["live"]:
                unis.setdefault(plain(r["university"]), []).append(r)
        table = [{"name": u[0]["university"], "players": len(u), "profit": sum(r["profit"] for r in u[:3]) / len(u[:3]), "you": any(r["you"] for r in u)} for u in unis.values()]
        return {"rows": [r for r in out if r["rank"] <= 100 or r["you"]], "open": contest["on"], "unis": sorted(table, key=lambda u: -u["profit"])[:50]}

    def route(self, c, method, path, b):
        at = (method, path)
        if at == ("GET", "/api/me"):
            p = self.player(c, need=False)
            daily(c)
            return {"me": self.me(c, p) if p else None, "fields": FIELDS, "genders": GENDERS, "levels": LEVELS}
        if at == ("POST", "/api/register"):
            throttle("register", 120, 600)
            first, last = text(b, "first", "first name", 40), text(b, "last", "last name", 40)
            email = str(b.get("email", "")).strip()
            if len(email) > 120 or not EMAIL.fullmatch(email):
                raise Oops("Please enter a correct email address.")
            pw = check_pw(b)
            try:
                birth = date.fromisoformat(str(b.get("birth", "")))
            except ValueError:
                raise Oops("Please enter your birth date.")
            age = (date.today() - birth).days / 365.25
            if not 16 <= age <= 100:
                raise Oops("You must be at least 16 years old to play." if age < 16 else "Please check your birth date.")
            if b.get("gender") not in GENDERS or b.get("field") not in FIELDS or b.get("level") not in LEVELS:
                raise Oops("Please choose an answer in every list.")
            uni = text(b, "university", "university or company", 80)
            li = linkedin(b)
            if b.get("agree") is not True:
                raise Oops("Please tick the box about your data.")
            FAILS["register"].append(time.time())
            salt, ok = secrets.token_bytes(16), setting(c, "auto", False)
            try:
                pid = c.execute("INSERT INTO players(email,first,last,birth,gender,field,university,level,salt,pw,status,created,seen,linkedin,show_li) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                                (email, first, last, birth.isoformat(), b["gender"], b["field"], uni, b["level"], salt, hash_pw(pw, salt),
                                 "approved" if ok else "waiting", time.time(), time.time(), li, int(b.get("show_li") is True))).lastrowid
            except sqlite3.IntegrityError:
                raise Oops("There is already an account with this email. Log in instead.", 409)
            note(c, pid, "signed up")
            return {"ok": True}, self.login(c, pid)
        if at == ("POST", "/api/login"):
            email = str(b.get("email", "")).strip()[:120]
            throttle(email.lower())
            p = c.execute("SELECT * FROM players WHERE email=?", (email,)).fetchone()
            good = hash_pw(str(b.get("password", ""))[:100], p["salt"] if p else b"x" * 16)
            if not p or not hmac.compare_digest(good, p["pw"]):
                FAILS.setdefault(email.lower(), []).append(time.time())
                raise Oops("The email or password is not right.", 401)
            note(c, p["id"], "logged in")
            return {"ok": True}, self.login(c, p["id"])
        if at == ("POST", "/api/reset"):                       # with the one-time link an admin made
            throttle("reset", 30)
            t = token_id(str(b.get("token", "")))
            p = c.execute("SELECT * FROM players WHERE reset=? AND reset_until>?", (t, time.time())).fetchone()
            if not p:
                FAILS["reset"].append(time.time())
                raise Oops("This link is not valid any more. Ask for a new one.", 400)
            pw, salt = check_pw(b), secrets.token_bytes(16)
            c.execute("UPDATE players SET salt=?,pw=?,reset=NULL WHERE id=?", (salt, hash_pw(pw, salt), p["id"]))
            c.execute("DELETE FROM sessions WHERE player=?", (p["id"],))
            note(c, p["id"], "set a new password")
            return {"ok": True}, self.login(c, p["id"])

        p = self.player(c)
        if at == ("POST", "/api/logout"):
            c.execute("DELETE FROM sessions WHERE token=?", (token_id(self.token()),))
            return {"ok": True}, ""
        if at == ("POST", "/api/delete-account"):
            self.erase(c, p["id"])
            return {"ok": True}, ""
        self.allowed(p)
        if at == ("POST", "/api/profile"):
            c.execute("UPDATE players SET first=?,last=?,field=?,university=?,level=?,linkedin=?,show_li=? WHERE id=?", (*details(b), p["id"]))
            note(c, p["id"], "changed the profile", f"was {p['first']} {p['last']}, {p['university']}")
            return {"ok": True}
        if at == ("POST", "/api/password"):
            throttle(p["email"].lower())
            if not hmac.compare_digest(hash_pw(str(b.get("old", ""))[:100], p["salt"]), p["pw"]):
                FAILS.setdefault(p["email"].lower(), []).append(time.time())
                raise Oops("The current password is not right.")
            pw, salt = check_pw(b), secrets.token_bytes(16)
            c.execute("UPDATE players SET salt=?,pw=? WHERE id=?", (salt, hash_pw(pw, salt), p["id"]))
            c.execute("DELETE FROM sessions WHERE player=?", (p["id"],))
            note(c, p["id"], "changed the password")
            return {"ok": True}, self.login(c, p["id"])
        if at == ("GET", "/api/board/practice") or at == ("GET", "/api/board/contest"):
            return self.board(c, path.rsplit("/", 1)[1], p)
        if at == ("POST", "/api/game/view"):                 # a finished game of your own, with every action
            g = c.execute("SELECT * FROM games WHERE id=? AND player=? AND finished IS NOT NULL", (b.get("id") if type(b.get("id")) is int else 0, p["id"])).fetchone()
            if not g:
                raise Oops("Game not found.", 404)
            return {"id": g["id"], "mode": g["mode"], "official": g["official"], "at": g["created"], "complete": g["complete"], "tick": g["tick"], "events": json.loads(g["events"]),
                    "actions": json.loads(g["actions"]), "result": json.loads(g["result"])}
        if at == ("POST", "/api/feedback"):
            hard, clear = b.get("hard"), b.get("clear")
            if hard not in ("easy", "right", "hard") or clear not in ("yes", "partly", "no"):
                raise Oops("Please answer the first two questions.")
            c.execute("INSERT INTO feedback(at,player,hard,clear,text) VALUES(?,?,?,?,?)", (time.time(), p["id"], hard, clear, str(b.get("text") or "")[:1000]))
            note(c, p["id"], "gave feedback")
            return {"ok": True}
        if at == ("POST", "/api/game/start"):
            return self.start(c, p, b.get("mode"))
        if method == "POST" and path in ("/api/game/sync", "/api/game/resume"):
            c.execute("BEGIN IMMEDIATE")
            gid, now = b.get("id"), time.time()
            g = c.execute("SELECT * FROM games WHERE id=? AND player=?", (gid if type(gid) is int else 0, p["id"])).fetchone()
            if not g:
                raise Oops("Game not found.", 404)
            if g["finished"] is not None:
                c.execute("COMMIT")
                return {"finished": True, "result": json.loads(g["result"]), "complete": g["complete"]}
            g = start_clock(c, g, now)
            if path.endswith("resume"):
                c.execute("COMMIT")
                return view(g, now)
            have = len(json.loads(g["actions"]))
            if b.get("have") != have:                            # the page and the server disagree, for example after a lost answer
                c.execute("COMMIT")
                return dict(view(g, now), again=True)
            acts = check_actions(g, b.get("actions") or [], now)
            go = g["go"]
            if b.get("go") is True and go is None:
                go = now
            live = b.get("profit")
            live = max(-1e5, min(1e5, float(live))) if isinstance(live, (int, float)) and not isinstance(live, bool) and live == live else g["live"]
            c.execute("UPDATE games SET actions=?,go=?,live=?,tick=? WHERE id=?", (json.dumps(acts), go, live, max(0, tick_now(dict(g, go=go), now)), g["id"]))
            g = c.execute("SELECT * FROM games WHERE id=?", (g["id"],)).fetchone()
            t, out = tick_now(g, now), {"have": len(acts), "since": None if g["go"] is None else now - g["go"], "events": shown(json.loads(g["events"]), tick_now(g, now))}
            if b.get("end") is True:
                if t >= R.TICKS - 2:
                    out.update(finished=True, complete=1, result=close_game(c, g, R.TICKS))
                elif g["mode"] == "practice" or p["admin"]:
                    out.update(finished=True, complete=0, result=close_game(c, g, max(0, t)))
                else:
                    raise Oops("The contest runs until 31 December.", 409)
            c.execute("COMMIT")
            return out
        if path.startswith("/api/admin/"):
            self.admin(c)
            return self.panel(c, method, path[11:], b, p)
        raise Oops("Not found.", 404)

    def start(self, c, p, mode):
        if mode not in ("practice", "contest"):
            raise Oops("Unknown game.")
        sweep(c)
        c.execute("BEGIN IMMEDIATE")
        now, contest = time.time(), contest_now(c)
        official, events = 0, None
        if mode == "contest":
            if not contest["on"]:
                raise Oops("The contest is not open yet.", 409)
            if not p["admin"]:
                official = 1
                if c.execute("SELECT 1 FROM games WHERE player=? AND official=1 AND contest=?", (p["id"], contest["n"])).fetchone():
                    raise Oops("You have already played the contest. You can still practise.", 409)
            events = setting(c, "contest_events")
        for g in c.execute("SELECT * FROM games WHERE player=? AND finished IS NULL", (p["id"],)).fetchall():
            if g["official"]:
                raise Oops("Your contest game is still running. Go back to it first.", 409)
            g = start_clock(c, g, now)
            close_game(c, g, max(0, tick_now(g, now)))
        gid = c.execute("INSERT INTO games(player,mode,official,contest,events,created,rules) VALUES(?,?,?,?,?,?,?)",
                        (p["id"], mode, official, contest["n"] if mode == "contest" else None, json.dumps(events or R.crises()), now, RULES)).lastrowid
        note(c, p["id"], "started a game", mode)
        g = c.execute("SELECT * FROM games WHERE id=?", (gid,)).fetchone()
        c.execute("COMMIT")
        return view(g, now)

    def erase(self, c, pid):
        c.execute("BEGIN IMMEDIATE")
        for q in ("DELETE FROM games WHERE player=?", "DELETE FROM sessions WHERE player=?", "DELETE FROM log WHERE player=?", "DELETE FROM feedback WHERE player=?", "DELETE FROM players WHERE id=?"):
            c.execute(q, (pid,))
        c.execute("COMMIT")

    def panel(self, c, method, what, b, me):
        if (method, what) == ("GET", "players"):
            sweep(c)
            rows = c.execute("SELECT p.*,(SELECT COUNT(*) FROM games g WHERE g.player=p.id AND g.mode='practice') practised,"
                             f"(SELECT MAX(profit) FROM games g WHERE g.player=p.id AND g.rules={RULES} AND g.mode='practice' AND g.complete=1) best,"
                             f"(SELECT profit FROM games g WHERE g.player=p.id AND g.rules={RULES} AND g.official=1 AND g.complete=1 ORDER BY id DESC LIMIT 1) contest,"
                             "(SELECT COUNT(*) FROM games g WHERE g.player=p.id AND g.finished IS NULL) playing FROM players p ORDER BY p.id DESC").fetchall()
            keep = ("id", "linkedin", "show_li", "email", "first", "last", "birth", "gender", "field", "university", "level", "status", "admin", "created", "seen", "practised", "best", "contest", "playing")
            contest = contest_now(c)
            return {"backup": setting(c, "backup"), "players": [{k: r[k] for k in keep} for r in rows], "auto": setting(c, "auto", False), "contest": contest, "you": me["id"], "fields": FIELDS, "levels": LEVELS}
        if (method, what) == ("GET", "feedback"):
            return {"feedback": [dict(r) for r in c.execute("SELECT f.*,p.first,p.last,p.field FROM feedback f JOIN players p ON p.id=f.player ORDER BY f.id DESC LIMIT 500")]}
        if (method, what) == ("GET", "log"):
            rows = c.execute("SELECT l.at,l.what,l.detail,l.player,p.first,p.last FROM log l LEFT JOIN players p ON p.id=l.player ORDER BY l.id DESC LIMIT 300").fetchall()
            return {"log": [dict(r) for r in rows]}
        if method == "POST" and what in ("player", "game", "decide", "reset-link", "delete", "auto", "contest", "edit", "role", "retry", "delete-game"):
            if what == "auto":
                put(c, "auto", b.get("on") is True)
                return {"ok": True}
            if what == "contest":
                k = contest_now(c)
                k.pop("on")
                if b.get("new") is True:                         # a new contest: new crises, everybody may play once more
                    k = {"open": False, "n": k["n"] + 1, "from": None, "to": None}
                    put(c, "contest_events", R.crises())
                elif "from" in b:                                # opens and closes by itself
                    a, z = b["from"], b.get("to")
                    if a is not None and not (isinstance(a, (int, float)) and isinstance(z, (int, float)) and a < z and z > time.time()):
                        raise Oops("The end must be after the start, and in the future.")
                    k.update({"from": a, "to": z if a is not None else None, "open": False})
                else:
                    k["open"] = b.get("open") is True
                    if not k["open"]:
                        k["from"] = k["to"] = None
                if k["n"] == 0:
                    k["n"] = 1
                    put(c, "contest_events", R.crises())
                put(c, "contest", k)
                note(c, me["id"], "contest", f"number {k['n']}, {'open' if k['open'] else 'closed'}")
                return {"ok": True, "contest": k}
            pid = b.get("id") if type(b.get("id")) is int else 0
            if what == "delete-game":
                g = c.execute("SELECT * FROM games WHERE id=?", (pid,)).fetchone()
                if not g:
                    raise Oops("Game not found.", 404)
                c.execute("DELETE FROM games WHERE id=?", (pid,))
                note(c, g["player"], "a game was deleted", f"{g['mode']}, earned {round(g['profit'] or 0)}k, by {me['first']}")
                return {"ok": True}
            if what == "game":
                g = c.execute("SELECT * FROM games WHERE id=?", (pid,)).fetchone()
                if not g:
                    raise Oops("Game not found.", 404)
                return {"actions": json.loads(g["actions"]), "events": json.loads(g["events"]), "result": json.loads(g["result"]) if g["result"] else None}
            q = c.execute("SELECT * FROM players WHERE id=?", (pid,)).fetchone()
            if not q:
                raise Oops("Player not found.", 404)
            if what == "player":
                return {"games": [{k: g[k] for k in ("id", "mode", "official", "created", "finished", "complete", "tick", "profit")} | {"actions": len(json.loads(g["actions"]))}
                                  for g in c.execute("SELECT * FROM games WHERE player=? ORDER BY id DESC LIMIT 300", (pid,))],
                        "log": [dict(r) for r in c.execute("SELECT at,what,detail FROM log WHERE player=? ORDER BY id DESC LIMIT 300", (pid,))]}
            if q["id"] == me["id"] and what in ("decide", "delete", "role"):
                raise Oops("You cannot do this to your own account.")
            if what == "decide":
                if b.get("status") not in ("approved", "rejected", "waiting"):
                    raise Oops("Unknown answer.")
                c.execute("UPDATE players SET status=? WHERE id=?", (b["status"], pid))
                note(c, pid, b["status"], f"by {me['first']}")
                return {"ok": True}
            if what == "edit":
                email = str(b.get("email", "")).strip()
                if len(email) > 120 or not EMAIL.fullmatch(email):
                    raise Oops("Please enter a correct email address.")
                try:
                    c.execute("UPDATE players SET first=?,last=?,field=?,university=?,level=?,linkedin=?,show_li=?,email=? WHERE id=?", (*details(b), email, pid))
                except sqlite3.IntegrityError:
                    raise Oops("Another account has this email.", 409)
                note(c, pid, "details changed", f"by {me['first']}")
                return {"ok": True}
            if what == "role":
                on = b.get("admin") is True
                c.execute("UPDATE players SET admin=?,status=CASE WHEN ? THEN 'approved' ELSE status END WHERE id=?", (int(on), on, pid))
                note(c, pid, "is an admin now" if on else "is no admin any more", f"by {me['first']}")
                return {"ok": True}
            if what == "retry":                              # the contest game stays in the log but does not count
                n = c.execute("UPDATE games SET official=0 WHERE player=? AND official=1 AND contest=?", (pid, setting(c, "contest", {"n": 0})["n"])).rowcount
                if not n:
                    raise Oops("This player has not played the contest.", 409)
                note(c, pid, "may play the contest again", f"by {me['first']}")
                return {"ok": True}
            if what == "reset-link":
                t = secrets.token_urlsafe(24)
                c.execute("UPDATE players SET reset=?,reset_until=? WHERE id=?", (token_id(t), time.time() + 86400, pid))
                note(c, pid, "password link made", f"by {me['first']}")
                return {"token": t}
            self.erase(c, pid)
            return {"ok": True}
        raise Oops("Not found.", 404)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path.startswith("/api/"):
            return self.handle_api("GET")
        path = path.rstrip("/") or "/"
        if path in PAGES:
            name, kind = PAGES[path]
            with open(os.path.join(HERE, name), "rb") as f:
                return self.send(200, f.read(), kind)
        self.send(404, b"Not found", "text/plain")

    def do_POST(self):
        self.handle_api("POST")


def export_text(c):
    f = io.StringIO()
    w = csv.writer(f)
    w.writerow(["first", "last", "email", "birth date", "gender", "field", "university", "level", "status", "signed up",
                "game", "official", "started", "complete", "profit (thousand euro)", "invested", "earned", "served", "actions"])
    day = lambda t: time.strftime("%Y-%m-%d %H:%M", time.localtime(t)) if t else ""
    for p in c.execute("SELECT * FROM players ORDER BY id").fetchall():
        who = [p[k] for k in ("first", "last", "email", "birth", "gender", "field", "university", "level", "status")] + [day(p["created"])]
        who = ["'" + v if isinstance(v, str) and v[:1] in "=+-@" else v for v in who]       # stop spreadsheets from running text as a formula
        games = c.execute("SELECT * FROM games WHERE player=? AND finished IS NOT NULL ORDER BY id", (p["id"],)).fetchall()
        for g in games or [None]:
            if g is None:
                w.writerow(who)
                continue
            r = json.loads(g["result"])
            w.writerow(who + [g["mode"], g["official"], day(g["created"]), g["complete"], round(r["profit"], 1), round(r["invested"], 1), round(r["income"], 1),
                              round(r["served"], 3), len(json.loads(g["actions"]))])
    return f.getvalue()


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"          # on Windows this would let two servers share a port
    request_queue_size = 128


def main():
    a = argparse.ArgumentParser(description="Milan 2030")
    a.add_argument("--port", type=int, default=8000)
    a.add_argument("--lan", action="store_true")
    a.add_argument("--export", metavar="FILE")
    a.add_argument("--make-admin", metavar="EMAIL")
    a.add_argument("--delete-all", action="store_true")
    o = a.parse_args()
    setup()
    c = db()
    if o.export:
        with open(o.export, "w", newline="", encoding="utf-8-sig") as f:
            f.write(export_text(c))
        return print("Saved", o.export)
    if o.make_admin:
        n = c.execute("UPDATE players SET admin=1,status='approved' WHERE email=?", (o.make_admin.strip(),)).rowcount
        return print("Done. This player is an admin now." if n else "No player with that email. Sign up in the game first.")
    if o.delete_all:
        if input("Erase all players and results? Type yes: ").strip().lower() == "yes":
            c.executescript("DELETE FROM games;DELETE FROM sessions;DELETE FROM log;DELETE FROM players;DELETE FROM settings;VACUUM;")
            print("Erased.")
        return
    c.execute("PRAGMA journal_mode=WAL")
    c.close()
    try:
        s = Server(("0.0.0.0" if o.lan else "127.0.0.1", o.port), Web)
    except OSError:
        return print(f"Port {o.port} is busy. Try: python server.py --port {o.port + 1}")
    print(f"Milan 2030 is running: http://localhost:{o.port}   (Ctrl+C stops it)")
    try:
        s.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
