import json
import re
import time
import urllib.parse
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

API = "https://api.deezer.com"
DATA = Path(__file__).parent / "data"
CACHE_FILE = DATA / "raw_cache.json"
MAX_DEPTH = 2          #  max réteg
HU_MAX_DEPTH = 3       # magyar előadoknál a réteg
SLEEP = 0.13           # tiltás ellen

## Kiinduló zenekarok
SEEDS = [
    "Quimby", "Kispál és a Borz", "Kiscsillag", "Hiperkarma",
    "Heaven Street Seven", "Péterfy Bori & Love Band", "Vad Fruttik",
    "Esti Kornél", "Platon Karataev", "Elefánt", "Margaret Island",
    "Middlemist Red", "Lóci játszik", "Konyha", "Bagossy Brothers Company",
    "Carson Coma", "Blahalouisiana", "Ivan & The Parazol", "Mary Popkids",
    "Belau", "Galaxisok", "30Y", "Csaknekedkislány", "Kaukázus", "Óriás",
    "Anna and the Barbies", "Magashegyi Underground", "Intim Torna Illegál",
    "The Biebers", "Fran Palermo", "Analog Balaton", "Pál Utcai Fiúk",
]

FRESH_RUN = not CACHE_FILE.exists()   # nincs cache -> minden adat most jön az API-ból
cache = {} if FRESH_RUN else json.loads(CACHE_FILE.read_text())


def get(path: str) -> dict:
    
    if path in cache:
        return cache[path]
    for attempt in range(5):
        with urllib.request.urlopen(API + path, timeout=20) as r:
            data = json.load(r)
        time.sleep(SLEEP)
        if "error" in data and data["error"].get("code") == 4:  # kvóta
            time.sleep(5)
            continue
        cache[path] = data
        return data
    raise RuntimeError(f"Sikertelen kérés: {path}")


def norm(s: str) -> str:
    return s.casefold().replace("&", "and").replace(" ", "")


def find_artist(name: str):
    q = urllib.parse.quote(name)
    res = get(f"/search/artist?q={q}&limit=10").get("data", [])
    exact = [a for a in res if norm(a["name"]) == norm(name)]
    pool = exact or res
    return max(pool, key=lambda a: a["nb_fan"]) if pool else None


def fetch_details(nodes):
    
    for i, aid in enumerate(nodes, 1):
        get(f"/artist/{aid}/related?limit=50")
        get(f"/artist/{aid}/albums?limit=25")
        if i % 200 == 0:
            CACHE_FILE.write_text(json.dumps(cache))
    CACHE_FILE.write_text(json.dumps(cache))


