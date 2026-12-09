"""Ajustement des pertes : conversion de devise (fx) ou rescale d'exposition (rescale).

Regroupe from_USD_to_MXN.R et UK_Exposure_Rescale.R. Dans les deux cas, les pertes sont multipliées par un facteur :
- fx      : facteur = taux de change lu dans le MCET ; la devise est remplacée dans le nom du fichier
            (ex. ..._USD_... -> ..._MXN_...) ;
- rescale : facteur = RESCALE_RATE ; les noms de fichiers sont conservés.
Pool file : la colonne Loss est multipliée. Catfile : toutes les colonnes sauf YEAR et EVENTID (colonnes 3 et +).
"""
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ inputs utilisateur
ADJUSTMENT = "fx"   # "fx" | "rescale"

INPUT_FOLDER = Path(r"C:/Users/XXX/.../2. processing/20261016/MEX/GL")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../2. processing/20261016_fx/MEX/GL")

# utilisés seulement si ADJUSTMENT = "fx"
MCET_PATH = Path(r"C:/Users/XXX/.../2. processing/20261016/MEX/Market Consistent Economic Targets - Q3 2026.xlsx")
CURRENCY_BASE = "USD"
CURRENCY_TARGET = "MXN"

# utilisé seulement si ADJUSTMENT = "rescale"
RESCALE_RATE = 0.2


# ------------------------------------------------------------------ code
def read_catfile(path):
    """Lit un csv séparé par ',' ou ';' (un fichier en ';' a des décimales en ',')."""
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()
    if header.count(";") > header.count(","):
        return pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    return pd.read_csv(path, sep=",", encoding="utf-8-sig")


def read_fx_rate(mcet_path, base, target):
    """Taux de change du MCET : onglet "FX rates", en-tête ligne 7, ligne = devise de base, colonne = devise cible."""
    mcet = pd.read_excel(mcet_path, sheet_name="FX rates", header=6)
    mcet = mcet.dropna(axis=1, how="all")
    mcet = mcet.set_index(mcet.columns[0])
    return float(mcet.loc[base, target])


# Facteur à appliquer et nom des fichiers de sortie, selon l'ajustement choisi
if ADJUSTMENT == "fx":
    factor = read_fx_rate(MCET_PATH, CURRENCY_BASE, CURRENCY_TARGET)
    print(f"fx : taux {CURRENCY_BASE} -> {CURRENCY_TARGET} = {factor}")

    def output_name(name):
        return name.replace(CURRENCY_BASE, CURRENCY_TARGET)

elif ADJUSTMENT == "rescale":
    factor = RESCALE_RATE
    print(f"rescale : facteur = {factor}")

    def output_name(name):
        return name

else:
    raise ValueError(f"ADJUSTMENT = {ADJUSTMENT!r} inconnu : mettre 'fx' ou 'rescale'")

if OUTPUT_FOLDER.resolve() == INPUT_FOLDER.resolve():
    raise ValueError("OUTPUT_FOLDER doit être différent de INPUT_FOLDER (on ne modifie pas les fichiers d'origine)")
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

for file in sorted(INPUT_FOLDER.glob("*.csv")):
    catfile = read_catfile(file)
    if "pool_property" in file.name:
        catfile["Loss"] = catfile["Loss"] * factor
    else:
        loss_cols = catfile.columns[2:]          # tout sauf YEAR et EVENTID
        catfile[loss_cols] = catfile[loss_cols] * factor

    new_name = output_name(file.name)
    catfile.to_csv(OUTPUT_FOLDER / new_name, index=False, float_format="%.15g")
    print(f"{file.name} -> {new_name} (pertes x {factor})")
