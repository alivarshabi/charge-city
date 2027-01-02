"""Makes the two guides (PDF, English and Italian) with fresh pictures of the game. Needs Playwright.
Run: python3 make-guide.py [folder with three.js, for a computer without internet]"""
import base64, json, os, sqlite3, subprocess, sys, tempfile, time
from playwright.sync_api import sync_playwright

HERE, PORT = os.path.dirname(os.path.abspath(__file__)), "8095"
THREE = sys.argv[1] if len(sys.argv) > 1 else None
FONT = sys.argv[2] if len(sys.argv) > 2 else None

# page: (kicker, title, [bullets], picture); [[n]] in a bullet is the number of a mark in the picture
TEXT = {
 "en": {"sub": "How to play", "tag": "Run Milan's electric car chargers for one year.", "facts": [["15 minutes", "3 to plan, then 1 for each month"], ["€2.00M", "your budget on the first day"], ["11 areas", "each with its own people"]], "goal": "The player who earned the most on 31 December 2030 wins.", "note": "Play on a laptop, or on an iPad held sideways. Practice as often as you want. The contest can be played only once.", "by": "Made by Ali Varshabi", "shot": "Example pictures from the game. Your numbers will be different.",
  "pages": [
   ["The screen", "What you see", ["[[1]] The date, and whether it is a weekday, a night or a weekend.", "[[2]] The time that is left. The clock never stops, also when you close the page.", "[[3]] Your money: starting budget, what you invested, what you earned and what you have now. The last three change all the time.", "[[4]] An area. Green is ahead of the city, yellow is near the average, red is behind. −73 means that you miss 73 drivers there every day. The coloured numbers count your chargers: blue AC, dark DC.", "[[5]] The four views: map, dashboard, ranking, news."], "year"],
   ["The first 3 minutes", "Plan before the year starts", ["Your budget is cut at the start. You have €2.00M and it is not enough for the whole city.", "[[1]] Tap an area to see its people. Begin where many people need a charge.", "Build now and you earn from the first day. A charger that you remove in this time gives all its money back.", "[[2]] Ready? Start the year. After 3 minutes it starts by itself."], "plan"],
   ["An area", "Look at the people first", ["Tap an area on the map, for example San Siro.", "[[1]] Who is here, how many they are and how long they stay.", "[[2]] How many want a charge today and how many got it. “Too slow” means that they left before the battery was full.", "Long stay: a slow and cheap AC charger is enough. Short stay: only a fast DC charger helps."], "area"],
   ["Build and remove", "One number for each charger", ["[[1]] The price, and what the driver pays you for one kWh.", "[[2]] Write how many chargers you want here, or use − and +. Hold the button to go faster.", "[[3]] The line shows what you pay or get back, and what is left.", "[[4]] Nothing happens before you press Confirm. Undo takes your changes back.", "Remove a charger during the year and you get half its price back."], "build"],
   ["Dashboard", "The whole city in one table", ["[[1]] The dashboard shows every area with its chargers. The weakest areas are at the top.", "[[2]] Tap a row to open that area.", "“Missed a day” is the number of drivers who did not get a charge.", "Below the table you see what you earned and invested in each month."], "dash"],
   ["Ranking", "All players, live", ["[[1]] Choose the contest or the practice games.", "[[2]] Players, or universities: the average of their three best players.", "[[3]] Some players show their LinkedIn. You can switch it on in your profile.", "A red point means that the player is playing now."], "rank"],
   ["News", "The city changes", ["[[1]] The news tells you what happens. Some news come two weeks before, so you can prepare.", "Possible events: a sports event, a rival, roadworks, a power cut, holidays, electric taxis, a flood, a state bonus, metro strikes and Christmas shopping.", "Every practice game is different. In the contest everybody gets the same events.", "At the end of each month you read what you earned."], "news"],
   ["Your menu", "Settings and account", ["[[1]] The person at the top right opens the menu.", "Dark mode, city sound and news voice: switch them on or off.", "Language: English or Italian, also during the game.", "How to play opens the short rules. End this game stops a practice game; it does not count in the ranking. Log out: your game goes on without you.", "Outside a game you also find your results, the ranking, your profile and the city data."], "menu"],
   ["Good advice", "Before you play", ["Study the Excel file with the city data: prices, areas and drivers.", "Spend your money. Money that waits earns nothing.", "Spend what you earn too. Good players build all year.", "Do not use one charger type everywhere. People are different.", "Look at the red areas, and at the number of drivers you miss.", "Do not remove chargers without a good reason. You lose half the price."], None]]},
 "it": {"sub": "Come si gioca", "tag": "Gestisci per un anno le colonnine di Milano.", "facts": [["15 minuti", "3 per pianificare, poi 1 per ogni mese"], ["€2.00M", "il tuo budget il primo giorno"], ["11 zone", "ognuna con le sue persone"]], "goal": "Vince chi ha guadagnato di più al 31 dicembre 2030.", "note": "Gioca con un computer portatile o con un iPad in orizzontale. Puoi allenarti quanto vuoi. La gara si gioca una sola volta.", "by": "Creato da Ali Varshabi", "shot": "Immagini di esempio dal gioco. I tuoi numeri saranno diversi.",
  "pages": [
   ["Lo schermo", "Che cosa vedi", ["[[1]] La data, e se è un giorno feriale, notte o fine settimana.", "[[2]] Il tempo che resta. Non si ferma mai, nemmeno se chiudi la pagina.", "[[3]] I tuoi soldi: budget iniziale, investito, guadagnato e soldi ora. Gli ultimi tre cambiano di continuo.", "[[4]] Una zona. Verde è avanti rispetto alla città, giallo è vicino alla media, rosso è indietro. −73 significa che lì perdi 73 automobilisti ogni giorno. I numeri colorati contano le tue colonnine: blu AC, scuro DC.", "[[5]] Le quattro viste: mappa, dashboard, classifica, notizie."], "year"],
   ["I primi 3 minuti", "Pianifica prima dell'inizio dell'anno", ["All'inizio il budget viene tagliato. Hai €2.00M e non bastano per tutta la città.", "[[1]] Tocca una zona per vedere le sue persone. Comincia dove molti hanno bisogno di ricaricare.", "Se costruisci ora, guadagni dal primo giorno. Una colonnina tolta in questa fase restituisce tutto il suo prezzo.", "[[2]] Pronto? Inizia l'anno. Dopo 3 minuti parte da solo."], "plan"],
   ["Una zona", "Prima guarda le persone", ["Tocca una zona sulla mappa, per esempio San Siro.", "[[1]] Chi c'è, quante persone sono e quanto restano.", "[[2]] Quanti vogliono ricaricare oggi e quanti ci sono riusciti. “Lento” significa che sono andati via prima di finire.", "Sosta lunga: basta una colonnina AC, lenta ed economica. Sosta breve: serve una colonnina DC veloce."], "area"],
   ["Costruire e togliere", "Un numero per ogni colonnina", ["[[1]] Il prezzo, e quanto ti paga chi ricarica per un kWh.", "[[2]] Scrivi quante colonnine vuoi qui, oppure usa − e +. Tieni premuto per andare più veloce.", "[[3]] La riga mostra quanto paghi o recuperi, e quanto resta.", "[[4]] Non succede nulla finché non premi Conferma. Annulla cancella le modifiche.", "Se togli una colonnina durante l'anno, recuperi metà del prezzo."], "build"],
   ["Dashboard", "Tutta la città in una tabella", ["[[1]] La dashboard mostra ogni zona con le sue colonnine. Le zone più deboli sono in alto.", "[[2]] Tocca una riga per aprire quella zona.", "“Persi al giorno” è il numero di automobilisti che non hanno ricaricato.", "Sotto la tabella vedi quanto hai guadagnato e investito ogni mese."], "dash"],
   ["Classifica", "Tutti i giocatori, in diretta", ["[[1]] Scegli la gara o gli allenamenti.", "[[2]] Giocatori, oppure università: la media dei loro tre migliori giocatori.", "[[3]] Alcuni giocatori mostrano il loro LinkedIn. Puoi attivarlo nel tuo profilo.", "Un punto rosso significa che il giocatore sta giocando ora."], "rank"],
   ["Notizie", "La città cambia", ["[[1]] Le notizie ti dicono che cosa succede. Alcune arrivano due settimane prima, così puoi prepararti.", "Eventi possibili: un evento sportivo, un concorrente, lavori stradali, un blackout, le vacanze, i taxi elettrici, un'alluvione, un bonus statale, scioperi della metro e lo shopping di Natale.", "Ogni allenamento è diverso. Nella gara tutti hanno gli stessi eventi.", "Alla fine di ogni mese leggi quanto hai guadagnato."], "news"],
   ["Il tuo menu", "Impostazioni e account", ["[[1]] L'omino in alto a destra apre il menu.", "Modalità scura, suono della città e voce delle notizie: puoi attivarli o spegnerli.", "Lingua: inglese o italiano, anche durante la partita.", "Come si gioca apre le regole brevi. Termina la partita ferma un allenamento, che non conta in classifica. Esci: la partita continua senza di te.", "Fuori dalla partita trovi anche i risultati, la classifica, il profilo e i dati della città."], "menu"],
   ["Buoni consigli", "Prima di giocare", ["Studia il file Excel con i dati della città: prezzi, zone e automobilisti.", "Spendi i tuoi soldi. I soldi fermi non guadagnano.", "Spendi anche quello che guadagni. I bravi giocatori costruiscono tutto l'anno.", "Non usare un solo tipo di colonnina ovunque. Le persone sono diverse.", "Guarda le zone rosse e il numero di automobilisti che perdi.", "Non togliere colonnine senza un buon motivo. Perdi metà del prezzo."], None]]}}