def main():
    DATA.mkdir(exist_ok=True)
    nodes = {}

    # 0. szint: seedek
    frontier = []
    for name in SEEDS:
        a = find_artist(name)
        if a is None:
            print(f"  ! nem található: {name}")
            continue
        if a["id"] not in nodes:
            nodes[a["id"]] = dict(id=a["id"], name=a["name"], nb_fan=a["nb_fan"],
                                  nb_album=a.get("nb_album"), depth=0, is_seed=True)
            frontier.append(a["id"])
        print(f"  seed: {name!r} -> {a['name']} ({a['nb_fan']} rajongó)")

    # hólabda (0..MAX_DEPTH szint, minden előadóból)
    depth = 0
    while frontier and depth < MAX_DEPTH:
        nxt = []
        for aid in frontier:
            for r in get(f"/artist/{aid}/related?limit=50").get("data", []):
                if r["id"] not in nodes:
                    nodes[r["id"]] = dict(id=r["id"], name=r["name"], nb_fan=r["nb_fan"],
                                          nb_album=r.get("nb_album"), depth=depth + 1,
                                          is_seed=False)
                    nxt.append(r["id"])
        print(f"szint {depth}: {len(frontier)} előadó kibontva, összesen {len(nodes)} csúcs")
        frontier = nxt
        depth += 1
    fetch_details(nodes)

    # magyar bővítés: csak a magyarnak minősített előadókat bontjuk tovább
    for depth in range(MAX_DEPTH, HU_MAX_DEPTH):
        hu = classify_hungarian(nodes)
        frontier = [i for i, n in nodes.items() if n["depth"] == depth and i in hu]
        added = 0
        for aid in frontier:
            for r in get(f"/artist/{aid}/related?limit=50").get("data", []):
                if r["id"] not in nodes:
                    nodes[r["id"]] = dict(id=r["id"], name=r["name"], nb_fan=r["nb_fan"],
                                          nb_album=r.get("nb_album"), depth=depth + 1,
                                          is_seed=False)
                    added += 1
        print(f"magyar bővítés, szint {depth}: {len(frontier)} magyar előadó kibontva, "
              f"+{added} új csúcs, összesen {len(nodes)}")
        fetch_details(nodes)

    # élek: minden előadó teljes ajánlólistájából a gyűjtött csúcsokra mutatók (lezárás)
    edges = []
    for aid in nodes:
        for rank, r in enumerate(get(f"/artist/{aid}/related?limit=50").get("data", []), start=1):
            if r["id"] in nodes:
                edges.append(dict(source=aid, target=r["id"], rank=rank))

    # műfaj: a leggyakoribb album-műfaj
    genres = {g["id"]: g["name"] for g in get("/genre")["data"]}
    for aid, n in nodes.items():
        albums = get(f"/artist/{aid}/albums?limit=25").get("data", [])
        c = Counter(genres.get(al.get("genre_id"), "Ismeretlen")
                    for al in albums if al.get("genre_id", -1) > 0)
        n["genre"] = c.most_common(1)[0][0] if c else "Ismeretlen"
    CACHE_FILE.write_text(json.dumps(cache))

    nodes_df = pd.DataFrame(nodes.values())
    edges_df = pd.DataFrame(edges).drop_duplicates(["source", "target"])
    nodes_df.to_csv(DATA / "nodes.csv", index=False)
    edges_df.to_csv(DATA / "edges.csv", index=False)
    # a gyűjtés dátuma csak friss (cache nélküli) futásnál változik
    if FRESH_RUN or not (DATA / "collected_at.txt").exists():
        (DATA / "collected_at.txt").write_text(datetime.now(timezone.utc).isoformat())
    print(f"Teljes gyűjtés: {len(nodes_df)} csúcs, {len(edges_df)} él")

    hungarian_filter(nodes_df, edges_df)



# Az angolul éneklő magyar zenekarok (pl. Platon Karataev, Middlemist Red,
# Belau) "hasonló előadói" többnyire külföldiek, így a hólabda kifut a
# nemzetközi indie-szcénába. A Deezer nem ad meg országot, ezért két jel
# kombinációjával döntünk:
#   (a) nyelvi jel: az albumcímek / előadónév legalább 30%-a magyar ékezetes
#       betűt vagy gyakori magyar szót tartalmaz, és <10%-uk tartalmaz nem
#       magyar ékezetet (à, ñ, ä, ø, ð ...);
#   (b) szomszédsági jel: az előadó teljes 20-as ajánlólistájának legalább
#       40%-a magyar -> magyar; ha 15% alatt van, a nyelvi jel tévesnek
#       tekintendő (pl. angol előadó magyar ékezet nélküli, de "é"-s címmel).
# A 0. szintű (kézzel választott) seedek mindig magyarok.

HU_CHARS = set("áéíóöőúüű")
FOREIGN_CHARS = set("àèêëçñãõâîôûäåøæðþßìòùï")
HU_WORDS = re.compile(
    r"\b(és|nem|meg|egy|vagy|hogy|én|már|még|szerelem|élő|koncert|dal|dalok|"
    r"nagy|kis|nap|éjjel|szív|vagyok|leszek|lesz|minden|semmi|soha|mindig|itt|"
    r"ott|úgy|így|van|volt|ezt|azt|mint|neked|nekem|velem|veled|kell|csak|jó|"
    r"rossz|új|régi|mama|lány|fiú|világ|város|haza|nyár|tél|ősz|tavasz)\b")

