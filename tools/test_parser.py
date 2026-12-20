import sys
sys.path.insert(0, '.')
from tools.fundamental_screen import parse_screener_metrics, screen_metrics

html = open('data/cache/reliance_screener.html', encoding='utf-8').read()
m = parse_screener_metrics(html, 'RELIANCE')
print('name    =', m['name'])
print('industry=', m['industry'])
print('roce    =', m.get('roce_pct'), ' d/e =', m.get('debt_equity'),
      ' ic =', m.get('interest_coverage'))
ok, fails = screen_metrics(m, {'max_debt_equity': 0.5, 'min_roce_pct': 15.0}, halal=False)
print('passes  =', ok, ' fails =', fails)
