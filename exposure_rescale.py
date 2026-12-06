"""Conversion de UK_Exposure_Rescale.R.

Multiplie les pertes de chaque catfile par un taux de rescale.
Les fichiers gardent leur nom ; ils sont écrits dans OUTPUT_FOLDER
(dans le script R : le dossier "base case" remplacé par "20_rescale").
"""
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ inputs utilisateur
INPUT_FOLDER = Path(r"C:/Users/XXX/.../2. processing/20261016/UK/TE/base case")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../2. processing/20261016/UK/TE/20_rescale")
RESCALE_RATE = 0.2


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
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

for file in sorted(INPUT_FOLDER.glob("*.csv")):
    catfile = read_catfile(file)
    if "pool_property" in file.name:
        catfile["Loss"] = catfile["Loss"] * RESCALE_RATE
    else:
        loss_cols = catfile.columns[2:]          # tout sauf YEAR et EVENTID
        catfile[loss_cols] = catfile[loss_cols] * RESCALE_RATE

    catfile.to_csv(OUTPUT_FOLDER / file.name, index=False, float_format="%.15g")
    print(f"{file.name} : pertes x {RESCALE_RATE}")
