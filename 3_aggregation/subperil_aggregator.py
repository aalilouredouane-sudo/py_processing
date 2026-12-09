"""Conversion of subperil_aggregator.R.

For each entity, groups sub-perils (e.g. GL and IND) into a target peril (e.g. CF):
- catfiles are copied into <entity>/<target peril> with the sub-peril name as a suffix;
- pool files are concatenated into a single one, sorted by year.
To keep EVENTIDs from overlapping, each sub-peril after the 1st is shifted
by EVENTID_OFFSET (2nd: +1 x offset, 3rd: +2 x offset...).

Input  : INPUT_FOLDER/<entity>/<sub-peril>/*.csv   (same layout as py_aggregation_cat;
         sub-perils have their catfiles directly in their folder, without segments,
         and exactly 1 pool file)
Output : OUTPUT_FOLDER/<entity>/<target peril>/*.csv
"""
import shutil
from pathlib import Path

import pandas as pd

# ------------------------------------------------------------------ user inputs
INPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles")
OUTPUT_FOLDER = Path(r"C:/Users/XXX/.../catfiles_aggregated")

# entity -> {target peril: [sub-perils to group]}; several groups allowed per entity.
# In each group, the 1st sub-peril keeps its EVENTIDs, the following ones are shifted.
TARGETS = {
    "MEX": {"CF": ["GL", "IND"]},
    "BEL": {"CF": ["GL", "IND"]},
}

CURRENCY = "EUR"              # currency in the name of the merged pool file
EVENTID_OFFSET = 100000000
SHIFT_CATFILES = True         # True: also shift catfile EVENTIDs (the R script only shifted the pool file)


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


# ------------------------------------------------------------------ checks (before writing anything)
check_output_folder(INPUT_FOLDER, OUTPUT_FOLDER)

jobs = []   # (entity, target peril, [(sub-peril, catfiles, pool file)])
for entity, groups in TARGETS.items():
    entity_folder = find_entity_folder(INPUT_FOLDER, entity)
    for target, subperils in groups.items():
        if len(subperils) < 2:
            raise ValueError(f"{entity}/{target}: at least 2 sub-perils are needed to group ({subperils})")
        subs = []
        for subperil in subperils:
            folder = entity_folder / subperil
            if not folder.is_dir():
                raise FileNotFoundError(f"{entity}/{subperil}: folder not found ({folder})")
            if any(p.is_dir() for p in folder.iterdir()):
                raise ValueError(f"{entity}/{subperil}: contains subfolders (segments); "
                                 "grouping expects the catfiles directly in the folder")
            files = list_csv(folder)
            pools = [f for f in files if "pool_property" in f.name]
            if len(pools) != 1:
                raise ValueError(f"{entity}/{subperil}: {len(pools)} pool file(s) found, 1 expected")
            catfiles = [f for f in files if "pool_property" not in f.name]
            subs.append((subperil, catfiles, pools[0]))
        jobs.append((entity, target, subs))

# ------------------------------------------------------------------ grouping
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
    pool_total = pool_total.sort_values(find_col(pool_total, "year", "merged pool"), kind="stable")
    pool_name = f"f2_MM_{entity}_{entity}_{target}_{target}_000000_{CURRENCY}_pool_property.csv"
    pool_total.to_csv(out_dir / pool_name, index=False, float_format="%.15g")
    print(f"  pool -> {target}/{pool_name}")
