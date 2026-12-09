"""Loss adjustment: currency conversion (fx) or exposure rescale (rescale).

Combines from_USD_to_MXN.R and UK_Exposure_Rescale.R. In both cases, losses are multiplied by a factor:
- fx      : factor = exchange rate read from the MCET; the currency is replaced in the file name
            (e.g. ..._USD_... -> ..._MXN_...);
- rescale : factor = RESCALE_RATE; file names are kept.
Pool file: the loss column is multiplied. Catfile: every column except year and eventid.

Input  : INPUT_FOLDER/<entity>/<peril>/[segment/run/]*.csv   (same layout as py_aggregation_cat)
Output : OUTPUT_FOLDER/<entity>/<peril>/[segment/run/]*.csv  (only the entities x perils in TARGETS)
"""
import shutil
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ user inputs
ADJUSTMENT = "fx"   # "fx" | "rescale"

INPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles_fx")

# entity -> perils to adjust
TARGETS = {
    "MEX": ["GL", "IND"],
}

# used only if ADJUSTMENT = "fx"
MCET_PATH = Path(r"C:/Users/XXX/.../Market Consistent Economic Targets - Q3 2026.xlsx")
CURRENCY_BASE = "USD"
CURRENCY_TARGET = "MXN"

# used only if ADJUSTMENT = "rescale"
RESCALE_RATE = 0.2


# ------------------------------------------------------------------ shared functions (identical in every script)
def read_catfile(path):
    """Reads a csv separated by ',' or ';' (a ';' file uses ',' as decimal mark)."""
    with open(path, encoding="utf-8-sig") as f:
        header = f.readline()
    if header.count(";") > header.count(","):
        return pd.read_csv(path, sep=";", decimal=",", encoding="utf-8-sig")
    return pd.read_csv(path, sep=",", encoding="utf-8-sig")


def find_col(df, name, path):
    """Name of column `name` in df, case-insensitive."""
    for c in df.columns:
        if str(c).strip().lower() == name.lower():
            return c
    raise KeyError(f"{path}: column {name} not found (columns: {list(df.columns)})")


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


def read_fx_rate(mcet_path, base, target):
    """Exchange rate from the MCET: sheet "FX rates", header on row 7, row = base currency, column = target currency."""
    mcet = pd.read_excel(mcet_path, sheet_name="FX rates", header=6)
    mcet = mcet.dropna(axis=1, how="all")
    mcet = mcet.set_index(mcet.columns[0])
    return float(mcet.loc[base, target])


def is_key_col(col):
    """Columns that are not losses: year (or *yearid*) and eventid."""
    c = str(col).strip().lower()
    return c in ("year", "eventid") or "yearid" in c


# ------------------------------------------------------------------ checks (before writing anything)
check_output_folder(INPUT_FOLDER, OUTPUT_FOLDER)

jobs = []   # (entity, peril, peril folder)
for entity, perils in TARGETS.items():
    entity_folder = find_entity_folder(INPUT_FOLDER, entity)
    for peril in perils:
        if not (entity_folder / peril).is_dir():
            raise FileNotFoundError(f"{entity}/{peril}: folder not found ({entity_folder / peril})")
        jobs.append((entity, peril, entity_folder / peril))

# Factor to apply and output file names, depending on the chosen adjustment
if ADJUSTMENT == "fx":
    factor = read_fx_rate(MCET_PATH, CURRENCY_BASE, CURRENCY_TARGET)
    print(f"fx: rate {CURRENCY_BASE} -> {CURRENCY_TARGET} = {factor}")

    def output_name(name):
        return name.replace(CURRENCY_BASE, CURRENCY_TARGET)

elif ADJUSTMENT == "rescale":
    factor = RESCALE_RATE
    print(f"rescale: factor = {factor}")

    def output_name(name):
        return name

else:
    raise ValueError(f"Unknown ADJUSTMENT = {ADJUSTMENT!r}: use 'fx' or 'rescale'")

# ------------------------------------------------------------------ adjustment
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
            find_col(catfile, "eventid", file)       # checks that it is a catfile
            loss_cols = [c for c in catfile.columns if not is_key_col(c)]
        catfile[loss_cols] = catfile[loss_cols] * factor

        out = out_dir / rel.parent / output_name(file.name)
        out.parent.mkdir(parents=True, exist_ok=True)
        catfile.to_csv(out, index=False, float_format="%.15g")
        print(f"  {rel} -> {out.relative_to(out_dir)} (losses x {factor})")
