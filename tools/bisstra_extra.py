#!/usr/bin/env python3
"""ASB-Abschnitte und Äste (BASt BISStra, CC BY 4.0) für alle Autobahnen der App aus dem aktuellen BISStra-Stand.
Aufruf: bisstra_extra.py <BFStr_Netz_*.gpkg>  → werkdaten/asb/<datei>.json und werkdaten/asb/stand.json
- Gebiet NL Südwest: Auswahl über die bisherigen Daten (gleiche Kennung oder Lage ≤ 300 m an der bisherigen Strecke),
  so bleibt das Gebiet gleich und neu nummerierte Abschnitte werden erkannt. Bei auffälligem Rückgang bleibt die Datei unverändert.
- Zusatzstrecke: A 8 Landesgrenze BW/BY – km 78 (Rechteck außerhalb BW)."""
import sqlite3, struct, json, math, sys, os, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ZUSATZ = [dict(datei='A8BY', str='A8', ref='A 8', box=(48.05, 9.90, 48.70, 10.56))]   # s, w, n, e – A 8 Landesgrenze BW/BY bis km 78
DB = sys.argv[1]
c = sqlite3.connect(f'file:{DB}?mode=ro', uri=True)
tabs = [r[0] for r in c.execute("select name from sqlite_master where type='table'")]
SK = next(t for t in tabs if re.match(r'BFStr_Netz_SK$', t)); NKT = next(t for t in tabs if re.match(r'BFStr_Netz_NK$', t))
ver = re.search(r'v(\d{4}q\d)', os.path.basename(DB)); ver = ver.group(1) if ver else '?'
rings = json.load(open(os.path.join(ROOT, 'werkdaten', 'gebiet.json')))['bw']

def utm2ll(x, y, zone=32):   # ETRS89 / UTM 32N → WGS84 (GRS80)
    a = 6378137.0; f = 1 / 298.257222101; e2 = f * (2 - f); k0 = 0.9996; ep2 = e2 / (1 - e2)
    x -= 500000.0; m = y / k0; mu = m / (a * (1 - e2 / 4 - 3 * e2 ** 2 / 64 - 5 * e2 ** 3 / 256))
    e1 = (1 - math.sqrt(1 - e2)) / (1 + math.sqrt(1 - e2))
    p1 = mu + (3 * e1 / 2 - 27 * e1 ** 3 / 32) * math.sin(2 * mu) + (21 * e1 ** 2 / 16 - 55 * e1 ** 4 / 32) * math.sin(4 * mu) + (151 * e1 ** 3 / 96) * math.sin(6 * mu) + (1097 * e1 ** 4 / 512) * math.sin(8 * mu)
    n1 = a / math.sqrt(1 - e2 * math.sin(p1) ** 2); t1 = math.tan(p1) ** 2; c1 = ep2 * math.cos(p1) ** 2
    r1 = a * (1 - e2) / (1 - e2 * math.sin(p1) ** 2) ** 1.5; d = x / (n1 * k0)
    lat = p1 - (n1 * math.tan(p1) / r1) * (d ** 2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1 ** 2 - 9 * ep2) * d ** 4 / 24 + (61 + 90 * t1 + 298 * c1 + 45 * t1 ** 2 - 252 * ep2 - 3 * c1 ** 2) * d ** 6 / 720)
    lon = (d - (1 + 2 * t1 + c1) * d ** 3 / 6 + (5 - 2 * c1 + 28 * t1 - 3 * c1 ** 2 + 8 * ep2 + 24 * t1 ** 2) * d ** 5 / 120) / math.cos(p1)
    return math.degrees(lat), (zone - 1) * 6 - 180 + 3 + math.degrees(lon)

def parse(blob):   # GeoPackage-Geometrie → Liste von Linien [(x,y),...]
    flags = blob[3]; env = (flags >> 1) & 7; off = 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}[env]
    w = blob[off:]; lines = []
    def rd(o):
        bo = '<' if w[o] == 1 else '>'; t = struct.unpack(bo + 'I', w[o + 1:o + 5])[0] % 1000; o += 5
        if t == 2:
            n = struct.unpack(bo + 'I', w[o:o + 4])[0]; o += 4
            pts = [struct.unpack(bo + 'dd', w[o + 16 * i:o + 16 * i + 16]) for i in range(n)]; lines.append(pts); return o + 16 * n
        if t == 5:
            n = struct.unpack(bo + 'I', w[o:o + 4])[0]; o += 4
            for _ in range(n): o = rd(o)
            return o
        raise ValueError('Geometrietyp %d' % t)
    rd(0); return lines

def dp(pts, tol):
    if len(pts) < 3: return pts
    (ax, ay), (bx, by) = pts[0], pts[-1]; L = math.hypot(bx - ax, by - ay) or 1e-9; im, dm = 0, -1
    for i in range(1, len(pts) - 1):
        px, py = pts[i]; dd = abs((by - ay) * (px - ax) - (bx - ax) * (py - ay)) / L
        if dd > dm: dm, im = dd, i
    return dp(pts[:im + 1], tol)[:-1] + dp(pts[im:], tol) if dm > tol else [pts[0], pts[-1]]