CSS = """@page{size:297mm 167mm;margin:0}*{box-sizing:border-box}body{margin:0;font:15.5px/1.5 Lexend,sans-serif;color:#1b2430;-webkit-print-color-adjust:exact}section{width:297mm;height:167mm;padding:13mm 14mm 11mm;page-break-after:always;position:relative;overflow:hidden;background:#fff}
h1{margin:0;font-size:33px;line-height:1.15;font-weight:700}.k{color:#23805a;font-weight:600;font-size:15px;margin-bottom:3px}.b{display:grid;grid-template-columns:minmax(74mm,1fr) auto;gap:9mm;margin-top:6mm;align-items:start}ul{list-style:none;margin:0;padding:0;display:grid;gap:9px}li{display:grid;grid-template-columns:24px 1fr;gap:9px;font-size:14.5px;line-height:1.45}li i,.m{font-style:normal;font-weight:700;font-size:12.5px;width:22px;height:22px;border-radius:50%;display:grid;place-items:center;background:#ffc400;color:#1b2430}li s{width:7px;height:7px;border-radius:50%;background:#c3ccd4;margin:7px 0 0 8px}
.p{position:relative;line-height:0;border-radius:10px;overflow:hidden;border:1px solid #dbe1e6}.p img{display:block;max-width:186mm;max-height:112mm}.m{position:absolute;transform:translate(-50%,-50%);width:27px;height:27px;font-size:15px;box-shadow:0 0 0 3px #fff}footer{position:absolute;left:14mm;right:14mm;bottom:6mm;display:flex;justify-content:space-between;font-size:11px;color:#6a7683}
.c{padding:0;background:#16202c;color:#fff}.c img{position:absolute;right:0;top:0;height:100%;width:62%;object-fit:cover}.c .g{position:absolute;inset:0;background:linear-gradient(90deg,#16202c 0 39%,#16202c00 62%)}.c .t{position:absolute;left:16mm;top:20mm;width:112mm}.c h1{font-size:62px;color:#7fd6ab}.c h2{margin:4px 0 0;font-size:27px;font-weight:600}.c p{font-size:16px;color:#d5dfe7;margin:12px 0 0}.f{display:grid;gap:11px;margin-top:24px}.f b{font-size:21px;display:block;line-height:1.2}.f span{font-size:14px;color:#b9c8d5}
.a{display:grid;grid-template-columns:repeat(3,1fr);gap:7mm;margin-top:11mm}.a div{background:#f2f5f7;border-radius:12px;padding:7mm 6mm;font-size:16px;line-height:1.45;min-height:43mm}.a b{display:block;color:#23805a;font-size:26px;margin-bottom:6px}"""


