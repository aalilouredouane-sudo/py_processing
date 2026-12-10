"""Loss adjustment: losses are multiplied by a factor.

- FxConversion (conversion of from_USD_to_MXN.R): factor = exchange rate, per entity or entity/peril,
  read from the MCET or fixed; the currency is replaced in the file name (e.g. ..._USD_... -> ..._MXN_...).
- Rescale (conversion of UK_Exposure_Rescale.R): factor = rate, per entity or entity/peril; file names are kept.
Keys of conversions / rates: "<entity>" = every peril of the entity, "<entity>/<peril>" = that peril only
(has priority over "<entity>").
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
    """Common engine: multiplies every loss by factor(job) and names the outputs with output_name()."""

    def factor(self, job: Job) -> float:
        raise NotImplementedError

    def output_name(self, name: str, job: Job) -> str:
        return name

    def per_job(self, param: str) -> dict[tuple[str, str], Any]:
        """Value of PARAMS[param] for each job: key "<entity>/<peril>" first, then "<entity>"."""
        mapping = self.params[param]
        if not isinstance(mapping, dict) or not mapping:
            raise ValueError(f"{self.name}: {param} must be a non-empty dict of '<entity>' or "
                             f"'<entity>/<peril>' -> value")
        for key in mapping:
            if str(key).count("/") > 1:
                raise ValueError(f"{self.name}: {param} key '{key}' must be '<entity>' or '<entity>/<peril>'")
        values, used = {}, set()
        for job in self.jobs:
            for key in (f"{job.entity}/{job.peril}", job.entity):
                if key in mapping:
                    values[(job.entity, job.peril)] = mapping[key]
                    used.add(key)
                    break
            else:
                raise KeyError(f"{self.name}: nothing for {job.entity}/{job.peril} in {param}: add "
                               f"'{job.entity}' or '{job.entity}/{job.peril}'")
        for key in sorted(set(mapping) - used):
            print(f"{self.name}: warning, {param} '{key}' is not used by TARGETS")
        return values

    def process(self, job: Job, data: Any, out_dir: Path) -> None:
        factor = self.factor(job)
        for file in list_csv(job.source):
            rel = file.relative_to(job.source)
            catfile = read_catfile(file)
            if is_pool(file):
                loss_cols = [find_col(catfile, "loss", file)]
            else:
                find_col(catfile, "eventid", file)       # checks that it is a catfile
                loss_cols = [c for c in catfile.columns if not is_key_col(c)]
            catfile[loss_cols] = catfile[loss_cols] * factor

            out = out_dir / rel.parent / self.output_name(file.name, job)
            write_catfile(catfile, out)
            print(f"  {rel} -> {out.relative_to(out_dir)} (losses x {factor})")


class FxConversion(LossAdjustment):
    """conversions = {"MEX": {...}, "XL/TE": {...}}: key "<entity>" = every peril of the entity,
    key "<entity>/<peril>" = that peril only (has priority). Entry: {"from", "to"} -> rate read
    from the MCET, or {"from", "to", "rate"} -> fixed rate. from / to also rename the files."""
    name = "fx"
    required_params = ("conversions",)
    default_params = {"mcet": None}

    def prepare(self) -> None:
        for key, entry in self.params["conversions"].items():
            self.check_entry(key, entry)
        self.conv: dict[tuple[str, str], dict] = {
            job: {"from": str(e["from"]).upper(), "to": str(e["to"]).upper(), "rate": e.get("rate")}
            for job, e in self.per_job("conversions").items()}

        # MCET read once, only if a conversion has no fixed rate
        table = None
        if any(c["rate"] is None for c in self.conv.values()):
            if self.params["mcet"] is None:
                raise ValueError("fx: 'mcet' is required when a conversion has no fixed 'rate'")
            table = self.read_mcet(Path(self.params["mcet"]))
        for (entity, peril), c in self.conv.items():
            if c["rate"] is None:
                c["rate"], source = self.mcet_rate(table, c["from"], c["to"]), "MCET"
            else:
                c["rate"], source = float(c["rate"]), "fixed"
            print(f"fx: {entity}/{peril}: {c['from']} -> {c['to']} = {c['rate']} ({source})")

    @staticmethod
    def check_entry(key: str, entry: Any) -> None:
        if not isinstance(entry, dict):
            raise ValueError(f"fx: conversions['{key}'] must be a dict, got {entry!r}")
        missing = [k for k in ("from", "to") if k not in entry]
        unknown = sorted(set(entry) - {"from", "to", "rate"})
        if missing or unknown:
            raise ValueError(f"fx: conversions['{key}']: missing {missing}, unknown {unknown} "
                             f"(allowed: from, to, rate)")
        if "rate" in entry and not float(entry["rate"]) > 0:
            raise ValueError(f"fx: conversions['{key}']: rate {entry['rate']} must be > 0")

    def factor(self, job: Job) -> float:
        return self.conv[(job.entity, job.peril)]["rate"]

    def output_name(self, name: str, job: Job) -> str:
        c = self.conv[(job.entity, job.peril)]
        return name.replace(c["from"], c["to"])

    @staticmethod
    def read_mcet(mcet: Path) -> pd.DataFrame:
        """Sheet "FX rates", header on row 7: rows = base currency, columns = target currency."""
        if not mcet.is_file():
            raise FileNotFoundError(f"MCET not found: {mcet}")
        table = pd.read_excel(mcet, sheet_name=MCET_SHEET, header=MCET_HEADER_ROW - 1)
        table = table.dropna(axis=1, how="all")
        return table.set_index(table.columns[0])

    @staticmethod
    def mcet_rate(table: pd.DataFrame, base: str, target: str) -> float:
        if base not in table.index:
            raise KeyError(f"MCET: currency {base} not found in the rows of sheet {MCET_SHEET}")
        if target not in table.columns:
            raise KeyError(f"MCET: currency {target} not found in the columns of sheet {MCET_SHEET}")
        return float(table.loc[base, target])


class Rescale(LossAdjustment):
    """rates = {"UK/TE": 0.2, "XL": 0.5}: factor per entity or entity/peril."""
    name = "rescale"
    required_params = ("rates",)

    def prepare(self) -> None:
        self.rates: dict[tuple[str, str], float] = {}
        for (entity, peril), rate in self.per_job("rates").items():
            if isinstance(rate, bool) or not isinstance(rate, (int, float)) or rate <= 0:
                raise ValueError(f"rescale: rate {rate!r} for {entity}/{peril} must be a number > 0")
            self.rates[(entity, peril)] = float(rate)
            print(f"rescale: {entity}/{peril}: factor = {float(rate)}")

    def factor(self, job: Job) -> float:
        return self.rates[(job.entity, job.peril)]
