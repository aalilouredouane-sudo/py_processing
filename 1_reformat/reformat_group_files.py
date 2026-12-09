"""Conversion de Reformat_Nuclear_files.R / Reformat_Liability_files.R / Reformat_Cyber_files.R.

Met les catfiles Group MM (NU, LB, CB) au format Local MM : YEAR, EVENTID, puis une colonne par LoB.
S'il ne reste qu'une seule colonne de perte, elle est renommée AggregatedSTECLoBs.
La règle appliquée dépend du nom du dossier péril (NU, LB ou CB). Les pool files sont copiés tels quels.

Input  : INPUT_FOLDER/<entité>/<péril>/[segment/run/]*.csv   (même structure que py_aggregation_cat)
Output : OUTPUT_FOLDER/<entité>/<péril>/[segment/run/]*.csv  (seulement les entités x périls de TARGETS)
"""
import shutil
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ inputs utilisateur
INPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles_reformat")

# entité -> périls à mettre au format
TARGETS = {
    "FRA": ["NU", "LB", "CB"],
}

# Colonnes à renommer et à supprimer pour chaque péril (comme dans les scripts R)
RULES = {
    "NU": {"rename": {"Trial": "YEAR", "EventID": "EVENTID"},
           "drop": ["SD"]},
    "LB": {"rename": {"Year": "YEAR", "Event ID": "EVENTID"},
           "drop": ["Model_ID", "origine", "CountryNaceCode",
                    "Sectorial_Sector", "Serial_Sector", "Sectorial_Cover"]},
    "CB": {"rename": {"Year": "YEAR", "Event ID": "EVENTID"},
           "drop": []},
}
SINGLE_LOB_NAME = "AggregatedSTECLoBs"


# ------------------------------------------------------------------ fonctions communes (identiques dans chaque script)
def read_catfile(path):
    """Lit un csv séparé par ',' ou ';' (un fichier en ';' a des décimales en ',')."""
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()
    if header.count(";") > header.count(","):
        return pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    return pd.read_csv(path, sep=",", encoding="utf-8-sig")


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

jobs = []   # (entité, péril, dossier du péril)
for entity, perils in TARGETS.items():
    entity_folder = find_entity_folder(INPUT_FOLDER, entity)
    for peril in perils:
        if peril not in RULES:
            raise ValueError(f"{entity}/{peril} : pas de règle de reformat pour ce péril (règles : {list(RULES)})")
        if not (entity_folder / peril).is_dir():
            raise FileNotFoundError(f"{entity}/{peril} : dossier introuvable ({entity_folder / peril})")
        jobs.append((entity, peril, entity_folder / peril))

# ------------------------------------------------------------------ reformat
for entity, peril, peril_folder in jobs:
    print(f"{entity}/{peril}")
    out_dir = OUTPUT_FOLDER / entity / peril
    new_output_dir(out_dir)
    rule = RULES[peril]

    for file in list_csv(peril_folder):
        rel = file.relative_to(peril_folder)
        out = out_dir / rel
        out.parent.mkdir(parents=True, exist_ok=True)

        if "pool_property" in file.name:
            shutil.copy2(file, out)
            print(f"  {rel} : pool file copié tel quel")
            continue

        catfile = read_catfile(file)
        catfile = catfile.rename(columns=rule["rename"])
        catfile = catfile.drop(columns=[c for c in rule["drop"] if c in catfile.columns])
        for key in ("YEAR", "EVENTID"):
            if key not in catfile.columns:
                raise KeyError(f"{file} : colonne {key} absente après renommage (colonnes : {list(catfile.columns)})")

        loss_cols = [c for c in catfile.columns if c not in ("YEAR", "EVENTID")]
        if len(loss_cols) == 1:
            catfile = catfile.rename(columns={loss_cols[0]: SINGLE_LOB_NAME})

        catfile.to_csv(out, index=False, float_format="%.15g")
        print(f"  {rel} -> {list(catfile.columns)}")
