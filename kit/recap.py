"""Build the 5 PM rate card recap emails.

  python3 kit/recap.py replies AGENTS.json SINCE_MS OUT.json FILE [FILE ...]
      FILE = saved results of search-conversation (inbound, newest first). Keeps conversations
      whose contact is in AGENTS.json and whose last message is at or after SINCE_MS.
      Prints the oldest lastMessageDate seen, so you know whether to fetch another page.
  python3 kit/recap.py emails AGENTS.json REPLIES.json DATE "Conv x / FHA y / VA z" CARDTAG OUTDIR
      Writes OUTDIR/<lo>.html (one per LO) and OUTDIR/summary.html, and OUTDIR/subjects.json.
      CARDTAG is "" normally, "_test" for a test run.
"""
import html, json, os, sys

KIT = os.path.dirname(os.path.abspath(__file__))
los = json.load(open(os.path.join(KIT, 'los.json')))
RAW = 'https://raw.githubusercontent.com/jprogram24/1rhm-rate-cards/main/cards/'
OPT = ('stop', 'unsubscribe', 'stop all', 'quit', 'cancel', 'end')


def ph(p):
    p = (p or '').replace('+1', '')
    return f"{p[:3]}.{p[3:6]}.{p[6:]}" if len(p) == 10 else p


def convs_in(path):
    d = json.loads(open(path).read())
    def f(o):
        if isinstance(o, dict):
            if isinstance(o.get('conversations'), list): return o['conversations']
            for v in o.values():
                r = f(v)
                if r is not None: return r
    return f(d) or []


cmd = sys.argv[1]
if cmd == 'replies':
    agents = {a['id']: a for a in json.load(open(sys.argv[2]))}
    since = int(sys.argv[3]); out = sys.argv[4]
    rep = json.load(open(out)) if os.path.exists(out) else []
    seen = {r['id'] for r in rep}; oldest = None
    for p in sys.argv[5:]:
        for c in convs_in(p):
            t = c.get('lastMessageDate') or 0
            oldest = t if oldest is None else min(oldest, t)
            cid = c.get('contactId')
            if cid in agents and t >= since and cid not in seen:
                a = agents[cid]; seen.add(cid)
                body = (c.get('lastMessageBody') or '').strip()
                rep.append({'id': cid, 'lo': a['lo'], 'name': a['name'], 'phone': a['phone'],
                            'text': body[:160], 'optout': body.lower().strip('. !') in OPT})
    json.dump(rep, open(out, 'w'), indent=0)
    print('replies so far:', len(rep), '| oldest message date on these pages:', oldest)

elif cmd == 'emails':
    agents = [a for a in json.load(open(sys.argv[2])) if not a['blocked']]
    reps = json.load(open(sys.argv[3]))
    date, rates, tag, outdir = sys.argv[4], sys.argv[5], sys.argv[6], sys.argv[7]
    os.makedirs(outdir, exist_ok=True)
    subjects, summary_rows = {}, []
    for lo in los:
        sent = sorted([a for a in agents if a['lo'] == lo['id']], key=lambda a: a['name'])
        mine = [r for r in reps if r['lo'] == lo['id']]
        real = [r for r in mine if not r['optout']]; opt = [r for r in mine if r['optout']]
        img = f"{RAW}{date}{tag}_{lo['id']}.jpg"
        first = lo['name'].split()[0]
        h = [f'<div style="font-family:Arial,sans-serif;font-size:14px;color:#0b1f3a;max-width:640px">',
             f'<p>Hi {first},</p><p>Today\'s rate card ({html.escape(rates)}) was texted to <b>{len(sent)} of your agents</b>.</p>',
             f'<img src="{img}" alt="Your rate card" width="360" style="max-width:100%;border-radius:8px">',
             '<h3 style="margin:18px 0 6px">Replied today: follow up first</h3>']
        if real:
            h.append('<ul>' + ''.join(f'<li><b>{html.escape(r["name"])}</b> · {ph(r["phone"])} · "{html.escape(r["text"])}"</li>' for r in real) + '</ul>')
        else:
            h.append('<p>No replies yet.</p>')
        if opt:
            h.append('<p style="color:#666">Opted out today (won\'t get future cards): ' + ', '.join(html.escape(r['name']) for r in opt) + '</p>')
        h.append('<h3 style="margin:18px 0 6px">Everyone who was sent the card</h3><table cellpadding="4" style="border-collapse:collapse;font-size:13px">')
        h += [f'<tr><td>{html.escape(a["name"])}</td><td>{ph(a["phone"])}</td></tr>' for a in sent]
        h.append('</table><p style="color:#666;font-size:12px">Sent automatically by the Friday rate card system. Your card is attached.</p></div>')
        open(os.path.join(outdir, f"{lo['id']}.html"), 'w').write(''.join(h))
        subjects[lo['id']] = {'subject': f"Your Friday rate card went to {len(sent)} agents", 'card': img,
                              'contactId': lo['emailContactId'], 'email': lo['email']}
        summary_rows.append((lo['name'], len(sent), real, opt))
    tot = sum(r[1] for r in summary_rows)
    s = [f'<div style="font-family:Arial,sans-serif;font-size:14px;color:#0b1f3a;max-width:640px">',
         f'<p>Today\'s rate card ({html.escape(rates)}) went to <b>{tot} agents</b>.</p>',
         '<table cellpadding="6" style="border-collapse:collapse;font-size:13px"><tr><th align="left">LO</th><th>Sent</th><th>Replied</th><th>Opted out</th></tr>']
    s += [f'<tr><td>{n}</td><td align="center">{c}</td><td align="center">{len(r)}</td><td align="center">{len(o)}</td></tr>' for n, c, r, o in summary_rows]
    s.append('</table>')
    for n, c, r, o in summary_rows:
        if r:
            s.append(f'<p style="margin:12px 0 4px"><b>{n}</b>: ' + '; '.join(f'{html.escape(x["name"])} ({ph(x["phone"])}): "{html.escape(x["text"])}"' for x in r) + '</p>')
    s.append('<p style="color:#666;font-size:12px">Each LO got their own email with their full list, CC\'d to you.</p></div>')
    open(os.path.join(outdir, 'summary.html'), 'w').write(''.join(s))
    subjects['summary'] = {'subject': f"Friday rate card recap: {tot} agents"}
    json.dump(subjects, open(os.path.join(outdir, 'subjects.json'), 'w'), indent=1)
    print(json.dumps(subjects, indent=1))
