"""Constants shared by the processings."""

# A file whose name contains this tag is a pool file (columns year, eventid, loss)
POOL_TAG = "pool_property"

# Number format of the written csv files (15 significant digits, like R's fwrite)
FLOAT_FORMAT = "%.15g"

# ---------------------------------------------------------------- reformat
# A catfile whose only loss column is named SINGLE_LOB_SOURCE (NU: Mean) has it renamed SINGLE_LOB_NAME.
# Any other single loss column (a real LoB name) is kept as is.
SINGLE_LOB_SOURCE = "Mean"
SINGLE_LOB_NAME = "AggregatedSTECLoBs"

# Columns to rename and to drop for each Group MM peril (as in the R scripts).
# Column names must match the input files exactly (case-sensitive).
# Every other column is kept as a loss column (one per LoB). To add a peril, add an entry here.
RULES = {
    "NU": {"rename": {"Trial": "YEAR", "EventID": "EVENTID"},
           "drop": ["SD"]},
    "LB": {"rename": {"Year": "YEAR", "Event ID": "EVENTID"},
           "drop": ["Model_ID", "origine", "CountryNaceCode",
                    "Sectorial_Sector", "Serial_Sector", "Sectorial_Cover"]},
    "CB": {"rename": {"Year": "YEAR", "Event ID": "EVENTID"},
           "drop": []},
}

# ---------------------------------------------------------------- fx
MCET_SHEET = "FX rates"
MCET_HEADER_ROW = 7   # row (1 = first) of the currency header, like startRow = 7 in R

# ---------------------------------------------------------------- aggregation
DEFAULT_EVENTID_OFFSET = 100000000
POOL_NAME = "f2_MM_{entity}_{entity}_{target}_{target}_000000_{currency}_pool_property.csv"
