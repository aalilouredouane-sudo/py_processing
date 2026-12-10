"""FranceCyberMerge: merges the legal-entity columns of each LoB into a single column (e.g. FRA / CB).

Input catfiles (raw Group MM format, before reformat): Year, Event ID, then one loss column per
LoB and legal entity, named <LOB>_<suffix> with suffix in SHARES (e.g. SA, SA_MUT, MUTUELLE):

    CYBER__AXA_FRANCE_IARD = CYBER__AXA_FRANCE_IARD_SA       x SHARES["SA"]
                           + CYBER__AXA_FRANCE_IARD_SA_MUT   x SHARES["SA_MUT"]
                           + CYBER__AXA_FRANCE_IARD_MUTUELLE x SHARES["MUTUELLE"]

- a missing suffix for a LoB counts as 0;
- a loss column without a known suffix raises an error;
- output: key columns (unchanged) + one column per LoB, same file names and sub-folders;
- check: total output loss = total weighted input loss.
Pool files are copied unchanged.
"""
from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from .base import BaseProcessing, Job
from .reader import is_pool, list_csv, read_catfile, write_catfile

KEY_COLS = ("year", "eventid", "trial")   # compared without case, spaces and underscores


def is_key(col: str) -> bool:
    return str(col).lower().replace(" ", "").replace("_", "") in KEY_COLS


class FranceCyberMerge(BaseProcessing):
    name = "france_cyber_merge"
    default_params = {"shares": {"SA": 1.0, "SA_MUT": 0.89, "MUTUELLE": 1.0}}

    def prepare(self) -> None:
        shares = self.params["shares"]
        if not isinstance(shares, dict) or not shares:
            raise ValueError(f"{self.name}: shares must be a non-empty dict, e.g. {{'SA': 1.0}}")
        # longest suffix first, so that _SA_MUT is not read as _SA
        self.suffixes = sorted(shares, key=len, reverse=True)
        print(f"{self.name}: shares = {shares}")

    def split(self, col: str, path: Path) -> tuple[str, str]:
        """'<LOB>_<suffix>' -> (LOB, suffix)."""
        for suffix in self.suffixes:
            tag = f"_{suffix}"
            if col.endswith(tag) and len(col) > len(tag):
                return col[: -len(tag)], suffix
        raise ValueError(f"{path.name}: column {col!r} has none of the suffixes "
                         f"{['_' + s for s in self.suffixes]}")

    def merge(self, catfile: pd.DataFrame, path: Path) -> pd.DataFrame:
        shares = self.params["shares"]
        keys = [c for c in catfile.columns if is_key(c)]
        if len(keys) < 2:
            raise KeyError(f"{path.name}: year / event id columns not found (columns: {list(catfile.columns)})")
        losses = [c for c in catfile.columns if c not in keys]
        if not losses:
            raise ValueError(f"{path.name}: no loss column")
        bad = [c for c in losses if not pd.api.types.is_numeric_dtype(catfile[c])]
        if bad:
            raise ValueError(f"{path.name}: non-numeric loss column(s) {bad}")

        out = catfile[keys].copy()
        expected = 0.0
        for col in losses:
            lob, suffix = self.split(str(col), path)
            weighted = catfile[col].fillna(0) * float(shares[suffix])
            out[lob] = out[lob] + weighted if lob in out.columns else weighted
            expected += weighted.sum()

        total = out.drop(columns=keys).to_numpy().sum()
        if not np.isclose(total, expected, rtol=1e-9, atol=1e-6):
            raise ValueError(f"{path.name}: check failed, total {total} != weighted input total {expected}")
        return out

    def load(self, job: Job) -> Any:
        """Reads and merges every file before the output folder is created."""
        files = list_csv(job.source)
        catfiles = [f for f in files if not is_pool(f)]
        if not catfiles:
            raise FileNotFoundError(f"{job.entity}/{job.peril}: no catfile in {job.source}")
        if len(catfiles) != 2:
            print(f"  warning: {len(catfiles)} catfiles found (2 expected: first party / third party)")
        results = []
        for file in files:
            results.append((file, None if is_pool(file) else self.merge(read_catfile(file), file)))
        return results

    def process(self, job: Job, data: Any, out_dir: Path) -> None:
        for file, merged in data:
            rel = file.relative_to(job.source)
            out = out_dir / rel
            if merged is None:
                out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(file, out)
                print(f"  {rel}: pool file copied unchanged")
                continue
            write_catfile(merged, out)
            lobs = [c for c in merged.columns if not is_key(c)]
            print(f"  {rel}: {len(lobs)} LoB(s) {lobs}")
