"""SubperilAggregation: groups sub-perils into a target peril (conversion of subperil_aggregator.R).

For each group (e.g. MEX: CF <- GL + IND):
- catfiles are copied into <entity>/<target peril> with the sub-peril name as a suffix;
- pool files, if any, are concatenated into a single one, sorted by year.
To keep EVENTIDs from overlapping, each sub-peril after the 1st is shifted
by eventid_offset (2nd: +1 x offset, 3rd: +2 x offset...).

Two kinds of sub-perils are supported:
- terrorism & conflagration tool (TE / IND / GL): 1 catfile + 1 pool_property file per sub-peril;
- multiline tool (any peril): catfile(s) only, no pool file.
Within a group, either every sub-peril has a pool file or none has: a merged pool file replaces
the sum of the catfiles in py_aggregation_cat, so a partial pool would silently drop sub-perils.

Input: sub-perils have their catfiles directly in their folder (no segments):
at least 1 catfile and 0 or 1 pool file.
  catfile   : eventid column required (case-insensitive), other columns kept as they are
  pool file : year and eventid columns required, same columns in every sub-peril of the group
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

import pandas as pd

from .base import BaseProcessing, Job
from .config import DEFAULT_EVENTID_OFFSET, POOL_NAME
from .reader import find_col, is_pool, list_csv, read_catfile, write_catfile


@dataclass
class SubPeril:
    name: str
    catfiles: list[Path]
    pool_file: Path | None


class SubperilAggregation(BaseProcessing):
    name = "aggregation"
    default_params = {
        "currency": {},                          # entity -> currency, for the name of the merged pool file
        "eventid_offset": DEFAULT_EVENTID_OFFSET,
        "shift_catfiles": True,                  # False: only the pool file is shifted, as in the R script
    }

    # ------------------------------------------------------------ checks
    def iter_targets(self) -> Iterator[tuple[str, str, Any]]:
        """TARGETS = {entity: {target peril: [sub-perils]}}; a sub-peril may be used in one group only."""
        if not isinstance(self.targets, dict) or not self.targets:
            raise ValueError("aggregation: TARGETS must be a non-empty dict, e.g. {'MEX': {'CF': ['GL', 'IND']}}")
        for entity, groups in self.targets.items():
            if not isinstance(groups, dict):
                raise ValueError(f"aggregation: TARGETS['{entity}'] must be a dict "
                                 f"{{target peril: [sub-perils]}}, got {groups!r}")
            used: dict[str, str] = {}
            for target, subperils in groups.items():
                if not isinstance(subperils, (list, tuple)) or len(subperils) < 2:
                    raise ValueError(f"{entity}/{target}: at least 2 sub-perils are needed to group ({subperils})")
                for subperil in subperils:
                    if subperil in used:
                        raise ValueError(f"{entity}/{subperil}: used twice (in {used[subperil]} and in {target})")
                    used[subperil] = target
                yield entity, target, list(subperils)

    def make_job(self, entity: str, target: str, subperils: list[str], entity_folder: Path) -> Job:
        subs = []
        for subperil in subperils:
            folder = entity_folder / subperil
            if not folder.is_dir():
                raise FileNotFoundError(f"{entity}/{subperil}: folder not found ({folder})")
            if any(p.is_dir() for p in folder.iterdir()):
                raise ValueError(f"{entity}/{subperil}: contains subfolders (segments); "
                                 "grouping expects the catfiles directly in the folder")
            files = list_csv(folder)
            pools = [f for f in files if is_pool(f)]
            catfiles = [f for f in files if not is_pool(f)]
            if not catfiles:
                raise ValueError(f"{entity}/{subperil}: no catfile found")
            if len(pools) > 1:
                raise ValueError(f"{entity}/{subperil}: {len(pools)} pool files found, 0 or 1 expected")
            subs.append(SubPeril(subperil, catfiles, pools[0] if pools else None))

        with_pool = [s.name for s in subs if s.pool_file is not None]
        if with_pool and len(with_pool) != len(subs):
            without_pool = [s.name for s in subs if s.pool_file is None]
            raise ValueError(f"{entity}/{target}: pool file in {with_pool} but not in {without_pool}. "
                             "Either every sub-peril has a pool file or none has "
                             "(a partial merged pool would drop sub-perils in py_aggregation_cat)")
        if with_pool and entity not in self.params["currency"]:
            raise ValueError(f"{entity}/{target}: pool files found but no currency for {entity} in "
                             "PARAMS['aggregation']['currency'] (needed for the name of the merged pool file)")
        return Job(entity, target, subs)

    # ------------------------------------------------------------ processing
    def read_checked(self, path: Path, required: tuple[str, ...] = ("eventid",)) -> pd.DataFrame:
        """Reads a catfile / pool file and checks its columns and EVENTIDs (they must stay below the offset)."""
        df = read_catfile(path)
        for name in required:
            find_col(df, name, path)
        event_col = find_col(df, "eventid", path)
        offset = self.params["eventid_offset"]
        if len(df) and df[event_col].max() >= offset:
            raise ValueError(f"{path}: max EVENTID {df[event_col].max()} >= eventid_offset ({offset}); "
                             "increase eventid_offset so that shifted EVENTIDs cannot overlap")
        return df

    def load(self, job: Job) -> list[tuple[SubPeril, list[tuple[Path, pd.DataFrame]], pd.DataFrame | None]]:
        """Reads and checks every file of the group before anything is written."""
        data = []
        first_pool = None   # (lower-case columns, columns, path) of the 1st pool file
        for sub in job.source:
            catfiles = [(f, self.read_checked(f)) for f in sub.catfiles]
            pool = None
            if sub.pool_file is not None:
                pool = self.read_checked(sub.pool_file, required=("year", "eventid"))
                columns = [str(c).strip().lower() for c in pool.columns]
                if first_pool is None:
                    first_pool = (columns, list(pool.columns), sub.pool_file)
                elif columns != first_pool[0]:
                    raise ValueError(f"{job.entity}/{job.peril}: pool files do not have the same columns: "
                                     f"{list(pool.columns)} in {sub.pool_file} vs {first_pool[1]} in {first_pool[2]}")
                pool.columns = first_pool[1]    # same spelling as the 1st pool file
            data.append((sub, catfiles, pool))
        return data

    def process(self, job: Job, data: list, out_dir: Path) -> None:
        print(f"  sub-perils: {[sub.name for sub, _, _ in data]}")
        shift_catfiles = self.params["shift_catfiles"]
        pools = []
        for i, (sub, catfiles, pool) in enumerate(data):
            offset = i * self.params["eventid_offset"]

            # ---------------- catfiles
            for file, catfile in catfiles:
                if shift_catfiles and offset:
                    event_col = find_col(catfile, "eventid", file)
                    catfile[event_col] = catfile[event_col] + offset
                new_name = f"{file.stem}{sub.name}.csv"
                write_catfile(catfile, out_dir / new_name)
                shifted = f"EVENTID + {offset}" if shift_catfiles and offset else "EVENTID unchanged"
                print(f"  {sub.name}/{file.name} -> {job.peril}/{new_name} ({shifted})")

            # ---------------- pool property file
            if pool is not None:
                event_col = find_col(pool, "eventid", sub.pool_file)
                pool[event_col] = pool[event_col] + offset
                pools.append(pool)

        if not pools:
            print("  no pool file: catfiles only")
            return
        pool_total = pd.concat(pools, ignore_index=True)
        pool_total = pool_total.sort_values(find_col(pool_total, "year", "merged pool"), kind="stable")
        pool_name = POOL_NAME.format(entity=job.entity, target=job.peril,
                                     currency=self.params["currency"][job.entity])
        write_catfile(pool_total, out_dir / pool_name)
        print(f"  pool -> {job.peril}/{pool_name}")
