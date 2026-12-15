"""ProcessingPipeline: picks the processing class from PROCESSING and runs it."""
from __future__ import annotations

from pathlib import Path

from .aggregation import SubperilAggregation
from .base import BaseProcessing
from .france_cyber_merge import FranceCyberMerge
from .loss_adjustment import FxConversion, Rescale
from .reformat import Reformat
from .xl_merge import XlMerge

PROCESSINGS: dict[str, type[BaseProcessing]] = {
    "reformat": Reformat,
    "fx": FxConversion,
    "rescale": Rescale,
    "aggregation": SubperilAggregation,
    "france_cyber_merge": FranceCyberMerge,
    "xl_merge": XlMerge,
}


class ProcessingPipeline:
    def __init__(self, input_folder: Path, output_folder: Path, processing: str,
                 targets: dict, params: dict | None = None):
        if processing not in PROCESSINGS:
            raise ValueError(f"Unknown PROCESSING {processing!r}: use one of {list(PROCESSINGS)}")
        self.processing = PROCESSINGS[processing](input_folder, output_folder, targets, params)

    def run(self) -> None:
        p = self.processing
        print("------------------------------------------------------")
        print(f"Processing : {p.name}")
        print(f"Input      : {p.input_folder}")
        print(f"Output     : {p.output_folder}")
        print("------------------------------------------------------")
        p.run()
        print("------------------------------------------------------")
        print(f"Files written to: {p.output_folder}")
