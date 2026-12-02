"""Build the list of agent contact IDs to tag from saved GHL contact-search results.

Usage:
  python3 kit/agents.py collect OUT.json FILE [FILE ...]
      FILE = a saved result of search-contacts-advanced (filter: tag "real estate agent").
      Keeps contacts assigned to one of the LOs in kit/los.json, skips SMS opt-outs/DND.
      Prints counts per LO and the searchAfter cursor of the last contact in the last FILE.
  python3 kit/agents.py batches OUT.json      -> prints JSON arrays of up to 100 ids
"""
import json, os, sys, collections

KIT = os.path.dirname(os.path.abspath(__file__))
los = json.load(open(os.path.join(KIT, 'los.json')))
uid2lo = {lo['userId']: lo['id'] for lo in los}


def contacts_in(path):
    d = json.loads(open(path).read())
    def f(o):
        if isinstance(o, dict):
            if 'contacts' in o and isinstance(o['contacts'], list): return o
            for v in o.values():
                r = f(v)
                if r is not None: return r
    return f(d) or {'contacts': []}


def blocked(c):
    s = (c.get('dndSettings') or {}).get('SMS') or {}
    return bool(c.get('dnd')) or s.get('status') in ('active', 'permanent') or not c.get('phone')


cmd = sys.argv[1]
if cmd == 'collect':
    out = sys.argv[2]
    rows = json.load(open(out)) if os.path.exists(out) else []
    have = {r['id'] for r in rows}
    last = None; total = None
    for p in sys.argv[3:]:
        d = contacts_in(p); total = d.get('total', total)
        for c in d['contacts']:
            last = c.get('searchAfter')
            lo = uid2lo.get(c.get('assignedTo'))
            if not lo or c['id'] in have: continue
            have.add(c['id'])
            rows.append({'id': c['id'], 'lo': lo, 'name': (c.get('contactName') or '').title(),
                         'phone': c.get('phone'), 'blocked': blocked(c)})
    json.dump(rows, open(out, 'w'), indent=0)
    cnt = collections.Counter(r['lo'] for r in rows if not r['blocked'])
    print('to send by LO:', dict(cnt), '| total to send:', sum(cnt.values()),
          '| skipped (opted out / no phone):', sum(1 for r in rows if r['blocked']))
    print('search total reported:', total, '| last searchAfter:', json.dumps(last))
elif cmd == 'batches':
    ids = [r['id'] for r in json.load(open(sys.argv[2])) if not r['blocked']]
    for i in range(0, len(ids), 100):
        print(json.dumps(ids[i:i + 100]))
