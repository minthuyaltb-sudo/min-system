#!/usr/bin/env python3
"""Build room.json, commute.json and weight.json for Min's Life System.

Usage:
  python3 build_data.py --iphone DIR [--switchbot DIR] --current DIR --out DIR
  python3 build_data.py --needs-room LISTING.json --current DIR   -> prints yes/no
  python3 build_data.py --local   (on the Mac: reads iCloud, writes data.js next to this script)

--iphone     folder with commute_events.csv and personal_daily_*.txt
--switchbot  folder with SwitchBot CSV exports (omit to keep the current room.json)
--current    folder holding the currently published room.json / commute.json / weight.json
--out        folder to write the new files; only files whose data changed are written

Prints a JSON summary: {"changed": [...], "notes": {...}}
"""
import argparse, csv, glob, json, os, statistics
from collections import defaultdict
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
NOW = datetime.now(JST).replace(tzinfo=None)
GEN = NOW.strftime('%Y-%m-%dT%H:%M')


def avg(a):
    return round(sum(a) / len(a), 1) if a else None


# ---------------- SwitchBot room temperature ----------------
def build_room(folder):
    rows = {}
    files = []
    for f in sorted(glob.glob(os.path.join(folder, '*.csv'))):
        files.append([os.path.basename(f), os.path.getsize(f)])
        with open(f, encoding='utf-8-sig') as fh:
            r = csv.reader(fh)
            next(r, None)
            for row in r:
                try:
                    t = datetime.strptime(row[0], '%b %d, %Y %I:%M:%S %p')
                    rows[t.replace(second=0)] = (float(row[1]), float(row[2]))
                except Exception:
                    pass
    if not rows:
        return None
    ts = sorted(rows)
    last = ts[-1]
    start = last - timedelta(hours=24)
    b = defaultdict(lambda: ([], []))
    for t in ts:
        if t > start:
            k = int((t - start).total_seconds() // 600)
            b[k][0].append(rows[t][0]); b[k][1].append(rows[t][1])
    day = [[(start + timedelta(minutes=10 * k + 5)).strftime('%H:%M'), avg(b[k][0]), avg(b[k][1])]
           for k in range(144) if b[k][0]]
    dt_ = defaultdict(list); dh = defaultdict(list)
    for t in ts:
        dt_[t.date()].append(rows[t][0]); dh[t.date()].append(rows[t][1])
    daily = [[d.isoformat(), min(dt_[d]), avg(dt_[d]), max(dt_[d]), min(dh[d]), avg(dh[d]), max(dh[d])] for d in sorted(dt_)]
    s30 = last - timedelta(days=30)
    hp = defaultdict(list); hh = defaultdict(list)
    for t in ts:
        if t > s30:
            hp[t.hour].append(rows[t][0]); hh[t.hour].append(rows[t][1])
    prof = {"t": [avg(hp[h]) for h in range(24)], "h": [avg(hh[h]) for h in range(24)]}
    mon = defaultdict(lambda: ([], []))
    for t in ts:
        k = t.strftime('%Y-%m'); mon[k][0].append(rows[t][0]); mon[k][1].append(rows[t][1])
    months = [[m, min(v[0]), avg(v[0]), max(v[0]), avg(v[1]), len(v[0])] for m, v in sorted(mon.items())]
    hot = max(ts, key=lambda t: rows[t][0]); cold = min(ts, key=lambda t: rows[t][0])
    night = []
    for d in sorted(dt_):
        best = None
        for dm in range(0, 6):
            for sgn in (1, -1):
                t = datetime(d.year, d.month, d.day, 3, 0) + timedelta(minutes=dm * sgn)
                if t in rows:
                    best = t; break
            if best:
                break
        if best:
            night.append([d.isoformat(), rows[best][0], rows[best][1]])
    return {"updated": last.strftime('%Y-%m-%dT%H:%M'), "now": {"t": rows[last][0], "h": rows[last][1]},
            "day": day, "daily": daily, "profile": prof, "months": months,
            "hot": [hot.strftime('%Y-%m-%dT%H:%M'), rows[hot][0]], "cold": [cold.strftime('%Y-%m-%dT%H:%M'), rows[cold][0]],
            "since": ts[0].strftime('%Y-%m-%d'), "readings": len(ts), "night": night, "files": files}


# ---------------- Commute (iPhone automation) ----------------
def build_commute(path):
    if not os.path.exists(path):
        return None
    ev = []
    # events Min reports by hand when the phone missed one (kept outside the public repo)
    extra = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'manual_events.csv')
    lines = list(open(path, encoding='utf-8-sig')) + (list(open(extra, encoding='utf-8')) if os.path.exists(extra) else [])
    for line in lines:
        line = line.strip()
        if not line or line.startswith('timestamp') or ',' not in line:
            continue
        t, e = [x.strip() for x in line.split(',', 1)]
        try:
            ev.append((datetime.strptime(t, '%Y-%m-%d %H:%M:%S'), e))
        except ValueError:
            pass
    if not ev:
        return None
    ev.sort()
    SH = timedelta(hours=4)
    days = defaultdict(list)
    for t, e in ev:
        days[(t - SH).date()].append((t, e))
    today_key = (NOW - SH).date()

    def mins(d, t):
        return round((t - datetime(d.year, d.month, d.day)).total_seconds() / 60)

    out = []
    for d in sorted(days):
        E = days[d]; spans = []; cur = None
        for t, e in E:
            if e == 'school_arrive':
                # a second "arrive" with no "leave" in between means the earlier one never had a real stay
                # (e.g. the bus passed the school and the leave event was missed): start again from the new one
                cur = t
            elif e == 'school_leave' and cur is not None:
                spans.append((cur, t)); cur = None
        live = False
        if cur is not None and d == today_key and NOW > cur:
            spans.append((cur, NOW)); live = True
        # GPS (150 m geofence) can flap at the school edge: a "leave" followed by a new "arrive"
        # with no arrival at home in between counts as still being at school.
        # any home event (arrive or leave) between two stays proves a trip home; the arrive automation is sometimes missed
        homes = [t for t, e in E if e in ('home_arrive', 'home_leave')]
        # passing the school on the bus: a stay under 15 min with no other stay within 60 min of it is dropped
        Q = timedelta(minutes=15); G = timedelta(minutes=60)
        spans = [(a_, b_) for i, (a_, b_) in enumerate(spans)
                 if b_ - a_ >= Q or (live and b_ == NOW)
                 or any(j != i and (abs(a_ - y) < G or abs(x - b_) < G) for j, (x, y) in enumerate(spans))]
        merged = []
        for a_, b_ in spans:
            if merged and not any(merged[-1][1] <= h <= a_ for h in homes):
                merged[-1] = (merged[-1][0], b_)
            else:
                merged.append((a_, b_))
        spans = merged
        if not spans:
            out.append({"d": d.isoformat(), "school": False}); continue
        fa = spans[0][0]; ll = spans[-1][1]
        hl = [t for t, e in E if e == 'home_leave' and t <= fa]; hl = hl[-1] if hl else None
        ha = [t for t, e in E if e == 'home_arrive' and t >= ll]; ha = ha[0] if ha else None
        cin = round((fa - hl).total_seconds() / 60) if hl and (fa - hl) < timedelta(minutes=30) else None
        cout = round((ha - ll).total_seconds() / 60) if ha and (ha - ll) < timedelta(minutes=30) else None
        hrs = sum((b - a).total_seconds() for a, b in spans) / 3600
        o = {"d": d.isoformat(), "school": True, "hl": mins(d, hl) if hl else None, "sa": mins(d, fa),
             "sl": mins(d, ll), "ha": mins(d, ha) if ha and not live else None,
             "hrs": round(hrs, 2), "spans": [[mins(d, a), mins(d, b)] for a, b in spans],
             "cin": cin, "cout": None if live else cout}
        if live:
            o["live"] = True
        out.append(o)
    last_ev = ev[-1]
    return {"days": out, "updated": last_ev[0].strftime('%Y-%m-%dT%H:%M'), "since": ev[0][0].strftime('%Y-%m-%d'),
            "lastEvent": [last_ev[0].strftime('%Y-%m-%dT%H:%M'), last_ev[1]]}


