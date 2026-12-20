import json, urllib.request

BASE = "http://127.0.0.1:8766"

def post(path, payload):
    req = urllib.request.Request(
        BASE + path, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read().decode())

def get(path):
    with urllib.request.urlopen(BASE + path, timeout=20) as r:
        return json.loads(r.read().decode())

lines = []

new = post("/api/trades", {
    "symbol": "WIPRO", "setup": "breakout_20d",
    "entry_price": 410.50, "exit_price": 425.75,
    "stop_loss": 402.0, "target": 436.0, "volume": 10,
    "outcome": "tp", "sector": "IT",
    "notes": "API smoke test", "entry_date": "2026-12-15", "exit_date": "2026-12-18",
})
lines.append("POST /api/trades ok=%s pnl=%s id=%s" % (
    new.get("ok"), new.get("trade", {}).get("pnl_inr"), new.get("trade", {}).get("id")))

t = get("/api/trades?limit=50")
syms = [(x["symbol"], x.get("pnl_inr")) for x in t["trades"]]
lines.append("GET /api/trades count=%d %s" % (len(syms), syms))

s = get("/api/state")
lines.append("STATE trades=%d kpi_total_pnl=%s equity=%s screened=%d signals=%d last_scan=%s" % (
    len(s["trades"]), s["kpis"]["total_pnl_inr"], s["kpis"]["equity"],
    len(s["screened"]), len(s["signals"]), s.get("last_scan")))

scan = post("/api/scan", {"symbols": ["TCS", "INFY", "SUNPHARMA", "NESTLEIND", "WIPRO",
                                      "HINDUNILVR", "ITC", "MARUTI", "DABUR", "CIPLA"]})
lines.append("POST /api/scan ok=%s hits=%s errors=%s" % (
    scan.get("ok"), scan.get("hits"), scan.get("errors")))

s2 = get("/api/state")
lines.append("STATE-after-scan signals=%d last_scan=%s setups=%s" % (
    len(s2["signals"]), s2.get("last_scan"),
    sorted({x["setup"] for x in s2["signals"]})))

bt = get("/api/backtest/latest")
lines.append("GET /api/backtest/latest ok=%s msg=%s" % (bt.get("ok"), bt.get("message")))

with open("logs/api_smoke.txt", "w") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
