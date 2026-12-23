import json
import urllib.request

BASE = "http://127.0.0.1:8766"


def get(path):
    with urllib.request.urlopen(BASE + path, timeout=20) as r:
        return json.loads(r.read().decode())


s = get("/api/state")
print("STATE positions=%d last_daily_run=%s trades=%d total_pnl=%s" % (
    len(s.get("positions") or []),
    s.get("last_daily_run"),
    len(s["trades"]), s["kpis"]["total_pnl_inr"]))
for p in s.get("positions") or []:
    print("  open: %s %s entry=%s vol=%s stop=%s target=%s" % (
        p["symbol"], p["setup"], p["entry_price"], p["volume"],
        p["stop_loss"], p["target"]))

pp = get("/api/paper/positions")
print("PAPER positions endpoint ok=%s count=%d" % (pp["ok"], len(pp["positions"])))

bt = get("/api/backtest/latest")
print("BACKTEST ok=%s file=%s" % (bt.get("ok"), bt.get("file") or bt.get("message")))
