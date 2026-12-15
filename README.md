# py_processing

Python code that performs all the processing for the MM process.

Python conversion of the R scripts used to process the Man-Made catfiles. Same layout as py_aggregation_cat: a `main.py` holding the run parameters, and a `processing/` package.

```
pip install -r requirements.txt     # or let main.py install the missing packages
python main.py
```

## Processings

| `PROCESSING` | Family | Original R script | What it does |
|---|---|---|---|
| `"reformat"` | format | `Reformat_Nuclear/Liability/Cyber_files.R` | Converts Group MM catfiles (NU, LB, CB) to the Local MM format: `YEAR, EVENTID`, one column per LoB (a single `Mean` column is renamed `AggregatedSTECLoBs`) |
| `"fx"` | loss adjustment | `from_USD_to_MXN.R` | Multiplies losses by an exchange rate (MCET or fixed, per entity or entity/peril) and replaces the currency in the file names |
| `"rescale"` | loss adjustment | `UK_Exposure_Rescale.R` | Multiplies losses by a rescale rate (per entity or entity/peril); file names are kept |
| `"aggregation"` | aggregation | `subperil_aggregator.R` | Groups sub-perils (e.g. GL + IND) into a target peril (e.g. CF), shifting the EVENTIDs |
| `"france_cyber_merge"` | format | — (new) | Merges the legal-entity columns of each LoB (e.g. FRA / CB: `LOB = LOB_SA + 89% LOB_SA_MUT + LOB_MUTUELLE`) |
| `"xl_merge"` | format | — (new) | Merges the XLI and XLR catfiles of a Group MM peril (NU, LB, CB) into one XL catfile, event by event (no EVENTID shift) |

A run applies a single processing.

## Processing order

To chain processings, use the `OUTPUT_FOLDER` of one run as the `INPUT_FOLDER` of the next one. An output folder only contains the entities x perils that were processed: the folder finally given to py_aggregation_cat must gather the processed perils and the perils that needed no processing.

| # | `PROCESSING` | For | Note |
|---|---|---|---|
| 1 | `france_cyber_merge` | FRA / CB | **On raw files, before reformat** (needs the raw column names) |
| 2 | `reformat` | Group MM perils: NU, LB, CB | |
| 3 | `xl_merge` | XL / NU, LB, CB | Before or after reformat (it ignores the columns reformat drops); after is recommended |
| 4 | `aggregation` | Sub-perils to group (e.g. MEX: CF <- GL + IND) | The sub-perils of a group must share a currency: run `fx` first otherwise |
| 5 | `fx` | Entities / perils in the wrong currency | Multiplies the losses: its place in the chain does not change the result |
| 6 | `rescale` | e.g. UK / TE | Same |
| → | py_aggregation_cat | All entities | `units` must match the unit of the files |

Example for XL:

```python
# run 1: 01_raw -> 02_reformat
PROCESSING = "reformat";  TARGETS = {"XL": ["NU", "LB", "CB"]}
# run 2: 02_reformat -> 03_xl_merge
PROCESSING = "xl_merge";  TARGETS = {"XL": ["NU", "LB", "CB"]}
# run 3, if needed: 03_xl_merge -> 04_fx
PROCESSING = "fx";  TARGETS = {"XL": ["NU", "LB", "CB"]}
PARAMS["fx"]["conversions"] = {"XL": {"from": "USD", "to": "EUR"}}
```

Then copy `04_fx/XL/{NU, LB, CB}` into the py_aggregation_cat input folder, next to the other XL perils (TE, CF...) and the other entities.

At each run:
- the script stops **before writing** if an entity, a peril, a file or a parameter is missing;
- an `<entity>/<peril>` folder already in the output is replaced;
- for `xl_merge`, check the printed `events ... common ... merged` and `total` lines: the number of common events must be plausible and the total must equal XLI + XLR.

## Parameters (main.py)

