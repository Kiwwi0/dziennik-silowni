# B7: dla każdego gotowego programu (perWeek = liczba dni) liczy dni bez odznaki, braki w karcie pokrycia i dni ze zmianą kolejności.
# Uruchom po python3 -I zrodla/build.py:  python3 testy/ocena/analiza_szablonow.py
import sys, json
from pathlib import Path
from playwright.sync_api import sync_playwright
REPO = Path(__file__).resolve().parents[2]; BASE='https://dziennik.test/'
SZ = ('<!doctype html><html lang="pl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
      '<style>[hidden]{display:none!important}</style></head><body>')
body = SZ + (REPO/'zrodla/dist/index.html').read_text()
JS = r"""() => {
  const out = [];
  for (const t of TEMPLATES){
    S.plans = templatePlans(t); S.settings.perWeek = t.days.length;
    const days = S.plans.map(p => { const r = planReview(p); return {n:p.name, ok:r.ok, iss:r.issues.map(i => i.sh)}; });
    const gaps = programGaps().map(q => `${q.name} ${q.sets}/${q.target}`);
    const ord = S.plans.filter(p => { try { return suggestOrder(p).changed; } catch(e){ return null; } }).length;
    out.push({t:t.name, days, gaps, ord});
  }
  return out;
}"""
with sync_playwright() as pw:
    b = pw.chromium.launch(**({'executable_path': '/usr/bin/google-chrome'} if Path('/usr/bin/google-chrome').exists() else {})); pg = b.new_page()
    pg.route('**/*', lambda r: r.fulfill(status=200, content_type='text/html', body=body) if r.request.url == BASE else r.abort())
    pg.goto(BASE, wait_until='load')
    for t in pg.evaluate(JS):
        bad = [d for d in t['days'] if not d['ok']]
        print(f"{t['t']}: dni bez odznaki {len(bad)}/{len(t['days'])}, braki w pokryciu {len(t['gaps'])}, zmiana kolejności {t['ord']}")
        for d in bad: print('   ', d['n'], d['iss'])
        print('    braki:', '; '.join(t['gaps']))
    b.close()