def shoot(b, lang, db, url):
    """Play a part of a game and take the pictures. A mark is the centre of an element, in percent of the picture."""
    g = b.new_context(viewport={"width": 1366, "height": 690}, screen={"width": 1366, "height": 768}, device_scale_factor=1.6).new_page()
    if THREE:
        g.route("**/three@0.170.0/**", lambda r: r.fulfill(path=os.path.join(THREE, r.request.url.split("three@0.170.0/")[1]), content_type="text/javascript"))
    if FONT:
        g.route("**/fonts.googleapis.com/**", lambda r: r.fulfill(body="@font-face{font-family:Lexend;font-weight:100 900;src:url(https://fonts.gstatic.com/l.woff2)}", content_type="text/css"))
        g.route("**/fonts.gstatic.com/**", lambda r: r.fulfill(path=FONT, content_type="font/woff2", headers={"access-control-allow-origin": "*"}))
    g.add_init_script("localStorage.setItem('milan.lang','\"%s\"');localStorage.setItem('milan.how','true');localStorage.setItem('milan.coached','true')" % lang)
    out = {}

    def q(s, *a):
        c = sqlite3.connect(db, timeout=20); r = c.execute(s, a).fetchall(); c.commit(); c.close(); return r

    def pic(name, *marks, cut=(0, 0, 1366, 690)):
        g.wait_for_timeout(900)
        if g.evaluate("demo.G?.stage") == "year":          # by day
            g.wait_for_function("(p=>p>1.5&&p<10)((Date.now()-demo.G.t0)/1000%28)", timeout=60000, polling=100)
        x0, y0, wd, ht = cut
        at = [g.evaluate("([s,x,y])=>{const r=document.querySelector(s).getBoundingClientRect();return[(r.left+r.width*x)/1,(r.top+r.height*y)/1]}", [s, x, y]) for s, x, y in marks]
        at = [((a - x0) / wd * 100, (c - y0) / ht * 100) for a, c in at]
        out[name] = (base64.b64encode(g.screenshot(type="jpeg", quality=86, clip={"x": x0, "y": y0, "width": wd, "height": ht})).decode(), at)

    g.goto(url); g.wait_for_selector("#up", timeout=90000)
    g.evaluate("()=>{for(const q of['#gate','#top','#tags'])document.querySelector(q).style.visibility='hidden'}"); g.evaluate("demo.cam(1,1,36)"); pic("cover"); g.reload(); g.wait_for_selector("#up", timeout=90000)
    g.evaluate("d=>fetch('/api/register',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)})", {"first": "Example", "last": "Player", "email": lang + "@example.com", "birth": "2000-02-03", "gender": "Man", "field": "Mobility Engineering", "university": "Politecnico di Milano", "level": "Master", "password": "longenough", "password2": "longenough", "agree": True})
    g.wait_for_timeout(500); q("UPDATE players SET status='approved'"); names = [("Giulia", "Politecnico di Milano", 2310), ("Marco", "Università Bocconi", 2140), ("Sara", "Politecnico di Torino", 1980), ("Luca", "Politecnico di Milano", 1760), ("Emma", "Università Bocconi", 1420)]
    for n, (first, uni, v) in enumerate(names):              # invented players for the picture of the ranking
        q("INSERT OR IGNORE INTO players(email,first,last,birth,gender,field,university,level,salt,pw,status,created,seen,linkedin,show_li) VALUES(?,?,'Example','2000-01-01','Woman','Mobility Engineering',?,'Master','','','approved',?,?,?,1)", f"{first}@example.com", first, uni, time.time(), time.time(), "example" if n % 2 == 0 else "")
        q("INSERT INTO games(player,mode,official,events,actions,created,go,tick,finished,complete,profit,result,rules) SELECT id,'practice',0,'[]','[]',?,?,720,?,1,?,'{}',2 FROM players WHERE email=? AND NOT EXISTS(SELECT 1 FROM games g WHERE g.player=players.id)", time.time(), time.time(), time.time(), v, f"{first}@example.com")
    g.reload(); g.click("#prac", timeout=90000); g.wait_for_selector("#news h2")
    pic("plan", (".tag:nth-child(7)", -.25, .5), ("#next", .5, -.3)); g.click("#nx")
    for i, k, n in ((0, 0, 24), (0, 2, 6), (0, 4, 1), (1, 0, 20), (1, 4, 2), (2, 0, 16), (3, 0, 12), (4, 0, 10), (5, 0, 14), (5, 2, 2), (6, 0, 12), (7, 0, 14), (8, 0, 20), (8, 1, 2), (9, 0, 3), (10, 4, 1)):
        g.evaluate(f"demo.open({i})"); g.fill(f"#n{k}", str(n)); g.click("#buy")
    g.click("#shut"); g.evaluate("document.querySelector('#next').click()"); g.wait_for_function("demo.G.stage==='year'", timeout=20000)
    gid = g.evaluate("demo.G.id")
    for _ in range(2):
        q("UPDATE games SET go=go-110 WHERE id=?", gid); g.evaluate("demo.G.t0-=110000"); g.wait_for_timeout(12500)
    g.wait_for_function("(Date.now()-demo.G.t0)/1000%28<6", timeout=60000, polling=100); g.wait_for_timeout(1500)
    if g.locator("#nx").count() and g.is_visible("#nx"): g.click("#nx")
    pic("year", ("#hud .box:nth-child(1)", .5, 1.12), ("#hud .box:nth-child(2)", .5, 1.12), ("#cash", .5, 1.12), (".tag:nth-child(5)", .5, 2.2), ("#nav", -.05, .5))
    g.evaluate("demo.open(6)"); g.wait_for_timeout(900)
    pic("area", (".ppl>div:nth-child(2)", -.068, .5), ("#chd", -.16, .5), cut=(520, 0, 846, 690))
    g.fill("#n0", "20"); g.click('.ch[data-k="4"] [data-d="1"]')
    pic("build", (".hd span:nth-child(2)", .3, .5), ('.ch[data-k="0"]', 1.037, .5), ("#msg", -.062, .5), ("#buy", 1.048, .5), cut=(520, 0, 846, 690)); g.click("#undo"); g.click("#shut")
    g.click("[data-t=dash]"); pic("dash", (".mat thead th", -.24, .6), ("tr[data-p]:nth-child(3)", -.036, .5)); g.click("[data-t=rank]"); g.wait_for_timeout(600); pic("rank", ("[data-b=practice]", .1, .5), ("[data-v=unis]", .1, .5), (".lia", 1.9, .5), cut=(150, 0, 1066, 540))
    g.click("[data-t=inbox]"); pic("news", (".msg", -.022, .5)); g.click("[data-t=map]"); g.click("#meBtn"); pic("menu", ("#meBtn", -.15, 1.05), cut=(700, 0, 666, 540))
    g.context.close(); return out


