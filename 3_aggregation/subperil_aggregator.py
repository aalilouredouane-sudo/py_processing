"""Conversion of subperil_aggregator.R.

For each entity, groups sub-perils (e.g. GL and IND) into a target peril (e.g. CF):
- catfiles are copied into <entity>/<target peril> with the sub-peril name as a suffix;
- pool files, if any, are concatenated into a single one, sorted by year.
To keep EVENTIDs from overlapping, each sub-peril after the 1st is shifted
by EVENTID_OFFSET (2nd: +1 x offset, 3rd: +2 x offset...).

Two kinds of sub-perils are supported:
- terrorism & conflagration tool (TE / IND / GL): 1 catfile + 1 pool_property file per sub-peril;
- multiline tool (any peril): catfile(s) only, no pool file.
Within a group, either every sub-peril has a pool file or none has: a merged pool file replaces
the sum of the catfiles in py_aggregation_cat, so a partial pool would silently drop sub-perils.

Input  : INPUT_FOLDER/<entity>/<sub-peril>/*.csv   (same layout as py_aggregation_cat;
         sub-perils have their catfiles directly in their folder, without segments:
         at least 1 catfile and 0 or 1 pool file)
         catfile   : eventid column required (case-insensitive), other columns kept as they are
         pool file : year and eventid columns required, same columns in every sub-peril of the group
Output : OUTPUT_FOLDER/<entity>/<target peril>/*.csv   (written with ',' separator and '.' decimals)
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
    "MEX": {"CF": ["GL", "IND"]},                          # T&C tool: catfile + pool file
    "XL": {"CF": ["GL", "IND"]},                           # multiline tool: catfile only
    "FRA": {"CONSTRUCTION": ["CONSTR_INTL", "CONSTR_NA"]},  # multiline tool (adapt the folder names)
}

# entity -> currency, used in the name of the merged pool file.
# Required for every entity that has pool files; not used for groups without pool files.
CURRENCY = {
    "MEX": "MXN",
    "FRA": "EUR",
    "XL": "EUR",
}

EVENTID_OFFSET = 100000000    # every EVENTID must be below this value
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


def read_with_eventid(path, required=("eventid",)):
    """Reads a catfile / pool file and checks its columns and EVENTIDs (they must stay below EVENTID_OFFSET)."""
    df = read_catfile(path)
    for name in required:
        find_col(df, name, path)
    event_col = find_col(df, "eventid", path)
    if len(df) and df[event_col].max() >= EVENTID_OFFSET:
        raise ValueError(f"{path}: max EVENTID {df[event_col].max()} >= EVENTID_OFFSET ({EVENTID_OFFSET}); "
                         "increase EVENTID_OFFSET so that shifted EVENTIDs cannot overlap")
    return df


# ------------------------------------------------------------------ checks on folders (before writing anything)
check_output_folder(INPUT_FOLDER, OUTPUT_FOLDER)

jobs = []   # (entity, target peril, [(sub-peril, catfiles, pool file or None)])
for entity, groups in TARGETS.items():
    entity_folder = find_entity_folder(INPUT_FOLDER, entity)
    used = {}   # sub-peril -> group it belongs to (a sub-peril may be used in one group only)
    for target, subperils in groups.items():
        if len(subperils) < 2:
            raise ValueError(f"{entity}/{target}: at least 2 sub-perils are needed to group ({subperils})")
        subs = []
        for subperil in subperils:
            if subperil in used:
                raise ValueError(f"{entity}/{subperil}: used twice (in {used[subperil]} and in {target})")
            used[subperil] = target
            folder = entity_folder / subperil
            if not folder.is_dir():
                raise FileNotFoundError(f"{entity}/{subperil}: folder not found ({folder})")
            if any(p.is_dir() for p in folder.iterdir()):
                raise ValueError(f"{entity}/{subperil}: contains subfolders (segments); "
                                 "grouping expects the catfiles directly in the folder")
            files = list_csv(folder)
            pools = [f for f in files if "pool_property" in f.name]
            catfiles = [f for f in files if "pool_property" not in f.name]
            if not catfiles:
                raise ValueError(f"{entity}/{subperil}: no catfile found")
            if len(pools) > 1:
                raise ValueError(f"{entity}/{subperil}: {len(pools)} pool files found, 0 or 1 expected")
            subs.append((subperil, catfiles, pools[0] if pools else None))

        with_pool = [s for s, _, p in subs if p is not None]
        if with_pool and len(with_pool) != len(subs):
            without_pool = [s for s, _, p in subs if p is None]
            raise ValueError(f"{entity}/{target}: pool file in {with_pool} but not in {without_pool}. "
                             "Either every sub-peril has a pool file or none has "
                             "(a partial merged pool would drop sub-perils in py_aggregation_cat)")
        if with_pool and entity not in CURRENCY:
            raise ValueError(f"{entity}/{target}: pool files found but no currency for {entity} in CURRENCY "
                             "(needed for the name of the merged pool file)")
        jobs.append((entity, target, subs))

# ------------------------------------------------------------------ grouping
for entity, target, subs in jobs:
    has_pool = subs[0][2] is not None
    print(f"{entity}/{target} <- {[s for s, _, _ in subs]} ({'with' if has_pool else 'without'} pool files)")

    # Read and check every file of the group before writing it
    data = []   # (sub-peril, offset, [(catfile path, df)], pool df or None)
    pool_columns = None
    for i, (subperil, catfiles, pool_file) in enumerate(subs):
        catfile_dfs = [(f, read_with_eventid(f)) for f in catfiles]
        pool = None
        if pool_file is not None:
            pool = read_with_eventid(pool_file, required=("year", "eventid"))
            columns = [str(c).strip().lower() for c in pool.columns]
            if pool_columns is None:
                pool_columns = (columns, list(pool.columns), pool_file)
            elif columns != pool_columns[0]:
                raise ValueError(f"{entity}/{target}: pool files do not have the same columns: "
                                 f"{list(pool.columns)} in {pool_file} vs {pool_columns[1]} in {pool_columns[2]}")
            pool.columns = pool_columns[1]      # same spelling as the 1st pool file
        data.append((subperil, i * EVENTID_OFFSET, catfile_dfs, pool))

    out_dir = OUTPUT_FOLDER / entity / target
    new_output_dir(out_dir)

    pools = []
    for subperil, offset, catfile_dfs, pool in data:
        # ---------------- catfiles
        for file, catfile in catfile_dfs:
            if SHIFT_CATFILES and offset:
                event_col = find_col(catfile, "eventid", file)
                catfile[event_col] = catfile[event_col] + offset
            new_name = f"{file.stem}{subperil}.csv"
            catfile.to_csv(out_dir / new_name, index=False, float_format="%.15g")
            shifted = f"EVENTID + {offset}" if SHIFT_CATFILES and offset else "EVENTID unchanged"
            print(f"  {subperil}/{file.name} -> {target}/{new_name} ({shifted})")

        # ---------------- pool property file
        if pool is not None:
            event_col = find_col(pool, "eventid", subperil)
            pool[event_col] = pool[event_col] + offset
            pools.append(pool)

    if has_pool:
        pool_total = pd.concat(pools, ignore_index=True)
        pool_total = pool_total.sort_values(find_col(pool_total, "year", "merged pool"), kind="stable")
        pool_name = f"f2_MM_{entity}_{entity}_{target}_{target}_000000_{CURRENCY[entity]}_pool_property.csv"
        pool_total.to_csv(out_dir / pool_name, index=False, float_format="%.15g")
        print(f"  pool -> {target}/{pool_name}")
    else:
        print("  no pool file: catfiles only")
