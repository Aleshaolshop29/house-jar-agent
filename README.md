# 🏠 Celengan Rumah — The House Jar Agent

A personal agent that lives on a Fly.io Sprite and turns small, real earnings
into a house. Built for **Fly.io Hack-mas 2026** (26 Dec 2026 – 1 Jan 2027).

> House rule: **real money earned > submissions made.** Free entries only.
> Never pay a deposit to chase a prize.

## Why this agent exists
Its owner is saving toward a Rp500,000,000 house from shop sales, affiliate
commissions, bounties and rewards — many tiny, irregular income streams that
are easy to lose track of and easier to give up on. House Jar remembers every
rupiah on the Sprite's persistent disk, forecasts the house date from real
pace, and gives one daily quest sized to the gap.

## What it does
1. **Natural log (Bahasa + English):** `log jual hijab 75000`,
   `log reward 12 usd`, `log bayar packaging 35rb`, `log komisi affiliate 1,5jt`.
2. **Briefing & forecast:** saved, pace/day, ETA date, streak, and the exact
   daily target for a 1-year or 3-year house.
3. **Daily quest:** one concrete action sized to the pace gap — recovery,
   pace-up, or streak-protection.
4. **Memory & recall:** `remember …` / `recall …` over the ledger and notes,
   persisted in SQLite on the Sprite disk (survives sleep/restart).
5. **Zero-key connector proof:** discovers Sprites connectors via the gateway
   list endpoint and probes GitHub / Box / Pinecone / Deepgram / WorkOS /
   OpenRouter proof paths **without sending any Authorization header** — the
   gateway attaches the credential outside the Sprite.
6. **Ugly-sweater interface:** gloriously tacky, on purpose. 🎄

## Sprites connector (Hack-mas requirement)
Inside the Sprite the agent auto-discovers connectors:
- Sprites 2: `GET http://sprite.internal/v1/gateway/list`
- Sprites 1: `GET https://api.sprites.dev/v1/gateway/list`

It then calls `gateway_base_url + proof path` per provider. No provider token
ever enters the Sprite, its disk, or its environment. If no connector is
granted yet, the agent still runs fully on local memory and says so honestly
in `/api/connectors`.

## Run
```bash
python3 agent.py            # PORT env, default 8080; stdlib only, $0
python3 -m unittest discover -s tests -v
```
On a Sprite, register it as an HTTP service on port 8080 so it wakes on
request, then open the Sprite URL.

## API
- `GET /` demo UI · `GET /health`
- `GET /api/state` summary + quest + ledger
- `GET /api/briefing` · `GET /api/connectors` zero-key proof
- `POST /api/agent {"text":"briefing"}`
- `POST /api/log {"text":"reward 12 usd"}` · `POST /api/reset`

Demo seed rows are labelled `(demo seed)` and resettable. USD conversion uses
a manual rate exposed in the API — never claimed as a live rate.

Built during Hack-mas 2026 with AI assistance, as the rules allow.
