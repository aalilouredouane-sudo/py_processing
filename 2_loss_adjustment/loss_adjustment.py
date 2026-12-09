"""Ajustement des pertes : conversion de devise (fx) ou rescale d'exposition (rescale).

Regroupe from_USD_to_MXN.R et UK_Exposure_Rescale.R. Dans les deux cas, les pertes sont multipliées par un facteur :
- fx      : facteur = taux de change lu dans le MCET ; la devise est remplacée dans le nom du fichier
            (ex. ..._USD_... -> ..._MXN_...) ;
- rescale : facteur = RESCALE_RATE ; les noms de fichiers sont conservés.
Pool file : la colonne loss est multipliée. Catfile : toutes les colonnes sauf year et eventid.

Input  : INPUT_FOLDER/<entité>/<péril>/[segment/run/]*.csv   (même structure que py_aggregation_cat)
Output : OUTPUT_FOLDER/<entité>/<péril>/[segment/run/]*.csv  (seulement les entités x périls de TARGETS)
"""
import shutil
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ inputs utilisateur
ADJUSTMENT = "fx"   # "fx" | "rescale"

INPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles_fx")

# entité -> périls à ajuster
TARGETS = {
    "MEX": ["GL", "IND"],
}

# utilisés seulement si ADJUSTMENT = "fx"
MCET_PATH = Path(r"C:/Users/XXX/.../Market Consistent Economic Targets - Q3 2026.xlsx")
CURRENCY_BASE = "USD"
CURRENCY_TARGET = "MXN"

# utilisé seulement si ADJUSTMENT = "rescale"
RESCALE_RATE = 0.2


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


def read_fx_rate(mcet_path, base, target):
    """Taux de change du MCET : onglet "FX rates", en-tête ligne 7, ligne = devise de base, colonne = devise cible."""
    mcet = pd.read_excel(mcet_path, sheet_name="FX rates", header=6)
    mcet = mcet.dropna(axis=1, how="all")
    mcet = mcet.set_index(mcet.columns[0])
    return float(mcet.loc[base, target])


def is_key_col(col):
    """Colonnes qui ne sont pas des pertes : year (ou *yearid*) et eventid."""
    c = str(col).strip().lower()
    return c in ("year", "eventid") or "yearid" in c


# ------------------------------------------------------------------ vérifications (avant d'écrire quoi que ce soit)
check_output_folder(INPUT_FOLDER, OUTPUT_FOLDER)

jobs = []   # (entité, péril, dossier du péril)
for entity, perils in TARGETS.items():
    entity_folder = find_entity_folder(INPUT_FOLDER, entity)
    for peril in perils:
        if not (entity_folder / peril).is_dir():
            raise FileNotFoundError(f"{entity}/{peril} : dossier introuvable ({entity_folder / peril})")
        jobs.append((entity, peril, entity_folder / peril))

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

# ------------------------------------------------------------------ ajustement
for entity, peril, peril_folder in jobs:
    print(f"{entity}/{peril}")
    out_dir = OUTPUT_FOLDER / entity / peril
    new_output_dir(out_dir)

    for file in list_csv(peril_folder):
        rel = file.relative_to(peril_folder)
        catfile = read_catfile(file)
        if "pool_property" in file.name:
            loss_cols = [find_col(catfile, "loss", file)]
        else:
            find_col(catfile, "eventid", file)       # vérifie que c'est bien un catfile
            loss_cols = [c for c in catfile.columns if not is_key_col(c)]
        catfile[loss_cols] = catfile[loss_cols] * factor

        out = out_dir / rel.parent / output_name(file.name)
        out.parent.mkdir(parents=True, exist_ok=True)
        catfile.to_csv(out, index=False, float_format="%.15g")
        print(f"  {rel} -> {out.relative_to(out_dir)} (pertes x {factor})")
