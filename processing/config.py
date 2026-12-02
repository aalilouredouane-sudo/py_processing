"""Constantes du retraitement des catfiles."""

# Colonnes clés des catfiles (comparaison insensible à la casse)
YEAR_COL = "YEAR"
EVENT_COL = "EVENTID"

POOL_TAG = "pool_property"   # un fichier dont le nom contient ce tag est un pool file
CATFILE_EXT = ".csv"

# Nom de la colonne de perte quand le catfile ne contient qu'une seule LoB (reformat)
SINGLE_LOB_NAME = "AggregatedSTECLoBs"

# Fichier journal, complété à chaque lancement dans output_root
LOG_NAME = "processing_log.csv"

# Tolérance des contrôles (perte totale après / perte totale attendue)
REL_TOL = 1e-9
ABS_TOL = 1e-6

# ---------------------------------------------------------------- reformat_group
# Noms de colonnes clés rencontrés dans les fichiers Group MM -> nom cible (en minuscules)
KEY_ALIASES = {
    "year": YEAR_COL,
    "trial": YEAR_COL,
    "eventid": EVENT_COL,
    "event id": EVENT_COL,
    "event_id": EVENT_COL,
}

# Règles par péril Group MM :
#   rename : renommages supplémentaires (ancien nom -> nouveau nom)
#   drop   : colonnes descriptives à supprimer (toutes les autres colonnes sont des pertes par LoB)
# Pour ajouter un péril, il suffit d'ajouter une entrée ici.
REFORMAT_RULES = {
    "NU": {"rename": {}, "drop": ["SD"]},
    "LB": {"rename": {}, "drop": ["Model_ID", "origine", "CountryNaceCode",
                                  "Sectorial_Sector", "Serial_Sector", "Sectorial_Cover"]},
    "CB": {"rename": {}, "drop": []},
}

# ---------------------------------------------------------------- fx
MCET_SHEET = "FX rates"
MCET_HEADER_ROW = 7   # ligne (1 = première) de l'en-tête des devises, comme startRow = 7 en R

# ---------------------------------------------------------------- merge
# Devises reconnues dans les noms de fichiers (pour le nom du pool file fusionné)
CURRENCIES = ("EUR", "USD", "MXN", "GBP", "CHF", "JPY", "HKD", "SGD", "CAD", "AUD", "CNY", "BRL")

DEFAULT_POOL_NAME = "f2_MM_{entity}_{entity}_{target}_{target}_000000_{currency}_pool_property.csv"
