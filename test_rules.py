"""Checks that rules.py (server) and milan-model.js (page) give the same result. Needs Node.js: python3 test_rules.py"""
import json, random, subprocess
import rules as R

JS = """const M=require('./milan-model.js');const t=JSON.parse(require('fs').readFileSync(0));console.log(JSON.stringify(t.map(([ev,ac])=>{
const s=M.create(ev);let a=0;while(a<ac.length&&ac[a][0]<0)M.act(s,ac[a++]);s.live=true;for(let i=0;i<M.TICKS;i++){while(a<ac.length&&ac[a][0]<=i)M.act(s,ac[a++]);M.step(s)}
return [M.profit(s),s.income,s.invested,s.good/s.want]})))"""
rng, games = random.Random(5), []
for g in range(40):
    ev, acts, money, n = R.crises(rng), [], R.START, [[0] * 6 for _ in range(11)]
    for t in sorted([-1] * 60 + [rng.randrange(720) for _ in range(60)]):
        i, k = rng.randrange(11), rng.randrange(7)
        d = rng.choice([1, 2, 5, -1, -2]) if k < 6 else 1
        try:
            R.replay(acts + [[t, i, k, d]], ev, max(t + 1, 0)); acts.append([t, i, k, d])
        except R.Bad:
            pass
    games.append((ev, acts))
js = json.loads(subprocess.run(["node", "-e", JS], input=json.dumps(games), capture_output=True, text=True, check=True).stdout)
worst = 0
for (ev, acts), j in zip(games, js):
    p = R.replay(acts, ev)
    worst = max(worst, *(abs(a - b) for a, b in zip(j, (p["profit"], p["income"], p["invested"], p["served"]))))
assert worst < 1e-6, worst
print("40 random games: page and server agree, largest difference", worst)
