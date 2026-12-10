"""BaseProcessing: skeleton shared by every processing.

run() = check() then, for each job (one entity x peril):
    data = load(job)                          # read and check the input files (optional)
    new_output_dir(OUTPUT_FOLDER/<entity>/<peril>)
    process(job, data, out_dir)               # write the processed files

Everything that can be checked without writing (folders, targets, parameters) is checked in check(),
before anything is written. Input files are only read, never modified.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from .folders import check_output_folder, find_entity_folder, new_output_dir

ALL_PERILS = "ALL"   # TARGETS = {"MEX": "ALL"}: every peril folder of the entity


@dataclass
class Job:
    entity: str
    peril: str        # processed peril (for aggregation: the target peril)
    source: Any       # input peril folder (for aggregation: the sub-perils to group)


class BaseProcessing:
    name = ""
    required_params: tuple[str, ...] = ()   # parameters that must be given in main.py
    default_params: dict[str, Any] = {}     # optional parameters and their default value

    def __init__(self, input_folder: Path, output_folder: Path, targets: dict, params: dict | None = None):
        self.input_folder = Path(input_folder)
        self.output_folder = Path(output_folder)
        self.targets = targets
        self.params = self._read_params(params or {})
        self.jobs: list[Job] = []

    # ------------------------------------------------------------ checks
    def _read_params(self, params: dict) -> dict:
        allowed = set(self.required_params) | set(self.default_params)
        unknown = sorted(set(params) - allowed)
        if unknown:
            raise ValueError(f"{self.name}: unknown parameter(s) {unknown} (allowed: {sorted(allowed)})")
        missing = [p for p in self.required_params if p not in params]
        if missing:
            raise ValueError(f"{self.name}: missing parameter(s) {missing}")
        return {**self.default_params, **params}

    def iter_targets(self) -> Iterator[tuple[str, str, Any]]:
        """(entity, peril, spec) for each target. Default: TARGETS = {entity: [perils] or "ALL"}."""
        if not isinstance(self.targets, dict) or not self.targets:
            raise ValueError(f"{self.name}: TARGETS must be a non-empty dict, e.g. {{'MEX': ['GL', 'IND']}}")
        for entity, perils in self.targets.items():
            if perils == ALL_PERILS:
                yield entity, ALL_PERILS, None
                continue
            if not isinstance(perils, (list, tuple)):
                raise ValueError(f"{self.name}: TARGETS['{entity}'] must be a list of perils or "
                                 f"'{ALL_PERILS}', got {perils!r}")
            for peril in perils:
                yield entity, peril, None

    def make_job(self, entity: str, peril: str, spec: Any, entity_folder: Path) -> Job:
        """Checks one target and returns its job. Default: the peril folder must exist."""
        folder = entity_folder / peril
        if not folder.is_dir():
            raise FileNotFoundError(f"{entity}/{peril}: folder not found ({folder})")
        return Job(entity, peril, folder)

    def check(self) -> None:
        """Checks everything that can be checked before writing anything."""
        check_output_folder(self.input_folder, self.output_folder)
        entity_folders: dict[str, Path] = {}
        self.jobs = []
        for entity, peril, spec in self.iter_targets():
            if entity not in entity_folders:
                entity_folders[entity] = find_entity_folder(self.input_folder, entity)
            if peril == ALL_PERILS:
                perils = sorted(p.name for p in entity_folders[entity].iterdir() if p.is_dir())
                print(f"{entity}: all perils -> {perils}")
            else:
                perils = [peril]
            for one_peril in perils:
                self.jobs.append(self.make_job(entity, one_peril, spec, entity_folders[entity]))

    # ------------------------------------------------------------ processing
    def prepare(self) -> None:
        """Called once after check(), before the first job (e.g. reading an exchange rate)."""

    def load(self, job: Job) -> Any:
        """Reads and checks the input files of one job, before its output folder is created."""
        return None

    def process(self, job: Job, data: Any, out_dir: Path) -> None:
        raise NotImplementedError

    def run(self) -> None:
        self.check()
        self.prepare()
        for job in self.jobs:
            print(f"{job.entity}/{job.peril}")
            data = self.load(job)
            out_dir = self.output_folder / job.entity / job.peril
            new_output_dir(out_dir)
            self.process(job, data, out_dir)