# Ugyanaz az előadó több Deezer-profillal -> összevonás (alias -> fő név) (első futás utáni tapasztalatokból)
ALIASES = {
    "Rúzsa Magdi": "Rúzsa Magdolna",
    "Ferenc Demjén": "Demjén Ferenc",
    "Péter Máté": "Máté Péter",
    "Edda Mûvek": "Edda",
    "Gábor Presser": "Presser Gábor",
    "Presser Gabor": "Presser Gábor",
}


def language_signal(aid, name):
    albums = cache.get(f"/artist/{aid}/albums?limit=25", {}).get("data", [])
    titles = [a["title"].lower() for a in albums] + [name.lower()]
    hu = sum(any(c in HU_CHARS for c in t) or bool(HU_WORDS.search(t)) for t in titles)
    fo = sum(any(c in FOREIGN_CHARS for c in t) for t in titles)
    return hu / len(titles), fo / len(titles)


def classify_hungarian(nodes):
    """nodes: {id: {name, is_seed, ...}} -> a magyarnak minősített id-k halmaza."""
    ids = list(nodes)
    seeds = {i for i in ids if nodes[i]["is_seed"]}
    related = {i: [r["id"] for r in cache[f"/artist/{i}/related?limit=50"].get("data", [])] for i in ids}
    lang = {i: language_signal(i, nodes[i]["name"]) for i in ids}

    hu = {i for i in ids if lang[i][0] >= 0.3 and lang[i][1] < 0.1} | seeds
    for _ in range(50):
        new = set(hu)
        for i in ids:
            frac = sum(x in hu for x in related[i]) / max(1, len(related[i]))
            if frac >= 0.4:
                new.add(i)
            elif frac < 0.15 and i not in seeds:
                new.discard(i)
        if new == hu:
            break
        hu = new
    return hu


def hungarian_filter(nodes_df, edges_df):
    ids = list(nodes_df["id"])
    related = {i: [r["id"] for r in cache[f"/artist/{i}/related?limit=50"].get("data", [])] for i in ids}
    lang = {i: language_signal(i, n) for i, n in zip(ids, nodes_df["name"])}
    hu = classify_hungarian(nodes_df.set_index("id")[["name", "is_seed"]].to_dict("index"))

    nodes_df = nodes_df.assign(
        hu_lang=[round(lang[i][0], 2) for i in ids],
        hu_neighbour_frac=[round(sum(x in hu for x in related[i]) / max(1, len(related[i])), 2) for i in ids],
        is_hu=[i in hu for i in ids])
    nodes_df.to_csv(DATA / "nodes.csv", index=False)

    # magyar részhálózat + duplikált profilok összevonása
    nh = nodes_df[nodes_df["is_hu"]].copy()
    nh["canon"] = nh["name"].map(lambda s: ALIASES.get(s, s))
    keep_id = nh.sort_values("nb_fan", ascending=False).groupby("canon")["id"].first()
    remap = {r.id: keep_id[r.canon] for r in nh.itertuples()}
    agg = nh.groupby("canon").agg(nb_fan=("nb_fan", "sum"), depth=("depth", "min"),
                                  is_seed=("is_seed", "any")).reset_index()
    main = nh.set_index("id").loc[keep_id.values, ["name", "nb_album", "genre", "hu_lang", "hu_neighbour_frac"]]
    main["canon"] = main["name"].map(lambda s: ALIASES.get(s, s))
    nh_out = agg.merge(main.reset_index(), on="canon").drop(columns="name").rename(columns={"canon": "name"})
    nh_out = nh_out[["id", "name", "nb_fan", "nb_album", "depth", "is_seed", "genre", "hu_lang", "hu_neighbour_frac"]]

    eh = edges_df[edges_df["source"].isin(remap) & edges_df["target"].isin(remap)].copy()
    eh["source"] = eh["source"].map(remap)
    eh["target"] = eh["target"].map(remap)
    eh = eh[eh["source"] != eh["target"]].sort_values("rank").drop_duplicates(["source", "target"])

    nh_out.to_csv(DATA / "nodes_hu.csv", index=False)
    eh.to_csv(DATA / "edges_hu.csv", index=False)
    print(f"Magyar részhálózat: {len(nh_out)} csúcs, {len(eh)} irányított él "
          f"({len(nh) - len(nh_out)} duplikált profil összevonva)")


if __name__ == "__main__":
    main()
