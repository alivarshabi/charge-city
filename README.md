# Charge City

A web game about placing electric car chargers. Everything in it is synthetic: the city, the demand and the numbers.

## Milan 2030 (prototype)

The next version of the game, at `/demo`: run Milan's chargers for one year on a 3D map. Files: `milan.html` (page) and `milan-model.js` (rules). The map is the real shape of Milan's 9 Municipi (City of Milan open data, CC BY). Residents and jobs are official figures; students, travellers and electric cars are estimates; driver behaviour, market share, parking places and the size of the crises are invented. Every source is named in `milan-model.js` and in the game.

## Start

You need Python 3.9 or newer. Nothing else to install.

- Windows: double-click `start-windows.bat`
- Mac: run `sh start-mac.command` in this folder
- Any system: `python server.py`

Then open http://localhost:8000. That address works only on your own computer.

## Put it online with a permanent link (free)

GitHub stores the code, but GitHub Pages cannot run it, because the game needs a Python server. PythonAnywhere can.

1. Create a free Beginner account at https://www.pythonanywhere.com. Your username becomes part of the link.
2. Open **Consoles**, start **Bash**, and run:

   ```
   git clone https://github.com/alivarshabi/charge-city.git
   ```

3. Open **Web**, choose **Add a new web app**, then **Manual configuration**, and pick the newest Python version.
4. On the Web page, open the **WSGI configuration file**. Delete everything in it and paste (use your own PythonAnywhere name):

   ```python
   import sys
   sys.path.insert(0, "/home/YOUR-USERNAME/charge-city")
   from hosting import application
   ```

5. Save, go back to **Web**, turn on **Force HTTPS** and press **Reload**.

The game is now at `https://YOUR-USERNAME.pythonanywhere.com`. On the free plan the web app stops after one month unless you renew it on the Web page.

To update the game later: `cd ~/charge-city && git pull` in the Bash console, then **Reload**. Players and scores are kept.
To save results: `cd ~/charge-city && python3 server.py --export results.csv`, then download the file under **Files**.

## Or share it from your own computer

Keep the game running, then open a second window:

- Windows: double-click `share-windows.bat` (it installs cloudflared the first time)
- Mac: `brew install cloudflared`, then `sh share-mac.command`

It prints an address like `https://some-words.trycloudflare.com`. Send that one.

- The link works while your computer is on, awake and both windows are open.
- The link is different every time you start it.
- Cloudflare offers these links for testing. For a real event, move the game to a server.

Same Wi-Fi only, without Cloudflare: `python server.py --lan`, then share `http://YOUR-IP:8000`.

## Results

- `python server.py --export results.csv` saves scores, planning time and feedback.
- `python server.py --new-password NAME` if a player forgets a password.
- `python server.py --delete-all` erases everybody.

Accounts are stored in `players.db` in this folder. Passwords are stored hashed. Do not share that file.

## Change the game

- Time limits: `YEAR_SECONDS` in `server.py`
- Prices, budget and cost weights: top of `engine.py`. The prices are also at the top of the script in `index.html`, so change both.
