"""Validate a week's rates and render the 5 rate cards.

Usage:
  python3 kit/make_cards.py --date 2026-12-04 --rates CONV,CONVAPR,FHA,FHAAPR,VA,VAAPR \
      [--prev-date 2026-11-27 --prev CONV,FHA,VA] [--assumptions '{"loan":400000,...}'] [--tag SUFFIX]

Exit code 0 = OK, cards written to cards/<date><tag>_<lo>.jpg (MMS-ready, q80).
Exit code 2 = HOLD: numbers look wrong; reasons printed. Nothing rendered.
Run from the repo root.
"""
import argparse, datetime as dt, json, os, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KIT = os.path.join(ROOT, 'kit')
DEFAULT_A = {"loan": 400000, "lock": 30, "conv_fico": 780, "conv_down": 0.20,
             "fha_fico": 680, "fha_down": 0.035, "va_fico": 680, "va_down": 0.0}

p = argparse.ArgumentParser()
p.add_argument('--date', required=True)
p.add_argument('--rates', default='')
p.add_argument('--prev-date')
p.add_argument('--prev')
p.add_argument('--assumptions')
p.add_argument('--tag', default='')
p.add_argument('--only', default='')
p.add_argument('--variant', default='agent', choices=['agent','consumer','fallback'])
p.add_argument('--outdir', default='cards')
a = p.parse_args()

d = dt.date.fromisoformat(a.date)
if a.variant == 'fallback':
    a.rates = '6,6.1,6,6.1,6,6.1'  # placeholders, not shown on the fallback card
vals = [float(x) for x in a.rates.split(',')]
if len(vals) != 6:
    print('HOLD: need exactly 6 numbers (rate/APR for Conv, FHA, VA)'); sys.exit(2)
R = {'conv': vals[0:2], 'fha': vals[2:4], 'va': vals[4:6]}
A = dict(DEFAULT_A, **(json.loads(a.assumptions) if a.assumptions else {}))
P, prev_date = {}, None
if a.prev and a.prev_date and a.variant == 'agent':
    pv = [float(x) for x in a.prev.split(',')]
    P = {'conv': pv[0], 'fha': pv[1], 'va': pv[2]}
    prev_date = dt.date.fromisoformat(a.prev_date)

# ---- sanity checks (anything odd = hold, never send) ----
problems = []
for k, (r, apr) in R.items():
    name = {'conv': 'Conventional', 'fha': 'FHA', 'va': 'VA'}[k]
    if not (2 <= r <= 15): problems.append(f'{name} rate {r} is outside 2-15')
    if not (2 <= apr <= 15): problems.append(f'{name} APR {apr} is outside 2-15')
    if apr < r: problems.append(f'{name} APR {apr} is lower than the rate {r}')
    if apr - r > 1.5: problems.append(f'{name} APR {apr} is more than 1.5 above the rate {r}')
    if k in P and abs(r - P[k]) > 0.5:
        problems.append(f'{name} rate moved {r - P[k]:+.3f} since {prev_date:%m/%d} (more than 0.5)')
if problems:
    print('HOLD: ' + '; '.join(problems)); sys.exit(2)


def pct(x): return f"{x:.3f}%"
def down_txt(x): return "$0 down" if x == 0 else f"{x*100:g}% down"

if prev_date and (d - prev_date).days == 7:
    chip_lbl = 'vs last Fri'
elif prev_date:
    chip_lbl = f'since {prev_date.month}/{prev_date.day}'
else:
    chip_lbl = ''


def chip(k):
    if k not in P: return '<div></div>'
    diff = round(R[k][0] - P[k], 3)
    if diff < 0: return f'<div class="chg down">▼ {abs(diff):.3f}<small>{chip_lbl}</small></div>'
    if diff > 0: return f'<div class="chg up">▲ {diff:.3f}<small>{chip_lbl}</small></div>'
    return '<div class="chg flat">— 0.000<small>unchanged</small></div>'


