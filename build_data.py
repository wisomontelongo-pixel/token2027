"""Descarga todas las ligas/competiciones disponibles para tu token en football-data.org"""
import json, math, os, time, urllib.request, datetime as dt

TOKEN = os.environ.get("FOOTBALL_DATA_TOKEN", "")
print("longitud token:", len(TOKEN.strip()))
UA = {"User-Agent": "Mozilla/5.0"}


def get(url, headers=None):
    req = urllib.request.Request(url, headers=headers or UA)
    with urllib.request.urlopen(req, timeout=40) as resp:
        return resp.read().decode("utf-8-sig")


def api(path):
    headers = {"X-Auth-Token": TOKEN.strip(), "User-Agent": "Mozilla/5.0"}
    data = json.loads(get("https://api.football-data.org/v4" + path, headers))
    # Respetar el límite de peticiones por minuto del plan gratuito
    time.sleep(7)
    return data


def avg(v):
    v = [x for x in v if x is not None]
    return round(sum(v) / len(v), 2) if v else None


def pois(l, k):
    return math.exp(-l) * (l ** k) / math.factorial(k)


def model(lh, la):
    P = [[pois(lh, i) * pois(la, j) for j in range(11)] for i in range(11)]
    T = sum(map(sum, P))
    f = lambda c: round(100 * sum(P[i][j] for i in range(11) for j in range(11) if c(i, j)) / T)
    return {
        "home": f(lambda i, j: i > j),
        "draw": f(lambda i, j: i == j),
        "away": f(lambda i, j: i < j),
        "btts": f(lambda i, j: i > 0 and j > 0),
        "over25": f(lambda i, j: i + j > 2),
        "over35": f(lambda i, j: i + j > 3),
        "xg_home": round(lh, 2),
        "xg_away": round(la, 2),
    }


def team_goal_stats(fin_matches, tid):
    g = [x for x in fin_matches if tid in (x["homeTeam"]["id"], x["awayTeam"]["id"])]
    pairs = []
    for x in g:
        ft = x.get("score", {}).get("fullTime", {})
        hg, ag = ft.get("home"), ft.get("away")
        if hg is None or ag is None:
            continue
        if x["homeTeam"]["id"] == tid:
            pairs.append((hg, ag))
        else:
            pairs.append((ag, hg))
    if not pairs:
        return {"n": 0}
    return {
        "n": len(pairs),
        "gf": avg([p[0] for p in pairs]),
        "ga": avg([p[1] for p in pairs]),
        "btts": round(100 * sum(p[0] > 0 and p[1] > 0 for p in pairs) / len(pairs)),
        "over25": round(100 * sum(sum(p) > 2.5 for p in pairs) / len(pairs)),
        "form": "".join("W" if p[0] > p[1] else "D" if p[0] == p[1] else "L" for p in pairs[-5:]),
    }


def main():
    os.makedirs("data", exist_ok=True)
    today = dt.date.today()
    frm, to = today - dt.timedelta(days=7), today + dt.timedelta(days=30)

    try:
        comps = api("/competitions").get("competitions", [])
    except Exception as e:
        print("Error al listar competiciones:", e)
        comps = []

    print("Competiciones recibidas de tu API:", len(comps))
    out = []

    for c in comps:
        code = c.get("code")
        comp_name = c.get("name") or code
        if not code:
            continue

        try:
            ms = api(f"/competitions/{code}/matches?dateFrom={frm}&dateTo={to}").get("matches", [])
            fin = api(f"/competitions/{code}/matches?status=FINISHED").get("matches", [])
        except Exception as e:
            print(f"{code} ({comp_name}) falló en partidos:", e)
            continue

        table = {}
        try:
            standings_data = api(f"/competitions/{code}/standings").get("standings", [])
            for s in standings_data:
                if s.get("type") == "TOTAL":
                    for row in s.get("table", []):
                        table[row["team"]["id"]] = row
        except Exception:
            # Algunas competiciones tipo copa no tienen clasificación TOTAL
            table = {}

        print(f"{code} - {comp_name}: {len(ms)} partidos en rango")

        for m in ms:
            H, A = m["homeTeam"], m["awayTeam"]
            hs_goals = team_goal_stats(fin, H["id"])
            as_goals = team_goal_stats(fin, A["id"])

            st = {
                "home": hs_goals,
                "away": as_goals,
                "form_home": hs_goals.get("form", ""),
                "form_away": as_goals.get("form", ""),
            }
            if hs_goals.get("gf") is not None and as_goals.get("gf") is not None:
                st["model"] = model(
                    (hs_goals["gf"] + as_goals["ga"]) / 2,
                    (as_goals["gf"] + hs_goals["ga"]) / 2,
                )

            item = {
                "id": m["id"],
                "comp": comp_name,
                "comp_code": code,
                "area": (c.get("area") or {}).get("name"),
                "date": m["utcDate"],
                "status": m["status"],
                "matchday": m.get("matchday"),
                "home": {"id": H["id"], "name": H["name"], "crest": H.get("crest")},
                "away": {"id": A["id"], "name": A["name"], "crest": A.get("crest")},
                "score": m.get("score", {}).get("fullTime"),
                "table": {
                    "home": {k: table.get(H["id"], {}).get(k) for k in ("position", "points", "playedGames", "goalDifference")},
                    "away": {k: table.get(A["id"], {}).get(k) for k in ("position", "points", "playedGames", "goalDifference")},
                },
                "stats": st,
            }
            out.append(item)

    out.sort(key=lambda x: x["date"])
    now_iso = dt.datetime.now(dt.timezone.utc).isoformat().replace("+00:00", "Z")
    with open("data/matches.json", "w", encoding="utf-8") as f:
        json.dump({"updated": now_iso, "matches": out}, f, ensure_ascii=False, indent=1)
    print(len(out), "partidos guardados en total")


if __name__ == "__main__":
    main()
