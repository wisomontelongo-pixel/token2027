"""Descarga datos reales (football-data.org + football-data.co.uk) y genera data/matches.json"""
import csv, io, json, os, re, math, difflib, unicodedata, urllib.request, datetime as dt
TOKEN = os.environ.get("FOOTBALL_DATA_TOKEN", "")
UA = {"User-Agent": "Mozilla/5.0"}

def get(url, headers=None):
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers or UA), timeout=40).read().decode("utf-8-sig")
def api(path):
    return json.loads(get("https://api.football-data.org/v4" + path, {"X-Auth-Token": TOKEN.strip(), "User-Agent":"Mozilla/5.0"}))

ALIAS = {"athmadrid": "atletico", "atleticomadrid": "atletico", "athbilbao": "athletic", "athleticclub": "athletic",
         "betis": "realbetis", "sociedad": "realsociedad", "vallecano": "rayovallecano", "celta": "celtavigo",
         "espanol": "espanyol", "oviedo": "realoviedo", "mallorca": "realmallorca", "valladolid": "realvalladolid"}
def canon(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if unicodedata.category(c) != "Mn")
    s = re.sub(r"\b(fc|cf|ud|cd|rcd|rc|sd|ca|club|de|deportivo|balompie)\b", "", s)
    s = re.sub(r"[^a-z]", "", s)
    return ALIAS.get(s, s)
def match_team(name, teams):
    k = canon(name); keys = {canon(t): t for t in teams}
    if k in keys: return keys[k]
    for kk, t in keys.items():
        if len(kk) > 3 and (kk in k or k in kk): return t
    m = difflib.get_close_matches(k, list(keys), n=1, cutoff=0.6)
    return keys[m[0]] if m else None

def season_codes():
    t = dt.date.today(); y = t.year if t.month >= 7 else t.year - 1
    return [f"{(y - i) % 100:02d}{(y - i + 1) % 100:02d}" for i in range(3)]
def parse_date(s):
    for f in ("%d/%m/%Y", "%d/%m/%y"):
        try: return dt.datetime.strptime(s, f).date()
        except ValueError: pass
def load_csv(code):
    try: rows = list(csv.DictReader(io.StringIO(get(f"https://www.football-data.co.uk/mmz4281/{code}/SP1.csv"))))
    except Exception as e: print("CSV", code, "falló:", e); return []
    out = []
    for r in rows:
        d = parse_date(r.get("Date", ""))
        if d and r.get("FTHG", "") != "": r["_d"] = d; out.append(r)
    return sorted(out, key=lambda r: r["_d"])

def num(r, k):
    try: return float(r[k])
    except (KeyError, ValueError, TypeError): return None
def avg(v):
    v = [x for x in v if x is not None]; return round(sum(v) / len(v), 2) if v else None

def venue_stats(rows, team, venue):
    h = venue == "home"; mine = [r for r in rows if r["HomeTeam" if h else "AwayTeam"] == team]
    a, b = ("H", "A") if h else ("A", "H")
    g = lambda pre, r: num(r, pre)
    s = {"n": len(mine),
         "gf": avg([g("FTHG" if h else "FTAG", r) for r in mine]), "ga": avg([g("FTAG" if h else "FTHG", r) for r in mine]),
         "shots": avg([g(a + "S", r) for r in mine]), "shots_against": avg([g(b + "S", r) for r in mine]),
         "sot": avg([g(a + "ST", r) for r in mine]), "sot_against": avg([g(b + "ST", r) for r in mine]),
         "corners": avg([g(a + "C", r) for r in mine]), "corners_against": avg([g(b + "C", r) for r in mine]),
         "fouls": avg([g(a + "F", r) for r in mine]), "yellow": avg([g(a + "Y", r) for r in mine]), "red": avg([g(a + "R", r) for r in mine])}
    if mine:
        s["btts"] = round(100 * sum(num(r, "FTHG") > 0 and num(r, "FTAG") > 0 for r in mine) / len(mine))
        s["over25"] = round(100 * sum(num(r, "FTHG") + num(r, "FTAG") > 2.5 for r in mine) / len(mine))
    return s

def result(r, team):
    gf, ga = (num(r, "FTHG"), num(r, "FTAG")) if r["HomeTeam"] == team else (num(r, "FTAG"), num(r, "FTHG"))
    return "W" if gf > ga else "D" if gf == ga else "L"
def form(rows, team, n=5):
    return "".join(result(r, team) for r in [r for r in rows if team in (r["HomeTeam"], r["AwayTeam"])][-n:])
def away_streak(rows, team):
    k = 0
    for r in reversed([r for r in rows if r["AwayTeam"] == team]):
        if result(r, team) == "W": k += 1
        else: break
    return k