def row(k, name, fico, down, cls='', tag='', extra=''):
    r, apr = R[k]
    return (f' <div class="card {cls}">\n'
            f'  <div class="prog">{name}<small>{fico}+ FICO · {down_txt(down)}</small>{tag}</div>\n'
            f'  <div><div class="lbl">Rate</div><div class="rate">{pct(r)}</div></div>\n'
            f'  <div><div class="lbl">APR</div><div class="apr">{pct(apr)}</div></div>\n'
            f'  {chip(k)}\n{extra} </div>')


rows = "\n".join([
    row('conv', 'Conventional', int(A['conv_fico']), A['conv_down']),
    row('fha', 'FHA', int(A['fha_fico']), A['fha_down']),
    row('va', 'VA', int(A['va_fico']), A['va_down'], 'va', '<span class="tag">OUR SPECIALTY</span>',
        '  <div class="vaperk">★ Veterans pay $0 for the appraisal <small>– covered by 1st Rate</small></div>\n'),
])
disc = (f"Rates as of {d.month}/{d.day}/{d.year}, subject to change without notice. Examples assume purchase of an "
        f"owner-occupied single-family home, ${A['loan']:,.0f} loan amount, {int(A['lock'])}-day lock, stated FICO and down "
        "payment. FHA APR includes upfront and annual MIP; VA APR includes funding fee (first use). Not a commitment "
        "to lend; subject to credit approval. 1st Rate Home Mortgage, Inc. NMLS #37411 · Equal Housing Opportunity.")
tpl = open(os.path.join(KIT, {'consumer': 'card_template_consumer.html', 'fallback': 'card_template_fallback.html'}.get(a.variant, 'card_template.html'))).read()
if a.variant == 'fallback':
    disc = ('Rates are subject to change without notice. Not a commitment to lend; subject to credit approval. '
            '1st Rate Home Mortgage, Inc. NMLS #37411 · Equal Housing Opportunity.')
if a.variant == 'consumer':
    disc = disc.replace('Examples assume', 'Sample rates for illustration only; your rate may differ. Examples assume')
page = (tpl.replace('{{DATE_PILL}}', f"{d.strftime('%a')} · {d.strftime('%b')} {d.day}, {d.year}")
        .replace('{{ROWS}}', rows).replace('{{DISCLAIMER}}', disc)
        .replace('url(fonts/', 'url(file://' + os.path.join(KIT, 'fonts') + '/'))

from playwright.sync_api import sync_playwright
from PIL import Image
los = json.load(open(os.path.join(KIT, 'los.json')))
only = [x for x in a.only.split(',') if x]
os.makedirs(os.path.join(ROOT, a.outdir), exist_ok=True)
tmp = os.path.join(ROOT, '.build'); os.makedirs(tmp, exist_ok=True)
out = []
with sync_playwright() as pw:
    b = pw.chromium.launch()
    pg = b.new_page(viewport={'width': 1080, 'height': 1350})
    for lo in los:
        if only and lo['id'] not in only: continue
        badge = f'<i class="badge">{lo["badge"]}</i>' if lo.get('badge') else ''
        h = (page.replace('{{NAME}}', lo['name']).replace('{{NMLS}}', lo['nmls'])
             .replace('{{EMAIL}}', lo['email']).replace('{{PHONE}}', lo['phone'])
             .replace('{{BADGE}}', badge).replace('{{PHOTO}}', os.path.join(KIT, lo['photo'])))
        f = os.path.join(tmp, f"{lo['id']}.html"); open(f, 'w').write(h)
        pg.goto('file://' + f); pg.wait_for_timeout(400)
        png = os.path.join(tmp, f"{lo['id']}.png"); pg.screenshot(path=png)
        dest = os.path.join(ROOT, a.outdir, f"{a.date}{a.tag}_{lo['id']}.jpg")
        Image.open(png).convert('RGB').save(dest, 'JPEG', quality=80, optimize=True, progressive=True)
        out.append(os.path.relpath(dest, ROOT))
    b.close()
print('OK ' + ' '.join(out))
