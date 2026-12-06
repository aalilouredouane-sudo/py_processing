"""Conversion de subperil_aggregator.R.

Pour chaque entité, regroupe des sous-périls (par défaut GL et IND) dans un péril cible (CF) :
- les catfiles sont copiés dans <entité>/CF avec le nom du sous-péril en suffixe ;
- les pool files sont concaténés en un seul, trié par YEAR.
Pour que les EVENTID ne se mélangent pas, chaque sous-péril après le 1er est décalé
de EVENTID_OFFSET (2e : +1 x offset, 3e : +2 x offset...).
"""
import shutil
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ inputs utilisateur
INPUT_FOLDER = Path(r"C:/Users/XXX/.../3. final catfiles/20261020 - processed")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../3. final catfiles/20261020 - aggregated")

ENTITIES = ["BEL", "CHE", "DEU", "ESP", "FRA", "ITA", "MEX", "UK"]
SUBPERILS = ["GL", "IND"]     # le 1er garde ses EVENTID, les suivants sont décalés
TARGET_PERIL = "CF"
CURRENCY = "EUR"              # devise dans le nom du pool file fusionné
EVENTID_OFFSET = 100000000

SHIFT_CATFILES = True         # True : décale aussi les EVENTID des catfiles (le script R ne décalait que le pool)


# ------------------------------------------------------------------ code
def read_catfile(path):
    """Lit un csv séparé par ',' ou ';' (un fichier en ';' a des décimales en ',')."""
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()
    if header.count(";") > header.count(","):
        return pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    return pd.read_csv(path, sep=",", encoding="utf-8-sig")


if OUTPUT_FOLDER.resolve() == INPUT_FOLDER.resolve():
    raise ValueError("OUTPUT_FOLDER doit être différent de INPUT_FOLDER (on ne modifie pas les fichiers d'origine)")

for entity in ENTITIES:
    entity_folder = INPUT_FOLDER / entity
    missing = [s for s in SUBPERILS if not (entity_folder / s).is_dir()]
    if missing:
        print(f"{entity} : ignorée (sous-péril(s) absent(s) : {missing})")
        continue
    print(entity)

    target_folder = OUTPUT_FOLDER / entity / TARGET_PERIL
    if target_folder.exists():
        shutil.rmtree(target_folder)
    target_folder.mkdir(parents=True)

    pools = []
    for i, subperil in enumerate(SUBPERILS):
        offset = i * EVENTID_OFFSET
        files = sorted((entity_folder / subperil).glob("*.csv"))

        # ---------------- pool property file
        pool_files = [f for f in files if "pool_property" in f.name]
        if len(pool_files) != 1:
            raise ValueError(f"{entity}/{subperil} : {len(pool_files)} pool file(s) trouvé(s), 1 attendu")
        pool = read_catfile(pool_files[0])
        pool["EVENTID"] = pool["EVENTID"] + offset
        pools.append(pool)

        # ---------------- catfiles
        for file in files:
            if "pool_property" in file.name:
                continue
            new_name = f"{file.stem}{subperil}.csv"
            if SHIFT_CATFILES and offset:
                catfile = read_catfile(file)
                catfile["EVENTID"] = catfile["EVENTID"] + offset
                catfile.to_csv(target_folder / new_name, index=False, float_format="%.15g")
            else:
                shutil.copy(file, target_folder / new_name)
            print(f"  {subperil}/{file.name} -> {TARGET_PERIL}/{new_name}")

    pool_total = pd.concat(pools, ignore_index=True).sort_values("YEAR", kind="stable")
    pool_name = f"f2_MM_{entity}_{entity}_{TARGET_PERIL}_{TARGET_PERIL}_000000_{CURRENCY}_pool_property.csv"
    pool_total.to_csv(target_folder / pool_name, index=False, float_format="%.15g")
    print(f"  pool -> {TARGET_PERIL}/{pool_name}")