def inbw(la, lo):
    ins = False
    for r in rings:
        j = len(r) - 1
        for i in range(len(r)):
            ay, ax = r[i]; by, bx = r[j]
            if (ay > la) != (by > la) and lo < (bx - ax) * (la - ay) / (by - ay) + ax: ins = not ins
            j = i
    return ins

nk = {k: (n, x, y) for k, n, x, y in c.execute(f"select NK_Kennung,NK_Name,NK_x_utm32N,NK_y_utm32N from {NKT}")}
A = os.path.join(ROOT, 'werkdaten', 'asb'); os.makedirs(A, exist_ok=True)

def hav(a, b, c_, d):
    r = math.radians; x = math.sin(r(c_ - a) / 2) ** 2 + math.cos(r(a)) * math.cos(r(c_)) * math.sin(r(d - b) / 2) ** 2
    return 12742000 * math.asin(math.sqrt(x))

def gebietsfilter(alt):   # bisherige Daten → (Kennungen, Nähe-Test ≤ 300 m)
    kenn = {o['k'] for o in alt}; grid = {}
    for o in alt:
        for la, lo in o['p']: grid.setdefault((int(la // 0.004), int(lo // 0.006)), []).append((la, lo))
    def nah(la, lo):
        a, b = int(la // 0.004), int(lo // 0.006)
        return any(hav(la, lo, pa, po) < 300 for x in (-1, 0, 1) for y in (-1, 0, 1) for pa, po in grid.get((a + x, b + y), ()))
    return kenn, nah

FEHLER = []
JOBS = [dict(z, art='box') for z in ZUSATZ]
for f in sorted(os.listdir(A)):
    d = f[:-5]
    if not f.endswith('.json') or f == 'stand.json' or any(z['datei'] == d for z in ZUSATZ): continue
    alt = json.load(open(os.path.join(A, f)))
    if not alt: continue
    ref = alt[0]['r']; JOBS.append(dict(datei=d, str=ref.replace(' ', ''), ref=ref, art='alt', alt=alt))

for z in JOBS:
    out = []
    if z['art'] == 'box': s, w_, n_, e = z['box']
    else: kenn_alt, nah = gebietsfilter(z['alt'])
    for kenn, L, sub, g in c.execute(f"select Sk_Kennung,Sk_Laenge_m,Sk_Subtyp_Text,geom from {SK} where Str_Kennung=? and Sk_Achse='Bestandsachse' and Sk_Subtyp_Text in ('Abschnitt','Ast')", (z['str'],)):
        lines = parse(g); pts = lines[0][:]
        for l in lines[1:]: pts += l[1:] if l[0] == pts[-1] else l
        ll = [utm2ll(x, y) for x, y in pts[::max(1, len(pts) // 12)]] + [utm2ll(*pts[-1])]
        if z['art'] == 'box':
            hit = sum(1 for la, lo in ll if s <= la <= n_ and w_ <= lo <= e and not inbw(la, lo))
            if hit < 0.3 * len(ll): continue
        elif kenn not in kenn_alt:
            hit = sum(1 for la, lo in ll if nah(la, lo))
            if hit < 0.6 * len(ll): continue
        glen = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1))
        n1, n2 = kenn[:7], kenn[8:15]
        if sub == 'Abschnitt' and n1 in nk and n2 in nk and math.dist(pts[0], nk[n2][1:]) < math.dist(pts[0], nk[n1][1:]): pts = pts[::-1]
        o = {"k": kenn, "r": z['ref'], "L": L, "g": round(glen)}
        if sub == 'Ast': o["t"] = "Ast"
        o.update({"n1": nk.get(n1, ("",))[0] or "", "n2": nk.get(n2, ("",))[0] or "", "p": [[round(a, 6), round(b, 6)] for a, b in (utm2ll(x, y) for x, y in dp(pts, 1.5))]})
        out.append(o)
    ab = [o for o in out if 't' not in o]
    info = f"{z['datei']} BISStra {ver}: {len(ab)} Abschnitte {round(sum(o['L'] for o in ab) / 1000, 1)} km, {len(out) - len(ab)} Äste"
    if z['art'] == 'alt':
        ab0 = [o for o in z['alt'] if 't' not in o]; km0 = sum(o['L'] for o in ab0) / 1000; km1 = sum(o['L'] for o in ab) / 1000
        info += f" (bisher {len(ab0)} Abschnitte {round(km0, 1)} km)"
        if km1 < 0.9 * km0 or km1 > 1.15 * km0 or not ab:
            print(info, '→ Abweichung zu groß, Datei bleibt unverändert'); FEHLER.append(z['datei']); continue
    json.dump(out, open(os.path.join(A, z['datei'] + '.json'), 'w'), separators=(',', ':'), ensure_ascii=False)
    print(info)
json.dump({'bisstra': ver if not FEHLER else ver + ' (teilweise)', 'unveraendert': FEHLER}, open(os.path.join(A, 'stand.json'), 'w'), ensure_ascii=False)
print('Stand', ver, '– unverändert:', ', '.join(FEHLER) or 'keine')
