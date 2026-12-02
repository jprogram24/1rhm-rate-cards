"""LendingTree daily rate cards.

  python3 kit/lt_update.py prepare   # read the sheet, render new cards if rates changed (writes lt/pending.json)
  python3 kit/lt_update.py publish   # after the cards are pushed: point the GHL custom values at them

Rules:
- The newest complete row in the "LT Daily Rates" sheet wins (add a new row for each change).
- Rates are "fresh" if the row's Effective Date is today or later (Arizona time), or it is a
  Friday row and today is Saturday/Sunday. Otherwise every LO gets the no-rates fallback card,
  so a stale rate never goes out.
- Anything odd with the numbers (make_cards.py HOLD) also falls back to the no-rates card.
"""
import csv, datetime as dt, hashlib, io, json, os, subprocess, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CFG = json.load(open(os.path.join(ROOT, 'kit', 'lt_config.json')))
STATE = os.path.join(ROOT, 'lt', 'state.json')
PENDING = os.path.join(ROOT, 'lt', 'pending.json')
AZ = dt.timezone(dt.timedelta(hours=-7))  # Arizona: no daylight saving


def load(p, default):
    try: return json.load(open(p))
    except Exception: return default


def parse_date(s):
    s = s.strip()
    for f in ('%m/%d/%Y', '%m/%d/%y', '%Y-%m-%d', '%m-%d-%Y'):
        try: return dt.datetime.strptime(s, f).date()
        except ValueError: pass
    return None


def parse_num(s):
    try: return float(s.strip().replace('%', ''))
    except ValueError: return None


def latest_row():
    url = os.environ.get('LT_SHEET_CSV_URL') or CFG['sheet_csv_url']
    if not url:
        print('No sheet CSV URL configured yet'); return None
    raw = urllib.request.urlopen(url, timeout=30).read().decode('utf-8-sig')
    best = None
    for r in list(csv.reader(io.StringIO(raw)))[1:]:
        if len(r) < 7: continue
        d = parse_date(r[0]); nums = [parse_num(x) for x in r[1:7]]
        if d and all(n is not None for n in nums):
            best = (d, nums)  # last complete row wins
    return best


def fresh(d, today):
    if d >= today: return True
    return d.weekday() == 4 and today.weekday() in (5, 6) and (today - d).days <= 2


def urls_for(files):
    return {lo: CFG['repo_raw_base'] + f for lo, f in files.items()}


def prepare():
    today = dt.datetime.now(AZ).date()
    row = latest_row()
    ids = [lo['id'] for lo in CFG['los']]
    files, key, reason = None, 'fallback', ''
    if row and fresh(row[0], today):
        d, nums = row
        rates = ','.join(f'{n:.3f}' for n in nums)
        tag = '_' + hashlib.sha1(f'{d}|{rates}'.encode()).hexdigest()[:8]
        res = subprocess.run([sys.executable, os.path.join(ROOT, 'kit', 'make_cards.py'), '--date', d.isoformat(),
                              '--rates', rates, '--variant', 'consumer', '--outdir', 'cards/lt', '--tag', tag,
                              '--only', ','.join(ids)], cwd=ROOT, capture_output=True, text=True)
        print(res.stdout.strip(), res.stderr.strip()[-500:])
        if res.returncode == 0:
            key = f'{d}|{rates}'
            files = {lo: f'cards/lt/{d.isoformat()}{tag}_{lo}.jpg' for lo in ids}
        else:
            reason = 'numbers on hold: ' + res.stdout.strip()
    else:
        reason = 'no fresh rates in the sheet' if row else 'no complete rows in the sheet'
    if files is None:
        files = {lo: f'cards/lt/fallback_{lo}.jpg' for lo in ids}
    state = load(STATE, {})
    if state.get('key') == key:
        print(f'No change ({key})')
        if os.path.exists(PENDING): os.remove(PENDING)
        return
    json.dump({'key': key, 'files': files, 'reason': reason, 'prepared': dt.datetime.now(AZ).isoformat()},
              open(PENDING, 'w'), indent=1)
    print(f'PENDING {key} {reason}')


def publish():
    p = load(PENDING, None)
    if not p:
        print('Nothing to publish'); return
    token = os.environ.get('GHL_TOKEN')
    if not token:
        print('GHL_TOKEN secret is not set'); sys.exit(1)
    urls = urls_for(p['files'])
    for u in urls.values():  # wait for GitHub to serve the new images
        for _ in range(18):
            try:
                r = urllib.request.urlopen(urllib.request.Request(u, method='HEAD'), timeout=20)
                if r.status == 200 and 'image' in r.headers.get('content-type', ''): break
            except Exception: pass
            time.sleep(10)
        else:
            print('Image not reachable: ' + u); sys.exit(1)
    for lo in CFG['los']:
        req = urllib.request.Request(
            f"https://services.leadconnectorhq.com/locations/{CFG['location_id']}/customValues/{lo['customValueId']}",
            data=json.dumps({'name': lo['customValueName'], 'value': urls[lo['id']]}).encode(), method='PUT',
            headers={'Authorization': 'Bearer ' + token, 'Version': '2021-07-28',
                     'Content-Type': 'application/json', 'Accept': 'application/json',
                     'User-Agent': '1rhm-lt-rate-cards'})
        with urllib.request.urlopen(req, timeout=30) as r:
            print(lo['id'], r.status)
    json.dump({'key': p['key'], 'urls': urls, 'reason': p.get('reason', ''),
               'published': dt.datetime.now(AZ).isoformat()}, open(STATE, 'w'), indent=1)
    os.remove(PENDING)
    print('PUBLISHED ' + p['key'])


if __name__ == '__main__':
    {'prepare': prepare, 'publish': publish}[sys.argv[1]]()
