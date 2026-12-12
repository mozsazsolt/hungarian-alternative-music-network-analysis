# hungarian-alternative-music-network-analysis

Network analysis of the Hungarian alternative music scene using Python, graph theory and data collected from the Deezer API.

A magyar alternatív zenei szcéna hasonlósági hálózatának elemzése, a Hálózatelemzés tárgy beadandója.
A csúcsok előadók, az `A → B` irányított él azt jelenti, hogy a Deezer az *A* előadó oldalán *B*-t „hasonló előadóként” ajánlja.
Az elemzés nyelve magyar.

## Tartalom

| Fájl | Leírás |
|---|---|
| [`collect_deezer.py`](collect_deezer.py) | Adatgyűjtés a Deezer nyilvános API-jából hólabda-mintavétellel (32 kézzel választott seed zenekarból), majd a magyar előadók kiszűrése |
| [`network-analysis.ipynb`](network-analysis.ipynb) | A teljes elemzés, futtatott kimenetekkel és ábrákkal |
| [`data/nodes.csv`](data/nodes.csv) | A teljes gyűjtés (1369 előadó, magyar és külföldi) |
| [`data/edges.csv`](data/edges.csv) | A teljes gyűjtés élei (16 229 irányított ajánlás) |
| [`data/nodes_hu.csv`](data/nodes_hu.csv) | A magyar részhálózat csúcsai (241 előadó, duplikált profilok összevonva) |
| [`data/edges_hu.csv`](data/edges_hu.csv) | A magyar részhálózat élei (4579 irányított ajánlás, `rank` = helyezés az ajánlólistán) |
| [`data/collected_at.txt`](data/collected_at.txt) | Az adatgyűjtés időpontja (UTC) |
| [`figures/`](figures) | A notebook által mentett ábrák |

## Az elemzés lépései

1. Adatbetöltés, irányított és irányítatlan gráf felépítése
2. Leíró statisztikák (fokszám, sűrűség, reciprocitás, átmérő, klaszterezettség)
3. Centralitás: PageRank, köztesség, sajátvektor; hidak az alszcénák között
4. Összevetés Erdős–Rényi véletlen hálózattal (kisvilág-tulajdonság)
5. Skálafüggetlenség: hatványfüggvény-illesztés a be-fokszámra (`powerlaw`)
6. Összevetés Barabási–Albert modellel
7. Fokszám-korreláció és homofília (műfaj, népszerűség)
8. Robusztusság véletlen hibákkal és célzott támadásokkal szemben
9. Közösségkeresés (Louvain, greedy modularitás, címkepropagáció) és összevetés a műfajokkal
10. Terjedési folyamat: „zenei felfedezés” SIR-modellel
11. Összefoglaló táblázat

## Futtatás

```bash
python -m venv .venv

pip install -r requirements.txt
jupyter notebook network-analysis.ipynb
```

A notebook a `data/` mappában lévő CSV-kből dolgozik, és az ábrákat a `figures/` mappába menti.

### Az adatok újragyűjtése (nem kötelező)

```bash
python collect_deezer.py
```

A Deezer API-hoz nem kell kulcs vagy regisztráció. A script a nyers válaszokat a `data/raw_cache.json` fájlba menti (ez nincs a repóban), és felülírja a `data/` mappa CSV-it. Mivel a Deezer ajánlásai idővel változnak, egy új gyűjtés kissé eltérő hálózatot adhat.

## Megjegyzések

- Az adatok a Deezer nyilvános API-jából származnak (gyűjtés: 2026. december 12.); a Deezer nem ad meg országot, ezért a magyar előadók szűrése heurisztikus (albumcímek nyelve + ajánlások aránya), részletei a `collect_deezer.py`-ban.
- Az adatgyűjtő script egyes részei Claude Code segítségével készültek.
