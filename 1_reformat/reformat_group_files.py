"""Conversion of Reformat_Nuclear_files.R / Reformat_Liability_files.R / Reformat_Cyber_files.R.

Puts Group MM catfiles (NU, LB, CB) into the Local MM format: YEAR, EVENTID, then one column per LoB.
If only one loss column is left, it is renamed AggregatedSTECLoBs.
The rule applied depends on the peril folder name (NU, LB or CB). Pool files are copied unchanged.

Input  : INPUT_FOLDER/<entity>/<peril>/[segment/run/]*.csv   (same layout as py_aggregation_cat)
Output : OUTPUT_FOLDER/<entity>/<peril>/[segment/run/]*.csv  (only the entities x perils in TARGETS)
"""
import shutil
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ user inputs
INPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles_reformat")

# entity -> perils to reformat
TARGETS = {
    "FRA": ["NU", "LB", "CB"],
}

# Columns to rename and to drop for each peril (as in the R scripts).
# Column names must match the input files exactly (case-sensitive).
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


# ------------------------------------------------------------------ shared functions (identical in every script)
def read_catfile(path):
    """Reads a csv separated by ',' or ';' (a ';' file uses ',' as decimal mark)."""
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()
    if header.count(";") > header.count(","):
        return pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    return pd.read_csv(path, sep=",", encoding="utf-8-sig")


def find_entity_folder(root, entity):
    """Folder named <entity> under root, at any depth, containing at least one subfolder
    (as in py_aggregation_cat). If there are several, the shallowest one is used."""
    candidates = [p for p in root.rglob(entity)
                  if p.name == entity and p.is_dir() and any(c.is_dir() for c in p.iterdir())]
    if not candidates:
        raise FileNotFoundError(f"Entity {entity} not found under {root}")
    return min(candidates, key=lambda p: (len(p.parts), str(p)))


def list_csv(folder):
    """All .csv files in the folder and its subfolders (segments / runs), hidden files excluded."""
    return sorted(p for p in folder.rglob("*.csv") if not p.name.startswith((".", "~$")))


def check_output_folder(input_folder, output_folder):
    """INPUT_FOLDER and OUTPUT_FOLDER must be separate: neither may contain the other.
    This way nothing written or replaced in OUTPUT_FOLDER can ever touch the inputs."""
    inp, out = input_folder.resolve(), output_folder.resolve()
    if out == inp or inp in out.parents or out in inp.parents:
        raise ValueError(f"INPUT_FOLDER ({inp}) and OUTPUT_FOLDER ({out}) must be two separate folders "
                         "(neither may contain the other): original files are never modified")


def new_output_dir(path):
    """Creates the output folder <entity>/<peril>; if it already exists, it is replaced."""
    if path.exists():
        print(f"  {path} already exists: replaced")
        shutil.rmtree(path)
    path.mkdir(parents=True)


# ------------------------------------------------------------------ checks (before writing anything)
check_output_folder(INPUT_FOLDER, OUTPUT_FOLDER)

jobs = []   # (entity, peril, peril folder)
for entity, perils in TARGETS.items():
    entity_folder = find_entity_folder(INPUT_FOLDER, entity)
    for peril in perils:
        if peril not in RULES:
            raise ValueError(f"{entity}/{peril}: no reformat rule for this peril (rules: {list(RULES)})")
        if not (entity_folder / peril).is_dir():
            raise FileNotFoundError(f"{entity}/{peril}: folder not found ({entity_folder / peril})")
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
            print(f"  {rel}: pool file copied unchanged")
            continue

        catfile = read_catfile(file)
        catfile = catfile.rename(columns=rule["rename"])
        catfile = catfile.drop(columns=[c for c in rule["drop"] if c in catfile.columns])
        for key in ("YEAR", "EVENTID"):
            if key not in catfile.columns:
                raise KeyError(f"{file}: column {key} missing after renaming (columns: {list(catfile.columns)})")

        loss_cols = [c for c in catfile.columns if c not in ("YEAR", "EVENTID")]
        not_numeric = [c for c in loss_cols if not pd.api.types.is_numeric_dtype(catfile[c])]
        if not_numeric:
            raise ValueError(f"{file}: non-numeric column(s) {not_numeric} cannot be losses. "
                             f"If they are descriptive columns, add them to RULES['{peril}']['drop'].")
        if len(loss_cols) == 1:
            catfile = catfile.rename(columns={loss_cols[0]: SINGLE_LOB_NAME})

        catfile.to_csv(out, index=False, float_format="%.15g")
        print(f"  {rel} -> {list(catfile.columns)}")