def pois(l, k): return math.exp(-l) * l ** k / math.factorial(k)
def model(lh, la):
    P = [[pois(lh, i) * pois(la, j) for j in range(11)] for i in range(11)]; T = sum(map(sum, P))
    f = lambda c: round(100 * sum(P[i][j] for i in range(11) for j in range(11) if c(i, j)) / T)
    return {"home": f(lambda i, j: i > j), "draw": f(lambda i, j: i == j), "away": f(lambda i, j: i < j),
            "btts": f(lambda i, j: i > 0 and j > 0), "over25": f(lambda i, j: i + j > 2), "over35": f(lambda i, j: i + j > 3),
            "xg_home": round(lh, 2), "xg_away": round(la, 2)}

def main():
        print("longitud token:" ,
    len(TOKEN.strip()))
    today = dt.date.today(); frm, to = today - dt.timedelta(days=7), today + dt.timedelta(days=30)
    rows_by_season = [load_csv(c) for c in season_codes()]; cur = rows_by_season[0]; allrows = sum(rows_by_season, [])
    teams = {r["HomeTeam"] for r in cur} | {r["AwayTeam"] for r in cur}
    out = []
    for code, comp in (("PD", "LaLiga"), ("CL", "Champions")):
        try:
            ms = api(f"/competitions/{code}/matches?dateFrom={frm}&dateTo={to}")["matches"]
            fin = api(f"/competitions/{code}/matches?status=FINISHED")["matches"] if code == "CL" else []
            table = {t["team"]["id"]: t for s in api(f"/competitions/{code}/standings")["standings"] if s["type"] == "TOTAL" for t in s["table"]}
        except Exception as e:
            print(code, "falló:", e); continue
        for m in ms:
            H, A = m["homeTeam"], m["awayTeam"]
            item = {"id": m["id"], "comp": comp, "date": m["utcDate"], "status": m["status"], "matchday": m.get("matchday"),
                    "home": {"id": H["id"], "name": H["name"], "crest": H.get("crest")},
                    "away": {"id": A["id"], "name": A["name"], "crest": A.get("crest")},
                    "score": m["score"]["fullTime"],
                    "table": {"home": {k: table.get(H["id"], {}).get(k) for k in ("position", "points", "playedGames", "goalDifference")},
                              "away": {k: table.get(A["id"], {}).get(k) for k in ("position", "points", "playedGames", "goalDifference")}}}
            if code == "PD":
                th, ta = match_team(H["name"], teams), match_team(A["name"], teams)
                if th and ta and cur:
                    hs, as_ = venue_stats(cur, th, "home"), venue_stats(cur, ta, "away")
                    h2h = [r for r in allrows if {r["HomeTeam"], r["AwayTeam"]} == {th, ta}][-8:]
                    st = {"csv_names": [th, ta], "home": hs, "away": as_, "form_home": form(cur, th), "form_away": form(cur, ta),
                          "away_streak": away_streak(cur, ta),
                          "h2h": [{"date": str(r["_d"]), "home": r["HomeTeam"], "away": r["AwayTeam"], "hg": int(r["FTHG"]), "ag": int(r["FTAG"])} for r in reversed(h2h)]}
                    if hs["gf"] is not None and as_["gf"] is not None:
                        st["model"] = model((hs["gf"] + as_["ga"]) / 2, (as_["gf"] + hs["ga"]) / 2)
                    item["stats"] = st
            else:
                def cl(tid):
                    g = [x for x in fin if tid in (x["homeTeam"]["id"], x["awayTeam"]["id"])]
                    f = [(x["score"]["fullTime"]["home"], x["score"]["fullTime"]["away"]) if x["homeTeam"]["id"] == tid else (x["score"]["fullTime"]["away"], x["score"]["fullTime"]["home"]) for x in g]
                    f = [p for p in f if p[0] is not None]
                    if not f: return {"n": 0}
                    return {"n": len(f), "gf": avg([p[0] for p in f]), "ga": avg([p[1] for p in f]),
                            "btts": round(100 * sum(p[0] > 0 and p[1] > 0 for p in f) / len(f)), "over25": round(100 * sum(sum(p) > 2.5 for p in f) / len(f)),
                            "form": "".join("W" if p[0] > p[1] else "D" if p[0] == p[1] else "L" for p in f[-5:])}
                item["stats"] = {"home": cl(H["id"]), "away": cl(A["id"]), "cl_only_goals": True}
            out.append(item)
    out.sort(key=lambda x: x["date"])
    json.dump({"updated": dt.datetime.utcnow().isoformat() + "Z", "matches": out}, open("data/matches.json", "w"), ensure_ascii=False, indent=1)
    print(len(out), "partidos guardados")
main()
