"""Conversion de Reformat_Nuclear_files.R / Reformat_Liability_files.R / Reformat_Cyber_files.R.

Met les catfiles Group MM (NU, LB, CB) au format Local MM : YEAR, EVENTID, puis une colonne par LoB.
S'il ne reste qu'une seule colonne de perte, elle est renommée AggregatedSTECLoBs.
"""
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ inputs utilisateur
PERIL = "NU"   # "NU" | "LB" | "CB"
INPUT_FOLDER = Path(r"C:/Users/XXX/.../3. retreated CAT files/NU")
OUTPUT_FOLDER = INPUT_FOLDER / "newformat"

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


# ------------------------------------------------------------------ code
def read_catfile(path):
    """Lit un csv séparé par ',' ou ';' (un fichier en ';' a des décimales en ',')."""
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()
    if header.count(";") > header.count(","):
        return pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    return pd.read_csv(path, sep=",", encoding="utf-8-sig")


rule = RULES[PERIL]
OUTPUT_FOLDER.mkdir(parents=True, exist_ok=True)

files = sorted(INPUT_FOLDER.glob("*.csv"))
if not files:
    print(f"Aucun .csv dans {INPUT_FOLDER}")

for file in files:
    catfile = read_catfile(file)
    catfile = catfile.rename(columns=rule["rename"])
    catfile = catfile.drop(columns=[c for c in rule["drop"] if c in catfile.columns])

    loss_cols = [c for c in catfile.columns if c not in ("YEAR", "EVENTID")]
    if len(loss_cols) == 1:
        catfile = catfile.rename(columns={loss_cols[0]: SINGLE_LOB_NAME})

    catfile.to_csv(OUTPUT_FOLDER / file.name, index=False, float_format="%.15g")
    print(f"{file.name} -> {list(catfile.columns)}")
