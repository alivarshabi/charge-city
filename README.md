# Milan 2030

A web game about electric car chargers. You run a charging company in Milan for one year: 3 minutes to plan, then one minute for each month. The player who earns the most wins. It is made for a laptop, a computer or an iPad held sideways, in English and Italian.

- 3D map with the real borders of Milan's 9 Municipi, plus Bovisa and Linate
- Accounts that an admin approves, practice games, one contest game per player, live ranking
- Every action is logged, and the server plays each game again with its own rules, so results cannot be made up

Residents, jobs and borders: City of Milan open data (CC BY). Students, travellers and electric cars are estimates. Driver behaviour, market share and all crises are invented. Every source is named in `milan-model.js` and in the game.

## Start

You need Python 3.9 or newer. Nothing else to install.

- Windows: double-click `start-windows.bat`
- Mac: run `sh start-mac.command` in this folder
- Any system: `python server.py`

Open http://localhost:8000 and create an account. Then make yourself the admin: `python server.py --make-admin YOUR@EMAIL`. The admin panel is at `/admin`.

## Put it online (PythonAnywhere)

1. Create an account at https://www.pythonanywhere.com and run in a Bash console: `git clone https://github.com/alivarshabi/charge-city.git`
2. **Web**, **Add a new web app**, **Manual configuration**, newest Python version.
3. Replace everything in the **WSGI configuration file** (use your own name):

   ```python
   import sys
   sys.path.insert(0, "/home/YOUR-USERNAME/charge-city")
   from hosting import application
   ```

4. Turn on **Force HTTPS** and press **Reload**. On the free plan the app stops after one month unless you renew it on the Web page.

Update: `cd ~/charge-city && git pull`, then **Reload** on the Web page. Players and results are kept.

## Files

| File | What it is |
|---|---|
| `milan.html` | the game |
| `admin.html` | the admin panel |
| `milan-lang.js` | the texts in Italian |
| `preview.png` | the picture that LinkedIn shows with the link |
| `milan-model.js` | rules and data for the page |
| `rules.py` | the same rules for the server, and the crises |
| `server.py`, `hosting.py` | server for your computer, and for a web host |
| `milan-2030-data.xlsx` | the facts from the game for players who want to prepare |
| `milan-2030-guide-en.pdf`, `milan-2030-guide-it.pdf` | the guide for players |
| `make-guide.py` | makes the two guides again after a change of the game (needs Playwright) |
| `test_rules.py` | checks that both rule files agree (needs Node.js) |

If you change a number, change it in `milan-model.js` and `rules.py`, then run `python3 test_rules.py`.

## Players' data

Accounts and games are in `milan.db` in this folder. Passwords are stored hashed. Never upload this file. Players can delete their account themselves; admins can export everything as CSV in the panel or with `python server.py --export players.csv`. `python server.py --delete-all` erases everybody.