```python
INPUT_FOLDER  = Path(...)   # root of the catfiles (same layout as py_aggregation_cat)
OUTPUT_FOLDER = Path(...)   # output root, separate from INPUT_FOLDER
PROCESSING = "fx"           # "reformat" | "fx" | "rescale" | "aggregation" | "france_cyber_merge" | "xl_merge"

TARGETS = {"MEX": ["GL", "IND"], "XL": "ALL"}  # entity -> perils, or "ALL" for every peril of the entity
# for "aggregation": entity -> {target peril: [sub-perils]}
# TARGETS = {"MEX": {"CF": ["GL", "IND"]}, "FRA": {"CONSTRUCTION": ["CONSTR_INTL", "CONSTR_NA"]}}

PARAMS = {
    "reformat": {},                                              # rules per peril: RULES in processing/config.py
    "fx": {"mcet": Path(...),                                    # only for conversions without "rate"
           "conversions": {"MEX":   {"from": "USD", "to": "MXN"},                 # MCET rate, every MEX peril
                           "XL/TE": {"from": "USD", "to": "EUR", "rate": 0.92}}}, # fixed rate, XL/TE only
    "rescale": {"rates": {"UK/TE": 0.2, "XL": 0.5}},           # UK/TE x 0.2, every XL peril x 0.5
    "aggregation": {"currency": {"MEX": "MXN", "FRA": "EUR"},
                    "eventid_offset": 100000000, "shift_catfiles": True},
    "france_cyber_merge": {"shares": {"SA": 1.0, "SA_MUT": 0.89, "MUTUELLE": 1.0}},
    "xl_merge": {"subentities": ["XLI", "XLR"], "parts": {"CB": ["013100", "033100"]}},
}
```

Only the parameters of the chosen processing are used. A missing or unknown parameter (typo) stops the script.

## Input and output layout

**Input**, same layout as py_aggregation_cat:

```
<INPUT_FOLDER>/
├── FRA/                              # entity folder (at any depth under INPUT_FOLDER)
│   ├── CF/                           # peril WITHOUT segments: catfiles directly in the folder
│   │   ├── FRA_CF.csv
│   │   └── FRA_CF_pool_property.csv
│   └── TE/                           # peril WITH segments
│       ├── RL/                       # segment
│       │   └── run1/                 # run
│       │       ├── FRA_TE_RL.csv
│       │       └── FRA_TE_RL_pool_property.csv
│       └── RM/
│           └── run1/
│               └── FRA_TE_RM.csv
└── MEX/
    └── ...
```

- An entity folder has the entity's name and contains at least one sub-folder (one per peril). If it appears several times, the shallowest one is used.
- **Catfile** (`.csv`): columns `year`, `eventid`, then one column per LoB.
- **Pool file**: any file whose name contains `pool_property`, with columns `year`, `eventid`, `loss`.
- Column names are case-insensitive (except for reformat, see below). The `,` or `;` separator is detected (a `;` file has `,` decimals).
- Only `.csv` files are read. Other files are ignored and not copied.

Where the catfiles come from:

| Source | Perils | Content |
|---|---|---|
| Terrorism & conflagration tool | TE, IND, GL | 1 catfile + 1 pool_property catfile |
| Multiline tool | any (e.g. XL IND/GL, construction) | 1 catfile, no pool |
| Group MM | NU, LB, CB | Group MM format, to be run through `reformat` |

**Output**: `<OUTPUT_FOLDER>/<entity>/<peril>/[segment/run/]`, with the same layout, so it can be passed as is to py_aggregation_cat or to another processing.
- It only contains the processed entities x perils.
- `TARGETS = {"<entity>": "ALL"}` processes every peril folder of the entity (reformat, fx, rescale, france_cyber_merge).
- If an `<entity>/<peril>` folder already exists in the output, it is replaced. Other folders are not touched.
- Files are written with `,` as separator and `.` as decimal mark.

**Safety checks**: before writing anything, the script stops with a clear message if an entity or peril cannot be found, if `TARGETS` or `PARAMS` are badly filled, or if `INPUT_FOLDER` and `OUTPUT_FOLDER` are not two separate folders (equal, or one inside the other). Input files can therefore never be overwritten or deleted.

## Processing details

### reformat
- The rule applied depends on the peril folder name (`RULES` in `processing/config.py`). A peril without a rule raises an error. To add a peril, add an entry to `RULES`.
- Expected input format (column names must be written exactly like this, case included):

  | Peril | Renamed keys | Dropped columns | Columns kept as losses |
  |---|---|---|---|
  | NU | `Trial` → `YEAR`, `EventID` → `EVENTID` | `SD` | the rest (in practice `Mean`) |
  | LB | `Year` → `YEAR`, `Event ID` → `EVENTID` | `Model_ID`, `origine`, `CountryNaceCode`, `Sectorial_Sector`, `Serial_Sector`, `Sectorial_Cover` | the rest: one column per LoB |
  | CB | `Year` → `YEAR`, `Event ID` → `EVENTID` | none | the rest: one column per LoB |

- All loss columns must be numeric. Otherwise the script stops and lists the offending columns: if they are descriptive columns, add them to the peril's `drop` in `RULES`.
- If the only loss column left is `Mean` (NU), it is renamed `AggregatedSTECLoBs`. Any other single loss column (a real LoB name) keeps its name. The names are set in `config.py` (`SINGLE_LOB_SOURCE`, `SINGLE_LOB_NAME`).
- Pool files are copied unchanged.

