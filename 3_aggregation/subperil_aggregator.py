"""Conversion de subperil_aggregator.R.

Pour chaque entité, regroupe des sous-périls (ex. GL et IND) dans un péril cible (ex. CF) :
- les catfiles sont copiés dans <entité>/<péril cible> avec le nom du sous-péril en suffixe ;
- les pool files sont concaténés en un seul, trié par year.
Pour que les EVENTID ne se mélangent pas, chaque sous-péril après le 1er est décalé
de EVENTID_OFFSET (2e : +1 x offset, 3e : +2 x offset...).

Input  : INPUT_FOLDER/<entité>/<sous-péril>/*.csv   (même structure que py_aggregation_cat ;
         les sous-périls ont leurs catfiles directement dans leur dossier, sans segments,
         et exactement 1 pool file)
Output : OUTPUT_FOLDER/<entité>/<péril cible>/*.csv
"""
import shutil
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ inputs utilisateur
INPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles_aggregated")

# entité -> {péril cible : [sous-périls à regrouper]} ; plusieurs groupes possibles par entité.
# Dans chaque groupe, le 1er sous-péril garde ses EVENTID, les suivants sont décalés.
TARGETS = {
    "MEX": {"CF": ["GL", "IND"]},
    "BEL": {"CF": ["GL", "IND"]},
}

CURRENCY = "EUR"              # devise dans le nom du pool file fusionné
EVENTID_OFFSET = 100000000
SHIFT_CATFILES = True         # True : décale aussi les EVENTID des catfiles (le script R ne décalait que le pool)


# ------------------------------------------------------------------ fonctions communes (identiques dans chaque script)
def read_catfile(path):
    """Lit un csv séparé par ',' ou ';' (un fichier en ';' a des décimales en ',')."""
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()
    if header.count(";") > header.count(","):
        return pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    return pd.read_csv(path, sep=",", encoding="utf-8-sig")


def find_col(df, name, path):
    """Nom de la colonne `name` dans df, sans tenir compte de la casse."""
    for c in df.columns:
        if str(c).strip().lower() == name.lower():
            return c
    raise KeyError(f"{path} : colonne {name} introuvable (colonnes : {list(df.columns)})")


def find_entity_folder(root, entity):
    """Dossier <entity> sous root, à n'importe quelle profondeur, contenant au moins un sous-dossier
    (comme py_aggregation_cat). S'il y en a plusieurs, le moins profond est retenu."""
    candidates = [p for p in root.rglob(entity)
                  if p.name == entity and p.is_dir() and any(c.is_dir() for c in p.iterdir())]
    if not candidates:
        raise FileNotFoundError(f"Entité {entity} introuvable sous {root}")
    return min(candidates, key=lambda p: (len(p.parts), str(p)))


def list_csv(folder):
    """Tous les .csv du dossier et de ses sous-dossiers (segments / runs), sans les fichiers cachés."""
    return sorted(p for p in folder.rglob("*.csv") if not p.name.startswith((".", "~$")))


def check_output_folder(input_folder, output_folder):
    """INPUT_FOLDER et OUTPUT_FOLDER doivent être séparés : aucun des deux ne contient l'autre.
    Ainsi rien de ce qui est écrit ou remplacé dans OUTPUT_FOLDER ne peut toucher aux inputs."""
    inp, out = input_folder.resolve(), output_folder.resolve()
    if out == inp or inp in out.parents or out in inp.parents:
        raise ValueError(f"INPUT_FOLDER ({inp}) et OUTPUT_FOLDER ({out}) doivent être deux dossiers séparés "
                         "(aucun ne doit contenir l'autre) : on ne touche jamais aux fichiers d'origine")


def new_output_dir(path):
    """Crée le dossier de sortie <entité>/<péril> ; s'il existe déjà, il est remplacé."""
    if path.exists():
        print(f"  {path} existe déjà : remplacé")
        shutil.rmtree(path)
    path.mkdir(parents=True)


# ------------------------------------------------------------------ vérifications (avant d'écrire quoi que ce soit)
check_output_folder(INPUT_FOLDER, OUTPUT_FOLDER)

jobs = []   # (entité, péril cible, [(sous-péril, catfiles, pool file)])
for entity, groups in TARGETS.items():
    entity_folder = find_entity_folder(INPUT_FOLDER, entity)
    for target, subperils in groups.items():
        if len(subperils) < 2:
            raise ValueError(f"{entity}/{target} : il faut au moins 2 sous-périls à regrouper ({subperils})")
        subs = []
        for subperil in subperils:
            folder = entity_folder / subperil
            if not folder.is_dir():
                raise FileNotFoundError(f"{entity}/{subperil} : dossier introuvable ({folder})")
            if any(p.is_dir() for p in folder.iterdir()):
                raise ValueError(f"{entity}/{subperil} : contient des sous-dossiers (segments) ; "
                                 "le regroupement attend les catfiles directement dans le dossier")
            files = list_csv(folder)
            pools = [f for f in files if "pool_property" in f.name]
            if len(pools) != 1:
                raise ValueError(f"{entity}/{subperil} : {len(pools)} pool file(s) trouvé(s), 1 attendu")
            catfiles = [f for f in files if "pool_property" not in f.name]
            subs.append((subperil, catfiles, pools[0]))
        jobs.append((entity, target, subs))

# ------------------------------------------------------------------ regroupement
for entity, target, subs in jobs:
    print(f"{entity}/{target} <- {[s for s, _, _ in subs]}")
    out_dir = OUTPUT_FOLDER / entity / target
    new_output_dir(out_dir)

    pools = []
    for i, (subperil, catfiles, pool_file) in enumerate(subs):
        offset = i * EVENTID_OFFSET

        # ---------------- pool property file
        pool = read_catfile(pool_file)
        event_col = find_col(pool, "eventid", pool_file)
        pool[event_col] = pool[event_col] + offset
        pools.append(pool)

        # ---------------- catfiles
        for file in catfiles:
            new_name = f"{file.stem}{subperil}.csv"
            if SHIFT_CATFILES and offset:
                catfile = read_catfile(file)
                event_col = find_col(catfile, "eventid", file)
                catfile[event_col] = catfile[event_col] + offset
                catfile.to_csv(out_dir / new_name, index=False, float_format="%.15g")
            else:
                shutil.copy2(file, out_dir / new_name)
            print(f"  {subperil}/{file.name} -> {target}/{new_name}")

    pool_total = pd.concat(pools, ignore_index=True)
    pool_total = pool_total.sort_values(find_col(pool_total, "year", "pool fusionné"), kind="stable")
    pool_name = f"f2_MM_{entity}_{entity}_{target}_{target}_000000_{CURRENCY}_pool_property.csv"
    pool_total.to_csv(out_dir / pool_name, index=False, float_format="%.15g")
    print(f"  pool -> {target}/{pool_name}")
