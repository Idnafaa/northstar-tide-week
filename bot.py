"""Northstar Tide Week - paper bot, predicted-stocks-week-01.

Five NYSE sessions (23, 24 early-close, 28, 29, 30 Dec 2026),
MPPM gamma=10: steady beats lottery. Each session: top-4 of 10
liquid names by vol-scaled 5d+20d momentum, cap 14%/name,
long/flat, daily lock +0.30% / cut -0.20% vs day-start equity,
flatten 15m before close, resume next session if trend holds.
Heartbeat tranches keep >=10 tagged stock fills across the week.
Orders tagged mf1.<commit8>.<n>. Env: CT_API_KEY, RACE_COMMIT8,
STATE_FILE. Paper only.
"""
import json, math, os, statistics, time, urllib.request
from datetime import datetime, timezone, date

API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
KEY = os.environ["CT_API_KEY"]
COMMIT8 = os.environ["RACE_COMMIT8"].lower()
STATE_FILE = os.environ.get("STATE_FILE", "bot-state.json")
UNIVERSE = ["SPY", "QQQ", "AAPL", "MSFT", "NVDA", "AMZN", "META", "GOOGL", "JPM", "XOM"]
CAP, HEARTBEAT, MIN_DELTA = 0.14, 500.0, 400.0
# (open_h, open_m, close_h, close_m) UTC per session date
SESSIONS = {date(2026, 12, 23): (14, 30, 21, 0), date(2026, 12, 24): (14, 30, 18, 0),
            date(2026, 12, 28): (14, 30, 21, 0), date(2026, 12, 29): (14, 30, 21, 0),
            date(2026, 12, 30): (14, 30, 21, 0)}

def api(path, payload=None):
    req = urllib.request.Request(API + path,
        data=None if payload is None else json.dumps(payload).encode(),
        method="GET" if payload is None else "POST",
        headers={"User-Agent": "northstar-tide-week/1.0",
                 "Authorization": f"Bearer {KEY}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)

def yahoo(symbol, interval, rng):
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval={interval}&range={rng}"
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        d = json.load(r)
    res = d["chart"]["result"][0]
    closes = [float(c) for c in res["indicators"]["quote"][0]["close"] if c]
    return closes, float(res["meta"]["regularMarketPrice"])

def score(px):
    if len(px) < 30:
        return -9.0
    mom5, mom20 = px[-1] / px[-6] - 1, px[-1] / px[-21] - 1
    vol = statistics.pstdev([math.log(px[j] / px[j-1]) for j in range(len(px)-20, len(px))]) or 1e-9
    if mom20 <= 0 and mom5 > -0.03:
        return -1.0
    return max((mom5 + mom20 / 2) / vol, 0.1)

def load():
    try:
        return json.load(open(STATE_FILE))
    except Exception:
        return {"seq": 0, "fills": 0, "beat": 0, "day": None, "day_start": None, "day_done": False}

def order(st, symbol, side, notional=None, qty=None):
    st["seq"] += 1
    body = {"client_order_id": f"mf1.{COMMIT8}.{st['seq']}", "symbol": symbol,
            "asset_class": "stock", "side": side, "type": "market", "time_in_force": "day"}
    if notional is not None:
        body["notional"] = f"{notional:.2f}"
    if qty is not None:
        body["qty"] = f"{qty:.6f}"
    try:
        resp = api("/v1/orders", body)
        status = (resp.get("order") or {}).get("status", "?")
        print(f"order {body['client_order_id']} {side} {symbol} -> {status}", flush=True)
        if status in ("filled", "accepted", "partially_filled"):
            st["fills"] += 1
    except Exception as e:
        print(f"order failed {symbol} {side}: {e}", flush=True)

def positions():
    return {p["symbol"]: (float(p.get("qty") or 0),
            float(p["mark_price"]) if p.get("mark_price") else None)
            for p in api("/v1/positions").get("items", [])}

def flatten(st, pos):
    for sym, (qty, _m) in pos.items():
        if qty > 0.000001:
            order(st, sym, "sell", qty=qty)

def scores():
    out = {}
    for sym in UNIVERSE:
        try:
            closes, _ = yahoo(sym, "1d", "3mo")
            out[sym] = score(closes)
        except Exception as e:
            print(f"feed {sym} failed: {e}", flush=True)
    return out

def tick(st, daily):
    now = datetime.now(timezone.utc)
    sess = SESSIONS.get(now.date())
    equity = float(api("/v1/account")["equity"])
    pos = positions()
    print(f"[{now.isoformat()}] equity {equity:.2f} fills {st['fills']}", flush=True)
    if not sess:
        return
    oh, om, ch, cm = sess
    open_t = now.replace(hour=oh, minute=om, second=0, microsecond=0)
    close_t = now.replace(hour=ch, minute=cm, second=0, microsecond=0)
    if now < open_t or now >= close_t:
        return
    if st["day"] != str(now.date()):
        st.update(day=str(now.date()), day_start=equity, day_done=False)
        daily.clear(); daily.update(scores())
        print("new session scores", {k: round(v, 2) for k, v in daily.items()}, flush=True)
    mins_left = (close_t - now).total_seconds() / 60
    if st["day_done"]:
        return
    if equity >= st["day_start"] * 1.003 or equity <= st["day_start"] * 0.998 or mins_left <= 15:
        print("daily guard: flatten, done for today", flush=True)
        flatten(st, pos); st["day_done"] = True; return
    picks = [s for s in sorted(daily, key=daily.get, reverse=True) if daily[s] > 0][:4]
    target = {}
    if picks:
        tot = sum(daily[s] for s in picks)
        target = {s: equity * CAP * daily[s] / tot for s in picks}
    if st["fills"] < 12 and not picks:
        sym = UNIVERSE[st["beat"] % 3]; st["beat"] += 1
        held = pos.get(sym, (0, None))[0]
        order(st, sym, "sell", qty=held) if held > 0 else order(st, sym, "buy", notional=HEARTBEAT)
        return
    for sym in UNIVERSE:
        qty, mark = pos.get(sym, (0.0, None))
        price = mark
        if price is None:
            try:
                _c, price = yahoo(sym, "5m", "1d")
            except Exception:
                continue
        delta = target.get(sym, 0.0) - qty * price
        if delta > MIN_DELTA:
            order(st, sym, "buy", notional=delta)
        elif delta < -MIN_DELTA and qty > 0:
            order(st, sym, "sell", qty=min(qty, -delta / price))
    if st["fills"] < 12 and mins_left < 120:
        sym = UNIVERSE[st["beat"] % 3]; st["beat"] += 1
        order(st, sym, "buy", notional=HEARTBEAT)

def main():
    st, daily = load(), scores()
    print("scores", {k: round(v, 2) for k, v in daily.items()}, flush=True)
    while datetime.now(timezone.utc) < datetime(2026, 12, 30, 21, 5, tzinfo=timezone.utc):
        try:
            tick(st, daily)
        except Exception as e:
            print(f"tick error: {e}", flush=True)
        json.dump(st, open(STATE_FILE, "w"))
        if os.environ.get("ONCE") == "1":
            break
        time.sleep(300)
    print("week done", flush=True)

if __name__ == "__main__":
    main()
