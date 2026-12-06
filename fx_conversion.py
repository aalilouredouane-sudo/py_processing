"""Conversion de from_USD_to_MXN.R.

Multiplie les pertes de chaque catfile par le taux de change lu dans le MCET,
et remplace la devise dans le nom du fichier (ex. ..._USD_... -> ..._MXN_...).
"""
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ inputs utilisateur
INPUT_FOLDER = Path(r"C:/Users/XXX/.../2. processing/20261016/MEX/GL")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../2. processing/20261016_fx/MEX/GL")
MCET_PATH = Path(r"C:/Users/XXX/.../2. processing/20261016/MEX/Market Consistent Economic Targets - Q3 2026.xlsx")

CURRENCY_BASE = "USD"
CURRENCY_TARGET = "MXN"


# ------------------------------------------------------------------ code
def read_catfile(path):
    """Lit un csv séparé par ',' ou ';' (un fichier en ';' a des décimales en ',')."""
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()
    if header.count(";") > header.count(","):
        return pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    return pd.read_csv(path, sep=",", encoding="utf-8-sig")


# Taux de change : onglet "FX rates", en-tête ligne 7, ligne = devise de base, colonne = devise cible
mcet = pd.read_excel(MCET_PATH, sheet_name="FX rates", header=6)
mcet = mcet.dropna(axis=1, how="all")
mcet = mcet.set_index(mcet.columns[0])
fx_rate = float(mcet.loc[CURRENCY_BASE, CURRENCY_TARGET])
print(f"Taux {CURRENCY_BASE} -> {CURRENCY_TARGET} : {fx_rate}")

if OUTPUT_FOLDER.resolve() == INPUT_FOLDER.resolve():
    raise ValueError("OUTPUT_FOLDER doit être différent de INPUT_FOLDER (on ne modifie pas les fichiers d'origine)")
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

for file in sorted(INPUT_FOLDER.glob("*.csv")):
    catfile = read_catfile(file)
    if "pool_property" in file.name:
        catfile["Loss"] = catfile["Loss"] * fx_rate
    else:
        loss_cols = catfile.columns[2:]          # tout sauf YEAR et EVENTID
        catfile[loss_cols] = catfile[loss_cols] * fx_rate

    new_name = file.name.replace(CURRENCY_BASE, CURRENCY_TARGET)
    catfile.to_csv(OUTPUT_FOLDER / new_name, index=False, float_format="%.15g")
    print(f"{file.name} -> {new_name}")
