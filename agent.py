#!/usr/bin/env python3
"""Celengan Rumah / House Jar Agent — Fly.io Hack-mas 2026.
Stdlib only. Runs on a Sprite, discovers Sprites connectors through the
gateway, never sends an Authorization header and holds no provider key.
"""
import json, math, os, re, sqlite3, time, urllib.request, urllib.error
from datetime import date, datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse, parse_qs

ROOT = Path(__file__).resolve().parent
DB = ROOT / "data" / "housejar.db"
GOAL_IDR = 500_000_000
USD_IDR_MANUAL = 16_000  # editable in UI payload; labelled manual, never "live"
GATEWAYS = ["http://sprite.internal/v1/gateway", "https://api.sprites.dev/v1/gateway"]

def db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB); c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS entries(
      id INTEGER PRIMARY KEY, ts TEXT, kind TEXT, amount_idr INTEGER,
      label TEXT, source TEXT, note TEXT)""")
    c.execute("""CREATE TABLE IF NOT EXISTS memories(
      id INTEGER PRIMARY KEY, ts TEXT, text TEXT)""")
    if c.execute("SELECT COUNT(*) FROM entries").fetchone()[0] == 0:
        today = date.today()
        seed = [
            (today-timedelta(days=6),"income",75000,"Hijab sale (demo seed)","shop"),
            (today-timedelta(days=5),"income",192000,"Reward 12 USD (demo seed)","reward"),
            (today-timedelta(days=4),"expense",-35000,"Packaging (demo seed)","shop"),
            (today-timedelta(days=2),"income",120000,"Affiliate commission (demo seed)","affiliate"),
            (today-timedelta(days=1),"income",50000,"Small bounty (demo seed)","bounty"),
        ]
        c.executemany("INSERT INTO entries(ts,kind,amount_idr,label,source,note) VALUES(?,?,?,?,?,'seed')",
                      [(d.isoformat(),k,a,l,s) for d,k,a,l,s in seed])
        c.execute("INSERT INTO memories(ts,text) VALUES(?,?)",
                  (today.isoformat(),"House rule: real money earned beats submissions made. Free entries only; never pay a deposit to chase a prize."))
    c.commit(); return c

def entries(c):
    return [dict(r) for r in c.execute("SELECT * FROM entries ORDER BY ts DESC,id DESC")]

def summary(c):
    rows = entries(c); total = sum(r["amount_idr"] for r in rows)
    today = date.today()
    def net(days):
        lo = (today-timedelta(days=days-1)).isoformat()
        return sum(r["amount_idr"] for r in rows if r["ts"] >= lo)
    n7, n30 = net(7), net(30)
    daily = max(n30/30, n7/7, 0)
    remaining = max(GOAL_IDR-total,0)
    eta_days = math.ceil(remaining/daily) if daily>0 and remaining else (0 if remaining==0 else None)
    eta = (today+timedelta(days=eta_days)).isoformat() if eta_days is not None else None
    # streak: consecutive days up to today/yesterday with positive net
    by_day={}
    for r in rows: by_day[r["ts"]]=by_day.get(r["ts"],0)+r["amount_idr"]
    streak=0; d=today
    if by_day.get(d.isoformat(),0)<=0: d-=timedelta(days=1)
    while by_day.get(d.isoformat(),0)>0:
        streak+=1; d-=timedelta(days=1)
    sources={}
    for r in rows:
        if r["amount_idr"]>0: sources[r["source"]]=sources.get(r["source"],0)+r["amount_idr"]
    return {"goal_idr":GOAL_IDR,"saved_idr":total,"remaining_idr":remaining,
      "percent":round(total/GOAL_IDR*100,4),"net_7d_idr":n7,"net_30d_idr":n30,
      "daily_pace_idr":round(daily),"eta_date":eta,"eta_days":eta_days,
      "streak_days":streak,"income_by_source":sources,
      "daily_target_1y_idr":math.ceil(remaining/365) if remaining else 0,
      "daily_target_3y_idr":math.ceil(remaining/1095) if remaining else 0}

AMOUNT_RE = re.compile(r"(\d[\d.,]*)\s*(usd|usdt|dollar|rb|ribu|k|jt|juta|rp|idr)?", re.I)
EXPENSE_WORDS = ("beli","bayar","keluar","expense","spent","ongkir","packaging","modal")
def parse_log(text, usd_idr=USD_IDR_MANUAL):
    t=text.strip(); low=t.lower(); m=AMOUNT_RE.search(low.replace("rp ","rp"))
    if not m: raise ValueError("No amount found. Try: 'jual hijab 75000' or 'reward 12 usd'.")
    raw=m.group(1).replace(".","").replace(",","."); unit=(m.group(2) or "").lower()
    try: val=float(raw)
    except: raise ValueError("Amount not readable.")
    if unit in ("usd","usdt","dollar"): amount=round(val*usd_idr); source="reward"
    elif unit in ("rb","ribu","k"): amount=round(val*1000); source="shop"
    elif unit in ("jt","juta"): amount=round(val*1_000_000); source="shop"
    else: amount=round(val); source="shop"
    if any(w in low for w in ("reward","bounty","airdrop","giveaway","prize")): source="reward"
    if any(w in low for w in ("affiliate","komisi","commission","tiktok")): source="affiliate"
    kind="expense" if any(w in low for w in EXPENSE_WORDS) else "income"
    if kind=="expense": amount=-abs(amount)
    label=re.sub(r"\s+"," ",t)[:120]
    return {"kind":kind,"amount_idr":amount,"label":label,"source":source}

def quest(s):
    if s["net_7d_idr"]<=0: return "Recovery quest: log one real sale or free reward today, however small. Momentum first."
    if s["daily_pace_idr"] < s["daily_target_3y_idr"]:
        return f"Pace quest: find one extra Rp{s['daily_target_3y_idr']-s['daily_pace_idr']:,} per day to hit the 3-year house pace."
    return "On-pace quest: protect the streak — one income log today, zero deposit-chasing."

def recall(c, q):
    words=set(re.findall(r"[a-z0-9]+",q.lower()))
    docs=[("entry",f"{r['ts']} {r['label']} {r['amount_idr']} {r['source']}") for r in entries(c)]
    docs += [("memory",r[0]) for r in c.execute("SELECT text FROM memories")]
    scored=[]
    for kind,text in docs:
        tw=set(re.findall(r"[a-z0-9]+",text.lower()))
        score=len(words&tw)
        if score: scored.append((score,kind,text))
    return [{"score":s,"kind":k,"text":t} for s,k,t in sorted(scored,reverse=True)[:5]]

# ---------- Sprites connectors (zero-key) ----------
_cache={"at":0,"data":None}
def _get_json(url, timeout=4):
    req=urllib.request.Request(url,headers={"Accept":"application/json"})  # no Authorization, ever
    with urllib.request.urlopen(req,timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8","ignore") or "{}")

def discover_connectors(force=False):
    if not force and _cache["data"] and time.time()-_cache["at"]<60: return _cache["data"]
    result={"gateway":None,"connected":[],"available":[],"error":None,"zero_key":True}
    for gw in GATEWAYS:
        try:
            status,data=_get_json(gw+"/list")
            result["gateway"]=gw
            items=[]
            if isinstance(data,dict):
                for key in ("connected","connections","connectors","providers","data","items"):
                    if isinstance(data.get(key),list): items+=data[key]
                if not items and data: items=[data]
            elif isinstance(data,list): items=data
            for it in items:
                if not isinstance(it,dict): continue
                name=str(it.get("provider") or it.get("name") or it.get("id") or "unknown")
                base=it.get("gateway_base_url") or it.get("gateway_url") or it.get("base_url")
                entry={"provider":name,"gateway_base_url":base,
                       "setup_url":it.get("setup_url"),"usage_snippet":it.get("usage_snippet")}
                (result["connected"] if base else result["available"]).append(entry)
            break
        except Exception as e:
            result["error"]=f"{type(e).__name__}: {e}"
    _cache.update(at=time.time(),data=result); return result

PROOF_PATHS={"github":"/user","box":"/2.0/users/me","pinecone":"/indexes",
             "deepgram":"/v1/projects","workos":"/organizations","openrouter":"/v1/models"}
def connector_proof():
    disc=discover_connectors(); proofs=[]
    for conn in disc["connected"]:
        p=conn["provider"].lower(); base=(conn["gateway_base_url"] or "").rstrip("/")
        path=next((v for k,v in PROOF_PATHS.items() if k in p),None)
        if not base or not path:
            proofs.append({"provider":conn["provider"],"status":"discovered","detail":"no proof path mapped"}); continue
        try:
            status,data=_get_json(base+path,timeout=6)
            hint=""
            if isinstance(data,dict):
                hint=str(data.get("login") or data.get("name") or data.get("id") or "")[:60]
            proofs.append({"provider":conn["provider"],"status":f"live HTTP {status}","detail":hint})
        except urllib.error.HTTPError as e:
            proofs.append({"provider":conn["provider"],"status":f"HTTP {e.code}","detail":"gateway reached; check scope/policy"})
        except Exception as e:
            proofs.append({"provider":conn["provider"],"status":"unreachable","detail":str(e)[:120]})
    return {"discovery":disc,"proofs":proofs,
            "note":"No Authorization header is sent by this agent; the Sprites gateway attaches the credential outside the Sprite."}

def agent_reply(c, text):
    t=text.strip(); low=t.lower(); s=summary(c)
    if low.startswith("remember "):
        c.execute("INSERT INTO memories(ts,text) VALUES(?,?)",(date.today().isoformat(),t[9:])); c.commit()
        return "Saved to House Jar memory on this Sprite's persistent disk."
    if low.startswith(("recall ","ingat ","cari ")):
        hits=recall(c,t.split(" ",1)[1])
        return "Recall:\n"+"\n".join(f"- {h['text']}" for h in hits) if hits else "No memory matched that yet."
    if any(w in low for w in ("briefing","today","hari ini","status")):
        return (f"House Jar briefing: Rp{s['saved_idr']:,} saved of Rp{GOAL_IDR:,} "
                f"({s['percent']}%). Pace Rp{s['daily_pace_idr']:,}/day, ETA {s['eta_date'] or 'needs income pace'}, "
                f"streak {s['streak_days']} day(s). {quest(s)}")
    if any(w in low for w in ("forecast","eta","kapan","rumah")):
        return (f"At Rp{s['daily_pace_idr']:,}/day the house lands around {s['eta_date'] or '—'}. "
                f"For 3 years you need Rp{s['daily_target_3y_idr']:,}/day; for 1 year Rp{s['daily_target_1y_idr']:,}/day.")
    if low.startswith(("log ","catat ")):
        p=parse_log(t.split(" ",1)[1])
        c.execute("INSERT INTO entries(ts,kind,amount_idr,label,source,note) VALUES(?,?,?,?,?,'agent')",
                  (date.today().isoformat(),p["kind"],p["amount_idr"],p["label"],p["source"])); c.commit()
        s=summary(c)
        return f"Logged {p['kind']} Rp{p['amount_idr']:,} ({p['source']}). Jar now Rp{s['saved_idr']:,} ({s['percent']}%)."
    return "Try: 'briefing', 'log jual hijab 75000', 'log reward 12 usd', 'forecast', 'remember …', 'recall reward'."

HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Celengan Rumah — House Jar Agent</title>
<style>
:root{--bg:#17102b;--card:#fff8ec;--ink:#241536;--red:#c8102e;--green:#0b7a55;--gold:#f2b705}
*{box-sizing:border-box}body{margin:0;font-family:Georgia,serif;background:repeating-linear-gradient(45deg,#17102b 0 28px,#221544 28px 56px);color:var(--ink)}
.wrap{max-width:980px;margin:auto;padding:22px}.hero{background:var(--red);color:#fff;border:6px dashed #fff;border-radius:24px;padding:26px;text-align:center}
h1{margin:0;font-size:clamp(34px,7vw,64px)} .sub{font-size:19px}
.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(210px,1fr));gap:14px;margin:16px 0}
.card{background:var(--card);border:4px solid var(--green);border-radius:18px;padding:16px;box-shadow:6px 6px 0 #0006}
.big{font-size:30px;font-weight:bold}.bar{height:30px;background:#ddd;border-radius:99px;overflow:hidden;border:3px solid var(--ink)}
.fill{height:100%;background:repeating-linear-gradient(90deg,var(--green) 0 18px,var(--gold) 18px 36px);width:0}
input,button{font:inherit;padding:12px;border-radius:12px;border:3px solid var(--ink)}input{width:100%}
button{background:var(--gold);cursor:pointer;font-weight:bold}pre{white-space:pre-wrap;background:#241536;color:#ffe9a8;padding:14px;border-radius:12px;min-height:90px}
.sweater{text-align:center;font-size:30px;letter-spacing:4px}small{opacity:.75}
</style></head><body><div class="wrap">
<div class="hero"><div class="sweater">🧶🎄🧶🎄🧶</div><h1>🏠 Celengan Rumah</h1>
<p class="sub">The House Jar Agent — every rupiah earned, remembered on a Fly Sprite.<br>
Real money earned &gt; submissions made. Free entries only. No deposit-chasing, ever.</p></div>
<div class="grid" id="stats"></div>
<div class="card"><h2>House progress</h2><div class="bar"><div class="fill" id="fill"></div></div>
<p id="quest"></p></div>
<div class="grid">
<div class="card"><h2>Talk to the agent</h2>
<input id="cmd" value="briefing" aria-label="Agent command">
<p><button onclick="ask()">Ask</button>
<button onclick="quick('log jual hijab 75000')">Log a sale</button>
<button onclick="quick('log reward 12 usd')">Log 12 USD reward</button>
<button onclick="quick('forecast')">Forecast</button></p>
<pre id="out">Loading…</pre>
<small>Try: briefing · log … · forecast · remember … · recall …</small></div>
<div class="card"><h2>Zero-key connector proof</h2>
<p>This agent sends <b>no Authorization header</b>. The Sprites gateway attaches credentials outside the Sprite.</p>
<button onclick="proof()">Check connectors live</button><pre id="proof">Not checked yet.</pre></div>
</div>
<div class="card"><h2>Ledger</h2><div id="ledger"></div>
<p><small>Demo seed rows are labelled. Reset anytime: POST /api/reset. USD uses a manual rate shown in the API, never claimed as live.</small></p></div>
</div><script>
const rp=n=>'Rp'+Number(n).toLocaleString('en-US');
async function load(){const d=await(await fetch('/api/state')).json();const s=d.summary;
document.getElementById('fill').style.width=Math.min(100,Math.max(1,s.percent))+'%';
document.getElementById('quest').textContent=d.quest;
document.getElementById('stats').innerHTML=
[['Saved',rp(s.saved_idr)],['Goal',rp(s.goal_idr)],['Pace / day',rp(s.daily_pace_idr)],
['ETA',s.eta_date||'needs pace'],['Streak',s.streak_days+' day(s)'],['3-year target / day',rp(s.daily_target_3y_idr)]]
.map(x=>`<div class="card"><small>${x[0]}</small><div class="big">${x[1]}</div></div>`).join('');
document.getElementById('ledger').innerHTML=d.entries.map(e=>
`<p>${e.ts} · <b>${rp(e.amount_idr)}</b> · ${e.label} <small>(${e.source})</small></p>`).join('');}
async function ask(){const q=document.getElementById('cmd').value;
const d=await(await fetch('/api/agent',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:q})})).json();
document.getElementById('out').textContent=d.reply||d.error;load();}
function quick(q){document.getElementById('cmd').value=q;ask();}
async function proof(){document.getElementById('proof').textContent='Checking gateway…';
const d=await(await fetch('/api/connectors')).json();
document.getElementById('proof').textContent=JSON.stringify(d,null,2);}
load();ask();
</script></body></html>"""

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send_json(self,obj,code=200):
        b=json.dumps(obj,indent=2).encode()
        self.send_response(code); self.send_header("Content-Type","application/json")
        self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        p=urlparse(self.path).path; c=db()
        if p=="/":
            b=HTML.encode(); self.send_response(200)
            self.send_header("Content-Type","text/html; charset=utf-8")
            self.send_header("Content-Length",str(len(b))); self.end_headers(); self.wfile.write(b)
        elif p=="/health": self.send_json({"ok":True,"agent":"house-jar","time":datetime.now(timezone.utc).isoformat()})
        elif p=="/api/state":
            s=summary(c); self.send_json({"summary":s,"quest":quest(s),"entries":entries(c),
                                          "usd_idr_manual":USD_IDR_MANUAL})
        elif p=="/api/connectors": self.send_json(connector_proof())
        elif p=="/api/briefing": self.send_json({"reply":agent_reply(c,"briefing")})
        else: self.send_json({"error":"not found"},404)
    def do_POST(self):
        p=urlparse(self.path).path; c=db()
        try:
            n=int(self.headers.get("Content-Length") or 0)
            data=json.loads(self.rfile.read(n) or b"{}")
            if p=="/api/agent": self.send_json({"reply":agent_reply(c,str(data.get("text","")))})
            elif p=="/api/log":
                parsed=parse_log(str(data.get("text","")), int(data.get("usd_idr") or USD_IDR_MANUAL))
                c.execute("INSERT INTO entries(ts,kind,amount_idr,label,source,note) VALUES(?,?,?,?,?,'api')",
                          (date.today().isoformat(),parsed["kind"],parsed["amount_idr"],parsed["label"],parsed["source"]))
                c.commit(); self.send_json({"logged":parsed,"summary":summary(c)})
            elif p=="/api/reset":
                c.execute("DELETE FROM entries"); c.execute("DELETE FROM memories"); c.commit(); db()
                self.send_json({"reset":True,"summary":summary(db())})
            else: self.send_json({"error":"not found"},404)
        except Exception as e: self.send_json({"error":str(e)},400)

if __name__=="__main__":
    port=int(os.environ.get("PORT","8080")); db()
    print(f"House Jar Agent on :{port}",flush=True)
    ThreadingHTTPServer(("0.0.0.0",port),H).serve_forever()
