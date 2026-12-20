import re

html = open('data/cache/reliance_screener.html', encoding='utf-8').read()
s = html.find('id="peers"'); e = html.find('</section>', s)
sec = html[s:e]
p = sec.find('Part of')
print(sec[p:p+2600])
