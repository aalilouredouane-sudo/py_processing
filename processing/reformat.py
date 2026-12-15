"""Reformat: puts Group MM catfiles (NU, LB, CB) into the Local MM format.

Conversion of Reformat_Nuclear_files.R / Reformat_Liability_files.R / Reformat_Cyber_files.R.
Output columns: YEAR, EVENTID, then one column per LoB. If the only loss column left is Mean
(NU), it is renamed AggregatedSTECLoBs; any other single loss column keeps its name. The rule applied depends on the peril folder name (see RULES in config.py).
Pool files are copied unchanged.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pandas as pd

from .base import BaseProcessing, Job
from .config import RULES, SINGLE_LOB_NAME, SINGLE_LOB_SOURCE
from .reader import is_pool, list_csv, read_catfile, write_catfile


class Reformat(BaseProcessing):
    name = "reformat"

    def make_job(self, entity: str, peril: str, spec: Any, entity_folder: Path) -> Job:
        if peril not in RULES:
            raise ValueError(f"{entity}/{peril}: no reformat rule for this peril (rules: {list(RULES)})")
        return super().make_job(entity, peril, spec, entity_folder)

    def process(self, job: Job, data: Any, out_dir: Path) -> None:
        rule = RULES[job.peril]
        for file in list_csv(job.source):
            rel = file.relative_to(job.source)
            out = out_dir / rel
            if is_pool(file):
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, out)
                print(f"  {rel}: pool file copied unchanged")
                continue
            catfile = self.reformat(read_catfile(file), rule, file, job.peril)
            write_catfile(catfile, out)
            print(f"  {rel} -> {list(catfile.columns)}")

    @staticmethod
    def reformat(catfile: pd.DataFrame, rule: dict, file: Path, peril: str) -> pd.DataFrame:
        catfile = catfile.rename(columns=rule["rename"])
        catfile = catfile.drop(columns=[c for c in rule["drop"] if c in catfile.columns])
        for key in ("YEAR", "EVENTID"):
            if key not in catfile.columns:
                raise KeyError(f"{file}: column {key} missing after renaming (columns: {list(catfile.columns)})")

        loss_cols = [c for c in catfile.columns if c not in ("YEAR", "EVENTID")]
        not_numeric = [c for c in loss_cols if not pd.api.types.is_numeric_dtype(catfile[c])]
        if not_numeric:
            raise ValueError(f"{file}: non-numeric column(s) {not_numeric} cannot be losses. "
                             f"If they are descriptive columns, add them to RULES['{peril}']['drop'] in config.py.")
        if loss_cols == [SINGLE_LOB_SOURCE]:
            catfile = catfile.rename(columns={SINGLE_LOB_SOURCE: SINGLE_LOB_NAME})
        return catfile