### fx and rescale
- Pool file: the `loss` column is multiplied. Catfile: every column except `year` (or `*yearid*`) and `eventid`.
- `fx`: one conversion per entity or entity/peril, in `conversions`:
  - key `"<entity>"`: every peril of the entity; key `"<entity>/<peril>"`: that peril only, has priority over `"<entity>"`;
  - entry `{"from", "to"}`: rate read from the MCET (sheet `FX rates`, header on row 7, row = `from` currency, column = `to` currency);
  - entry `{"from", "to", "rate"}`: fixed rate (> 0);
  - `mcet` is only required if at least one conversion has no `rate`; it is read once;
  - every entity x peril of `TARGETS` must have a conversion, otherwise the script stops before writing; unused conversions print a warning;
  - the rate used and its source (MCET / fixed) are printed for each entity/peril;
  - the currency is replaced in the file name (plain text replacement: every occurrence of `from` in the name is replaced by `to`).
- `rescale`: one factor (> 0) per entity or entity/peril, in `rates`, with the same keys and priority as fx `conversions` (e.g. `{"XL": 0.5, "XL/TE": 0.2}`: TE x 0.2, every other XL peril x 0.5). Every entity x peril of `TARGETS` must have a rate; unused rates print a warning. File names are kept.
- Segments and runs are processed and their layout is reproduced.

### aggregation
- `TARGETS`: entity -> {target peril: sub-perils}. Several groups are allowed per entity. A sub-peril can only belong to one group.
- In each group, the 1st sub-peril keeps its EVENTIDs and the next ones are shifted by `eventid_offset`, `2 x eventid_offset`... All input EVENTIDs must be lower than `eventid_offset`.
- In a group, either all sub-perils have a pool file (T&C tool) or none does (multiline tool). A mix stops the script: in py_aggregation_cat the pool file replaces the sum of the catfiles, so a partially merged pool would drop sub-perils.
- Input format:
  - catfiles are directly in the sub-peril folder (no segments): at least 1 catfile and 0 or 1 pool file;
  - catfile: `eventid` column required, the other columns are kept as is;
  - pool file: `year` and `eventid` columns required, and the same columns in every sub-peril of the group.
- All files of a group are read and checked before anything is written for that group.
- Output `<OUTPUT_FOLDER>/<entity>/<target peril>/`:
  - the catfiles, with the sub-peril as suffix (`..._EURGL.csv`);
  - if there are pool files, the merged pool `f2_MM_<entity>_<entity>_<target>_<target>_000000_<currency>_pool_property.csv`, sorted by year.
- `currency`: entity -> currency, used in the merged pool name. Required for every entity with pool files, ignored for groups without pools.
- `shift_catfiles`: `True` to also shift the catfile EVENTIDs (the R script only shifted the pool file).

### france_cyber_merge
- Use case: FRA / CB (normally 2 catfiles per folder, first party `*CB_01_013100_*` and third party `*CB_01_033100_*`; any other number of catfiles prints a warning). Applied to the raw files, **before** reformat.
- Input format: `Year`, `Event ID`, then one loss column per LoB and legal entity, named `<LOB>_<suffix>` with a suffix from `shares` (`SA`, `SA_MUT`, `MUTUELLE`).
- For each LoB: `<LOB> = <LOB>_SA x 100% + <LOB>_SA_MUT x 89% + <LOB>_MUTUELLE x 100%` (rates in `shares`). The longest suffix is tested first (`_SA_MUT` before `_SA`).
- A missing suffix for a LoB counts as 0. A loss column without a known suffix stops the script.
- Output: key columns unchanged (`Year`, `Event ID`) + one column per LoB, same file names. Pool files are copied unchanged.
- Check: total output loss = total weighted input loss. All files are read and computed before anything is written.

### xl_merge
- Use case: XL Group MM perils (NU, LB, CB), whose catfiles come per sub-entity (XLI and XLR). `TARGETS = {"XL": ["NU", "LB", "CB"]}`. Works on raw or reformatted files: the columns reformat drops (NU `SD`, LB descriptive columns) are ignored, so they are never summed.
- Input: the catfiles are directly in `XL/<peril>/` (no sub-folder), one per sub-entity, recognised by the `XLI` / `XLR` token in the file name (`subentities`). Pool files are not expected and stop the script.
- CB: each sub-entity has one catfile per part, recognised by its code in the file name (`parts`: `013100` first party, `033100` third party). XLI and XLR are merged part by part.
- EVENTIDs are consistent between XLI and XLR, so the files are merged on the event, not concatenated:
  - full outer join on (`YEAR`, `EVENTID`): an event missing from a sub-entity counts as 0 there;
  - a LoB present in both sub-entities is summed; a LoB present in one only is kept;
  - no EVENTID shift; the output is sorted by `YEAR` then `EVENTID`.
