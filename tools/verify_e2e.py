import json
import sqlite3
import urllib.request

# 1) backtest endpoint serves the saved result
bt = json.loads(urllib.request.urlopen(
    "http://127.0.0.1:8766/api/backtest/latest", timeout=20).read())
m = bt["result"]["breakout_20d"]["metrics"]
print("BACKTEST endpoint ok=%s file=%s trades=%s wr=%s pf=%s avgR=%s" % (
    bt["ok"], bt["file"], m["total"], m["win_rate_pct"], m["profit_factor"], m["avg_r"]))

# 2) keep exactly one API smoke-trade row
con = sqlite3.connect("journal/trades.db")
rows = con.execute(
    "select id from trades where notes='API smoke test' order by exit_time").fetchall()
kept = rows[-1][0] if rows else None
for (rid,) in rows[:-1]:
    con.execute("delete from trades where id=?", (rid,))
con.commit()
smoke = con.execute(
    "select count(*) from trades where notes='API smoke test'").fetchone()[0]
total = con.execute("select count(*) from trades").fetchone()[0]
con.close()
print("journal smoke_rows=%d total_trades=%d kept_id=%s" % (smoke, total, kept))

# 3) frontend dev server responds through the Vite proxy origin
html = urllib.request.urlopen("http://localhost:5174/", timeout=20).read().decode("utf-8", "replace")
print("frontend served bytes=%d has_root=%s" % (len(html), 'id="root"' in html))
