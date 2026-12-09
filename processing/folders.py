"""Folder layout: finding entities, protecting the inputs, creating the outputs."""
from __future__ import annotations

import shutil
from pathlib import Path


def find_entity_folder(root: Path, entity: str) -> Path:
    """Folder named <entity> under root, at any depth, containing at least one subfolder
    (as in py_aggregation_cat). If there are several, the shallowest one is used."""
    candidates = [p for p in root.rglob(entity)
                  if p.name == entity and p.is_dir() and any(c.is_dir() for c in p.iterdir())]
    if not candidates:
        raise FileNotFoundError(f"Entity {entity} not found under {root}")
    return min(candidates, key=lambda p: (len(p.parts), str(p)))


def check_output_folder(input_folder: Path, output_folder: Path) -> None:
    """INPUT_FOLDER and OUTPUT_FOLDER must be separate: neither may contain the other.
    This way nothing written or replaced in OUTPUT_FOLDER can ever touch the inputs."""
    if not input_folder.is_dir():
        raise FileNotFoundError(f"INPUT_FOLDER not found: {input_folder}")
    inp, out = input_folder.resolve(), output_folder.resolve()
    if out == inp or inp in out.parents or out in inp.parents:
        raise ValueError(f"INPUT_FOLDER ({inp}) and OUTPUT_FOLDER ({out}) must be two separate folders "
                         "(neither may contain the other): original files are never modified")


def new_output_dir(path: Path) -> None:
    """Creates the output folder <entity>/<peril>; if it already exists, it is replaced."""
    if path.exists():
        print(f"  {path} already exists: replaced")
        shutil.rmtree(path)
    path.mkdir(parents=True)
