"""Loss adjustment: losses are multiplied by a factor.

- FxConversion (conversion of from_USD_to_MXN.R): factor = exchange rate read from the MCET;
  the currency is replaced in the file name (e.g. ..._USD_... -> ..._MXN_...).
- Rescale (conversion of UK_Exposure_Rescale.R): factor = rate; file names are kept.
Pool file: the loss column is multiplied. Catfile: every column except year and eventid.
Segments / runs are processed and their layout is reproduced in the output.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd

from .base import BaseProcessing, Job
from .config import MCET_HEADER_ROW, MCET_SHEET
from .reader import find_col, is_pool, list_csv, read_catfile, write_catfile


def is_key_col(col: str) -> bool:
    """Columns that are not losses: year (or *yearid*) and eventid."""
    c = str(col).strip().lower()
    return c in ("year", "eventid") or "yearid" in c


class LossAdjustment(BaseProcessing):
    """Common engine: multiplies every loss by self.factor and names the outputs with self.output_name()."""
    factor: float = 1.0

    def output_name(self, name: str) -> str:
        return name

    def process(self, job: Job, data: Any, out_dir: Path) -> None:
        for file in list_csv(job.source):
            rel = file.relative_to(job.source)
            catfile = read_catfile(file)
            if is_pool(file):
                loss_cols = [find_col(catfile, "loss", file)]
            else:
                find_col(catfile, "eventid", file)       # checks that it is a catfile
                loss_cols = [c for c in catfile.columns if not is_key_col(c)]
            catfile[loss_cols] = catfile[loss_cols] * self.factor

            out = out_dir / rel.parent / self.output_name(file.name)
            write_catfile(catfile, out)
            print(f"  {rel} -> {out.relative_to(out_dir)} (losses x {self.factor})")


class FxConversion(LossAdjustment):
    name = "fx"
    required_params = ("mcet", "from", "to")

    def prepare(self) -> None:
        self.base = str(self.params["from"]).upper()
        self.target = str(self.params["to"]).upper()
        self.factor = self.read_fx_rate(Path(self.params["mcet"]), self.base, self.target)
        print(f"fx: rate {self.base} -> {self.target} = {self.factor}")

    def output_name(self, name: str) -> str:
        return name.replace(self.base, self.target)

    @staticmethod
    def read_fx_rate(mcet: Path, base: str, target: str) -> float:
        """Exchange rate from the MCET: sheet "FX rates", header on row 7, row = base currency, column = target."""
        if not mcet.is_file():
            raise FileNotFoundError(f"MCET not found: {mcet}")
        table = pd.read_excel(mcet, sheet_name=MCET_SHEET, header=MCET_HEADER_ROW - 1)
        table = table.dropna(axis=1, how="all")
        table = table.set_index(table.columns[0])
        if base not in table.index:
            raise KeyError(f"{mcet.name}: currency {base} not found in the rows of sheet {MCET_SHEET}")
        if target not in table.columns:
            raise KeyError(f"{mcet.name}: currency {target} not found in the columns of sheet {MCET_SHEET}")
        return float(table.loc[base, target])


class Rescale(LossAdjustment):
    name = "rescale"
    required_params = ("rate",)

    def prepare(self) -> None:
        self.factor = float(self.params["rate"])
        if self.factor <= 0:
            raise ValueError(f"rescale: rate {self.factor} must be > 0")
        print(f"rescale: factor = {self.factor}")
