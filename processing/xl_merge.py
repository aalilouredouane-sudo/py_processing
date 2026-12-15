"""XlMerge: merges the catfiles of the XL sub-entities (XLI + XLR) into a single XL catfile.

Group MM perils (NU, LB, CB): the peril folder XL/<peril>/ holds one catfile per sub-entity,
recognised by the XLI / XLR token in the file name. Their EVENTIDs are consistent (the same
EVENTID is the same event in XLI and XLR), so this is a merge on the event, not a concatenation:

    XL loss of (YEAR, EVENTID) for a LoB = XLI loss + XLR loss     (no EVENTID shift)

- full outer join on (YEAR, EVENTID): an event missing from a sub-entity counts as 0 there;
- a LoB present in both sub-entities is summed, a LoB present in one only is kept (0 for the other);
- CB: each sub-entity has one catfile per part (first party 013100, third party 033100), recognised
  by the code in the file name: only the files of the same part are merged together;
- output: XL/<peril>/, sorted by YEAR then EVENTID, named after the input files with the part of
  the name that differs between them replaced by XL:
      MM_XLI_NAU_XXX_CB_CB_01_013100_USD + MM_XLR_WLD_XXX_CB_CB_01_013100_USD
      -> MM_XL_XXX_CB_CB_01_013100_USD

Runs on raw or reformatted files: the columns reformat drops (RULES in config.py) are ignored,
so non-additive (NU: SD) or descriptive (LB) columns are never summed.

Checks (file pairing in check(), before anything is written; contents in load()):
- exactly one catfile per sub-entity (and per part for CB), no pool file, no sub-folder;
- the columns reformat drops for this peril (RULES, e.g. NU: SD, LB: Model_ID, origine...) are
  ignored; every other loss column must be numeric; total output loss = sum of the input totals;
- warning if an EVENTID shared by the sub-entities does not have the same years in each.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .base import BaseProcessing, Job
from .config import RULES
from .reader import is_pool, read_catfile, write_catfile

YEAR_KEYS = ("year", "trial", "yearid")   # compared without case, spaces and underscores
EVENT_KEYS = ("eventid",)


def _norm(col) -> str:
    return str(col).lower().replace(" ", "").replace("_", "")


def _token(tag: str) -> re.Pattern:
    """`tag` as a whole token of a file name (not preceded or followed by a letter or digit)."""
    return re.compile(rf"(?<![A-Za-z0-9]){re.escape(tag)}(?![A-Za-z0-9])")


def output_name(entity: str, paths: list[Path], subs: list[str]) -> str:
    """Name of the merged file: the '_'-separated tokens that differ between the input names
    (sub-entity, region...) are replaced by `entity`. They must form a single block; otherwise
    the sub-entity token of the 1st file is replaced and a warning is printed."""
    stems = [p.stem.split("_") for p in paths]
    suffix = paths[0].suffix
    if len({len(t) for t in stems}) == 1:
        diff = [i for i in range(len(stems[0])) if len({t[i] for t in stems}) > 1]
        if diff and diff == list(range(diff[0], diff[-1] + 1)):
            tokens = stems[0][:diff[0]] + [entity] + stems[0][diff[-1] + 1:]
            return "_".join(tokens) + suffix
    name = _token(subs[0]).sub(entity, paths[0].name)
    print(f"  warning: {[p.name for p in paths]} differ in several places: output named {name}")
    return name


@dataclass
class MergeGroup:
    part: str | None       # CB: part code (013100 / 033100); None for NU, LB
    files: list[Path]      # one catfile per sub-entity, in the order of `subentities`
    output_name: str


class XlMerge(BaseProcessing):
    name = "xl_merge"
    default_params = {
        "subentities": ["XLI", "XLR"],              # tokens of the file names to merge
        "parts": {"CB": ["013100", "033100"]},       # peril -> part codes merged separately
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        subs = self.params["subentities"]
        if (not isinstance(subs, (list, tuple)) or len(subs) < 2
                or len(set(subs)) != len(subs) or not all(isinstance(s, str) and s for s in subs)):
            raise ValueError(f"{self.name}: subentities must list at least 2 distinct names, got {subs!r}")
        parts = self.params["parts"]
        if not isinstance(parts, dict) or not all(
                isinstance(v, (list, tuple)) and v and all(isinstance(c, str) and c for c in v)
                for v in parts.values()):
            raise ValueError(f"{self.name}: parts must be {{peril: [codes]}}, got {parts!r}")

    # ------------------------------------------------------------ checks (file names only)
    def _match_one(self, path: Path, tags: list[str], what: str) -> str:
        found = [t for t in tags if _token(t).search(path.stem)]
        if len(found) != 1:
            raise ValueError(f"{path}: {len(found)} {what} found in the file name {found} "
                             f"(exactly one of {tags} expected)")
        return found[0]

    def make_job(self, entity: str, peril: str, spec: Any, entity_folder: Path) -> Job:
        folder = super().make_job(entity, peril, spec, entity_folder).source
        subs = list(self.params["subentities"])
        parts = list(self.params["parts"].get(peril, [None]))

        nested = sorted(p for p in folder.rglob("*.csv") if p.parent != folder)
        if nested:
            raise ValueError(f"{entity}/{peril}: catfiles must be directly in {folder}, "
                             f"found in sub-folders: {[str(p.relative_to(folder)) for p in nested]}")
        files = sorted(p for p in folder.glob("*.csv") if not p.name.startswith((".", "~$")))
        pools = [p.name for p in files if is_pool(p)]
        if pools:
            raise ValueError(f"{entity}/{peril}: pool file(s) not expected for {self.name}: {pools}")

        table: dict[tuple, Path] = {}
        for path in files:
            sub = self._match_one(path, subs, "sub-entity")
            part = self._match_one(path, parts, "part code") if parts != [None] else None
            if (part, sub) in table:
                raise ValueError(f"{entity}/{peril}: two catfiles for {sub}"
                                 f"{f' / {part}' if part else ''}: {table[part, sub].name}, {path.name}")
            table[part, sub] = path

        groups = []
        for part in parts:
            missing = [s for s in subs if (part, s) not in table]
            if missing:
                raise FileNotFoundError(f"{entity}/{peril}: no catfile for {missing}"
                                        f"{f' (part {part})' if part else ''} in {folder}")
            paths = [table[part, s] for s in subs]
            groups.append(MergeGroup(part, paths, output_name(entity, paths, subs)))
        return Job(entity, peril, groups)

    # ------------------------------------------------------------ merge
    @staticmethod
    def _keys(df: pd.DataFrame, path: Path) -> tuple[str, str]:
        years = [c for c in df.columns if _norm(c) in YEAR_KEYS]
        events = [c for c in df.columns if _norm(c) in EVENT_KEYS]
        if len(years) != 1 or len(events) != 1:
            raise KeyError(f"{path.name}: one year and one event id column expected "
                           f"(columns: {list(df.columns)})")
        return years[0], events[0]

    def merge(self, group: MergeGroup, peril: str) -> tuple[pd.DataFrame, dict]:
        subs = self.params["subentities"]
        frames, totals, year_sets = [], [], {}
        keys = None
        for sub, path in zip(subs, group.files):
            df = read_catfile(path)
            ignored = [c for c in RULES.get(peril, {}).get("drop", []) if c in df.columns]
            if ignored:   # columns reformat drops (e.g. NU: SD, not additive): not merged
                print(f"  {path.name}: column(s) {ignored} ignored")
                df = df.drop(columns=ignored)
            year, event = self._keys(df, path)
            keys = keys or (year, event)   # key names of the 1st sub-entity are kept
            df = df.rename(columns={year: keys[0], event: keys[1]})
            losses = [c for c in df.columns if c not in keys]
            if not losses:
                raise ValueError(f"{path.name}: no loss column")
            bad = [c for c in losses if not pd.api.types.is_numeric_dtype(df[c])]
            if bad:
                raise ValueError(f"{path.name}: non-numeric loss column(s) {bad} "
                                 f"(run reformat before {self.name})")
            frames.append(df)
            totals.append(float(df[losses].fillna(0).to_numpy().sum()))
            year_sets[sub] = df.groupby(keys[1])[keys[0]].agg(frozenset)

        # events shared by several sub-entities should occur in the same years in each
        shared = pd.DataFrame(year_sets)
        shared = shared[shared.notna().sum(axis=1) > 1]
        inconsistent = shared[shared.apply(lambda r: r.dropna().nunique() > 1, axis=1)]
        if len(inconsistent):
            print(f"  warning: {len(inconsistent)} EVENTID(s) shared by {subs} with different years, "
                  f"e.g. {list(inconsistent.index[:5])}")

        merged = (pd.concat(frames, ignore_index=True, sort=False)
                  .groupby(list(keys), sort=True).sum().reset_index())
        total = float(merged.drop(columns=list(keys)).to_numpy().sum())
        if not np.isclose(total, sum(totals), rtol=1e-9, atol=1e-6):
            raise ValueError(f"{group.output_name}: check failed, total {total} != "
                             f"sum of the input totals {sum(totals)}")

        event_keys = [set(map(tuple, f[list(keys)].to_numpy().tolist())) for f in frames]
        stats = {"events": dict(zip(subs, map(len, event_keys))),
                 "common": len(set.intersection(*event_keys)), "merged": len(merged),
                 "totals": dict(zip(subs, totals)), "total": total,
                 "lobs": [c for c in merged.columns if c not in keys]}
        return merged, stats

    def load(self, job: Job) -> Any:
        """Reads and merges every group of the peril before its output folder is created."""
        return [(group, *self.merge(group, job.peril)) for group in job.source]

    def process(self, job: Job, data: Any, out_dir: Path) -> None:
        for group, merged, stats in data:
            write_catfile(merged, out_dir / group.output_name)
            label = f" [{group.part}]" if group.part else ""
            print(f"  {group.output_name}{label}: <- {[p.name for p in group.files]}")
            print(f"    events {stats['events']}, common {stats['common']}, merged {stats['merged']}")
            print(f"    total {stats['totals']} -> {stats['total']:.15g}")
            print(f"    {len(stats['lobs'])} LoB(s) {stats['lobs']}")
