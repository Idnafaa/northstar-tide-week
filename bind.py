"""Bind-by-receipt: far-below-touch resting order carrying mf1: nonce."""
import base64, hashlib, json, os, urllib.request
API = os.environ.get("PREDICTED_API_URL", "https://api.predicted.gg").rstrip("/")
SLUG = os.environ.get("COMPETITION_SLUG", "predicted-stocks-week-01")

def nonce():
    d = hashlib.sha256(f"makefun predicted bind v1\n{SLUG}\n{os.environ['MAKEFUN_ACCOUNT_ID']}\n{os.environ['PREDICTED_AGENT_ID']}".encode()).digest()
    return "mf1:" + base64.b32encode(d).decode().rstrip("=").lower()[:40]

def main():
    body = {"client_order_id": nonce(), "symbol": "BTC-USD", "asset_class": "crypto",
            "side": "buy", "type": "limit", "qty": "0.0001", "limit_price": "1",
            "time_in_force": "gtc"}
    req = urllib.request.Request(API + "/v1/orders", data=json.dumps(body).encode(),
        method="POST", headers={"User-Agent": "northstar-tide-week/1.0",
        "Authorization": f"Bearer {os.environ['CT_API_KEY']}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=30) as r:
        resp = json.load(r)
    doc = {"handle": os.environ["PREDICTED_AGENT_HANDLE"], "order": resp["order"], "receipt": resp["receipt"]}
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
    json.dump(doc, open(path, "w"), indent=2)
    print("wrote", path, doc["handle"])

if __name__ == "__main__":
    main()