def html(lang, pics):
    T, out = TEXT[lang], []
    out.append(f'<section class="c"><img src="data:image/jpeg;base64,{pics["cover"][0]}"><div class="g"></div><div class="t"><h1>Milan 2030</h1><h2>{T["sub"]}</h2><p>{T["tag"]}</p><div class="f">' + "".join(f"<div><b>{a}</b><span>{b}</span></div>" for a, b in T["facts"]) + f'</div><p><b>{T["goal"]}</b></p><p>{T["note"]}</p></div></section>')
    for n, (k, h, li, p) in enumerate(T["pages"], 2):
        foot = f'<footer><span>{T["by"]} · alivarshabi.pythonanywhere.com</span><span>{T["shot"] + "  " if p else ""}{n}</span></footer>'
        if not p:
            out.append(f'<section><div class="k">{k}</div><h1>{h}</h1><div class="a">' + "".join(f"<div><b>{i}</b>{x}</div>" for i, x in enumerate(li, 1)) + f"</div>{foot}</section>"); continue
        img, at = pics[p]
        items = "".join(f"<li><i>{x[2]}</i><span>{x[6:]}</span></li>" if x.startswith("[[") else f"<li><s></s><span>{x}</span></li>" for x in li)
        out.append(f'<section><div class="k">{k}</div><h1>{h}</h1><div class="b"><ul>{items}</ul><div class="p"><img src="data:image/jpeg;base64,{img}">' + "".join(f'<span class="m" style="left:{x}%;top:{y}%">{i}</span>' for i, (x, y) in enumerate(at, 1)) + f"</div></div>{foot}</section>")
    font = f"@font-face{{font-family:Lexend;font-weight:100 900;src:url(data:font/woff2;base64,{base64.b64encode(open(FONT, 'rb').read()).decode()})}}" if FONT else "@import url(https://fonts.googleapis.com/css2?family=Lexend:wght@400;600;700&display=swap);"
    return f'<!DOCTYPE html><html lang="{lang}"><meta charset="utf-8"><title>Milan 2030: {T["sub"]}</title><style>{font}{CSS}</style>' + "".join(out)


with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    db = os.path.join(tmp, "guide.db")
    server = subprocess.Popen([sys.executable, os.path.join(HERE, "server.py"), "--port", PORT], env=dict(os.environ, CHARGE_DB=db), stdout=subprocess.DEVNULL)
    try:
        time.sleep(2)
        b = pw.chromium.launch(args=["--no-proxy-server", "--use-gl=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])
        for lang in ("en", "it"):
            page = b.new_page(); page.set_content(html(lang, shoot(b, lang, db, f"http://localhost:{PORT}/"))); page.wait_for_timeout(800)
            page.pdf(path=os.path.join(HERE, f"milan-2030-guide-{lang}.pdf"), prefer_css_page_size=True, print_background=True); print("made", lang, flush=True)
    finally:
        server.kill()