# ---------------- Weight ----------------
def build_weight(folder):
    ws = []
    # weight_YYYY-MM-DD.txt (date,weight_kg) is preferred; personal_daily_*.txt is the older format
    for f in sorted(glob.glob(os.path.join(folder, 'personal_daily_*.txt'))) + sorted(glob.glob(os.path.join(folder, 'weight_*.txt'))):
        try:
            r = list(csv.reader(open(f, encoding='utf-8-sig')))
        except Exception:
            continue
        if len(r) < 2:
            continue
        h = [x.strip() for x in r[0]]
        d = dict(zip(h, [x.strip() for x in r[1]]))
        w = d.get('weight_kg', '')
        if d.get('date') and w:
            try:
                ws.append([d['date'], round(float(w), 1)])
            except ValueError:
                pass
    # renpho_latest.txt: one line per RENPHO close, "<date>,<weight>" (date format may vary)
    rp = os.path.join(folder, 'renpho_latest.txt')
    if os.path.exists(rp):
        fmts = ['%Y-%m-%d %H:%M', '%Y-%m-%d %H:%M:%S', '%Y-%m-%d', '%Y/%m/%d %H:%M', '%Y/%m/%d %H:%M:%S', '%Y/%m/%d',
                '%b %d, %Y at %I:%M %p', '%b %d, %Y at %I:%M\u202f%p', '%b %d, %Y %I:%M %p', '%b %d, %Y',
                '%m/%d/%y, %I:%M %p', '%m/%d/%y %I:%M %p', '%m/%d/%y', '%Y年%m月%d日 %H:%M', '%Y年%m月%d日']
        for line in open(rp, encoding='utf-8-sig', errors='ignore'):
            line = line.strip().replace('\u202f', ' ')
            if ',' not in line:
                continue
            dpart, wpart = line.rsplit(',', 1)
            try:
                w = round(float(wpart.strip().split()[0]), 1)
            except (ValueError, IndexError):
                continue
            dpart = dpart.strip()
            for fm in fmts:
                try:
                    ws.append([datetime.strptime(dpart, fm.replace('\u202f', ' ')).strftime('%Y-%m-%d'), w])
                    break
                except ValueError:
                    pass
    if not ws:
        return None
    by_date = {}
    for d, w in ws:  # later files (weight_*.txt) win for the same date
        by_date[d] = w
    ws = sorted([d, w] for d, w in by_date.items())
    return {"w": ws, "src": "iPhone daily files"}