- Output: `<OUTPUT_FOLDER>/XL/<peril>/`. The file is named after the inputs, with the part of the name that differs between XLI and XLR (sub-entity, region) replaced by `XL`: `MM_XLI_NAU_XXX_CB_CB_01_013100_USD` + `MM_XLR_WLD_XXX_CB_CB_01_013100_USD` -> `MM_XL_XXX_CB_CB_01_013100_USD`. If the names differ in several places, `XLI` is replaced by `XL` in the XLI name and a warning is printed.
- Checks:
  - file pairing (one catfile per sub-entity and per part) for every peril, before anything is written;
  - the columns reformat drops for the peril (`RULES`: NU `SD`, LB `Model_ID`, `origine`...) are ignored; every other loss column must be numeric; total output loss = total XLI + total XLR;
  - warning if an EVENTID present in both sub-entities does not occur in the same years in each.
- Printed for each file: number of events per sub-entity, common events, merged events, totals and LoBs.

## Code structure

```
py_processing/
├── main.py                  # run parameters + ProcessingPipeline(...).run()
├── requirements.txt
└── processing/
    ├── __init__.py          # classes exposed by the package
    ├── config.py            # constants: reformat RULES, SINGLE_LOB_SOURCE / SINGLE_LOB_NAME, POOL_TAG, MCET sheet, merged pool name
    ├── reader.py            # csv read / write: read_catfile, write_catfile, find_col, list_csv, is_pool
    ├── folders.py           # folder layout: find_entity_folder, check_output_folder, new_output_dir
    ├── pipeline.py          # ProcessingPipeline: picks the class from PROCESSING and runs it
    ├── base.py              # BaseProcessing: shared skeleton (checks, loop over entities x perils)
    ├── reformat.py          # Reformat(BaseProcessing)
    ├── loss_adjustment.py   # LossAdjustment(BaseProcessing) -> FxConversion, Rescale
    ├── aggregation.py       # SubperilAggregation(BaseProcessing)
    ├── france_cyber_merge.py # FranceCyberMerge(BaseProcessing)
    └── xl_merge.py           # XlMerge(BaseProcessing)
```

**`BaseProcessing.run()`**:
1. `check()`: separate input / output folders, entities and perils present, well-formed `TARGETS` (`iter_targets()`, `make_job()`), complete parameters;
2. `prepare()`: once, before the first job (e.g. reading the exchange rate);
3. for each entity x peril: `load()` reads and checks the files, then the output folder is created (or replaced), then `process()` writes the processed files.

Each processing only overrides what is specific to it:

| Class | Overrides |
|---|---|
| `Reformat` | `make_job()` (a rule must exist for the peril), `process()` |
| `LossAdjustment` | `process()`: multiplies losses by `factor(job)`, names the outputs with `output_name(name, job)`; `per_job()`: resolves `"<entity>/<peril>"` then `"<entity>"` keys |
| `FxConversion` | `prepare()` (conversion per entity/peril, MCET or fixed rate), `factor()`, `output_name()` (replaces the currency) |
| `Rescale` | `prepare()` (rate per entity/peril), `factor()` |
| `SubperilAggregation` | `iter_targets()`, `make_job()` (groups, pools, currency), `load()`, `process()` |
| `FranceCyberMerge` | `prepare()` (rates), `load()` (computation + check), `process()` |
| `XlMerge` | `make_job()` (pairs the XLI / XLR files, per part for CB), `load()` (merge + checks), `process()` |

To add a processing: create a class inheriting from `BaseProcessing`, add it to `PROCESSINGS` in `pipeline.py` and to `PARAMS` in `main.py`.

## Differences with the R scripts

- Input files are never modified: everything is written to a separate `OUTPUT_FOLDER`.
- A single input folder for every processing, with the py_aggregation_cat layout.
- fx: rate per entity or entity/peril, from the MCET or fixed; the currency is replaced in the file name only, not in the whole path.
- reformat: the NU `Mean` column is named `AggregatedSTECLoBs` (instead of `AggregatedLobs`); a single loss column with another name is no longer renamed.
- aggregation: any list of sub-perils, several groups per entity, sub-perils with or without pool file, currency per entity; catfile EVENTIDs are also shifted (can be disabled).