def same(a, b, ignore=('generated',)):
    if a is None or b is None:
        return False
    strip = lambda x: {k: v for k, v in x.items() if k not in ignore}
    return strip(a) == strip(b)


HOME = os.path.expanduser('~')
ICLOUD = os.path.join(HOME, 'Library/Mobile Documents/com~apple~CloudDocs/Personal_Data_Project/00_raw')


def run_local():
    """Build data.js next to this script for the local Mac app (run on every Dock click)."""
    here = os.path.dirname(os.path.abspath(__file__))
    iphone = os.path.join(ICLOUD, 'iphone')
    sb = os.path.join(ICLOUD, 'switchbot')
    cache = os.path.join(here, 'room_cache.json')
    # room: rebuild only when the SwitchBot exports changed (it is the slow part)
    files = sorted([os.path.basename(f), os.path.getsize(f)] for f in glob.glob(os.path.join(sb, '*.csv')))
    room = None
    try:
        old = json.load(open(cache))
        if sorted(map(list, old.get('files', []))) == files:
            room = old
    except Exception:
        pass
    if room is None:
        room = build_room(sb)
        if room:
            room['generated'] = GEN
            json.dump(room, open(cache, 'w'), separators=(',', ':'))
    data = {"room": room, "commute": build_commute(os.path.join(iphone, 'commute_events.csv')),
            "weight": build_weight(iphone), "generated": GEN}
    for k in ('commute', 'weight'):
        if data[k]:
            data[k]['generated'] = GEN
    tmp = os.path.join(here, 'data.js.tmp')
    with open(tmp, 'w') as fh:
        fh.write('window.__DATA=' + json.dumps(data, separators=(',', ':')) + ';')
    os.replace(tmp, os.path.join(here, 'data.js'))
    print('data.js written', GEN)


def main():
    import sys
    if '--local' in sys.argv:
        return  # local refresh on Dock click is turned off (Min asked for speed)
    ap = argparse.ArgumentParser()
    ap.add_argument('--needs-room', metavar='LISTING_JSON',
                    help='device_list_dir result for the SwitchBot folder; prints "yes" if room.json must be rebuilt')
    ap.add_argument('--iphone')
    ap.add_argument('--switchbot')
    ap.add_argument('--current', required=True)
    ap.add_argument('--out')
    a = ap.parse_args()
    if a.needs_room:
        try:
            lst = json.load(open(a.needs_room))
            have = sorted([e['name'], e.get('size')] for e in lst.get('entries', []) if e.get('name', '').lower().endswith('.csv'))
            room = json.load(open(os.path.join(a.current, 'room.json')))
            known = sorted([n, sz] for n, sz in room.get('files', []))
            print('no' if have and have == known else 'yes')
        except Exception:
            print('yes')
        return
    if not a.iphone or not a.out:
        ap.error('--iphone and --out are required')
    os.makedirs(a.out, exist_ok=True)

    def cur(name):
        p = os.path.join(a.current, name)
        try:
            return json.load(open(p))
        except Exception:
            return None

    changed, notes = [], {}
    built = {
        'commute.json': build_commute(os.path.join(a.iphone, 'commute_events.csv')),
        'weight.json': build_weight(a.iphone),
    }
    if a.switchbot:
        built['room.json'] = build_room(a.switchbot)
    for name, data in built.items():
        if data is None:
            notes[name] = 'no data found, kept current file'; continue
        old = cur(name)
        # commute changes every run while at school (live span); compare without the live clock
        if same(data, old):
            notes[name] = 'unchanged'; continue
        data['generated'] = GEN
        json.dump(data, open(os.path.join(a.out, name), 'w'), separators=(',', ':'))
        changed.append(name)
        notes[name] = 'updated'
    print(json.dumps({"changed": changed, "notes": notes, "generated": GEN}))


if __name__ == '__main__':
    main()
