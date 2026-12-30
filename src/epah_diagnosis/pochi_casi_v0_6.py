"""One "pochi casi" rule for every atlas value with a known number of cases (v0.6.1).

Reader: whoever adds an indicator or reads a caution in the outputs. A share
resting on few residents, families, taxpayers, dwellings or certificates jumps
by whole points with one case more or less. Below the threshold the value keeps
its place and gets a note plus ``flag``; the sheets, the Dashboard, the
observation CSV and the Signals page already show both. The value, its
denominator and the signals never change: this is a caution, not a filter.

The rule is applied while the atlas is assembled, never inside the previews of
`work/fonti/`: their tables stay identical to the ones examined at approval
(SHA-256 fingerprint), so no decision has to be registered again.
"""
from __future__ import annotations

import csv
import io
import math
from pathlib import Path
import re
import zipfile

ROOT = Path(__file__).resolve().parents[2]
THRESHOLD = 100       # residents, families, taxpayers, pensioners, dwellings, buildings, certificates
THRESHOLD_PLANTS = 20  # heating plant groups ("gruppi termici")
SENTENCE = re.compile(r"[^.:]*\bmeno di \d+[^.]*", re.IGNORECASE)

# Open-source indicators: column of the preview with the number of cases, what they are, threshold.
OPEN_COUNTS = {
    "APE_A": ("ape_validi", "certificati APE validi", THRESHOLD),
    "CIT01": ("comb_gruppi_totali", "gruppi termici", THRESHOLD_PLANTS),
    "CIT02": ("comb_gruppi_totali", "gruppi termici", THRESHOLD_PLANTS),
    "CIT03": ("eta_gruppi_con_classe", "gruppi termici", THRESHOLD_PLANTS),
    "H27": ("popolazione", "residenti", THRESHOLD),
    "H32_1": ("famiglie_totali", "famiglie", THRESHOLD),
    "reddito_medio": ("contribuenti", "contribuenti", THRESHOLD),
    "quota_reddito_pensione": ("contribuenti", "contribuenti", THRESHOLD),
    "pensione_media": ("pensione_frequenza", "pensionati", THRESHOLD),
    "quota_80_piu": ("popolazione_totale", "residenti", THRESHOLD),
    "quota_affitto": ("famiglie_totali", "famiglie", THRESHOLD),
    "fuori_centro": ("residenti_totali", "residenti", THRESHOLD),
    "pm10_legna_famiglia": ("famiglie_totali", "famiglie", THRESHOLD),
    "famiglie_monogenitore": ("famiglie_totali", "famiglie", THRESHOLD),
    "abitazioni_edificio_singolo": ("abitazioni_occupate", "abitazioni", THRESHOLD),
    "lavoro_fuori_comune": ("pendolari_lavoro", "persone", THRESHOLD),
    "ape_senza_riscaldamento": ("ape_residenziali_validi", "certificati APE validi", THRESHOLD),
    "ape_solare": ("ape_residenziali_validi", "certificati APE validi", THRESHOLD),
    "reddito_lavoro_dipendente": ("lavoratori_dipendenti", "lavoratori dipendenti", THRESHOLD),
    "famiglie_soli_stranieri": ("famiglie_totali", "famiglie", THRESHOLD),
}
# Core v0.4 indicators: what the cases are (the counts come from `core_counts`, the
# candidate previews or the denominator that the atlas already carries).
CORE_UNITS = {
    "population_65_plus": "residenti",
    "income_vulnerability": "contribuenti",
    "old_building_stock": "edifici residenziali",
    "H46": "persone nella forza lavoro",
    "H47": "residenti",
    "H50": "residenti tra 25 e 64 anni",
    "H05": "certificati APE validi",
    "ADD-HOUSING-01": "abitazioni",
}
# Not a share or a mean of counted cases, or the source hides the counts: nothing to count.
NO_CASES = {
    "heating_degree_days": "valore normativo del Comune",
    "mean_altitude": "misura del territorio",
    "dea_accessibility": "tempo di viaggio",
    "upper_secondary_accessibility": "tempo di viaggio",
    "rail_accessibility": "tempo di viaggio",
    "snai_classification": "classe del Comune",
    "H03": "misura climatica",
    "H04": "misura climatica",
    "ondate_calore": "proiezione climatica",
    "ATA": "presenza in un elenco",
    "ADA": "classe del Comune",
    "degurba": "classe del Comune",
    "H28": "corse di un giorno tipo",
    "H12": "presenza del servizio",
    "auto_sotto_euro4": "quota senza conteggi nella fonte",
    "occupati_20_64": "tasso senza conteggi nella fonte",
    "stress_caldo": "stima climatica",
    "stress_freddo": "stima climatica",
    "copertura_fibra": "quota di celle della mappa, senza conteggi nella fonte",
}
_CANDIDATES = {
    "H46": ("unemployment_15_plus_preview.csv", "labour_force_15_plus"),
    "H50": ("low_education_25_64_preview.csv", "residents_25_64_total"),
    "H47": ("h47_preview/population_0_11_preview.csv", "population_total"),
}
_RESIDENTS = re.compile(r"residenti totali: (\d+)")


def number(text: object) -> float | None:
    """A count, or None when it is absent or unusable (unknown is not "few")."""
    try:
        value = float(str(text).strip())
    except ValueError:
        return None
    return value if math.isfinite(value) and value > 0 else None


def mark(observation: dict, count: float | None, unit: str, threshold: int = THRESHOLD) -> bool:
    """Add the caution to one atlas value resting on fewer than ``threshold`` cases.

    A source that already says "meno di N" keeps its sentence, with the common
    threshold in place of its own. Returns True when the value is marked.
    """
    if count is None or count >= threshold:
        return False
    note = str(observation.get("note") or "").strip()
    if SENTENCE.search(note):
        note = re.sub(r"(\bmeno di )\d+", rf"\g<1>{threshold}", note, flags=re.IGNORECASE)
    else:
        # H46 counts are ISTAT estimates with decimals.
        shown = str(int(count)) if count == int(count) else f"circa {int(count)}"
        note = f"Meno di {threshold} {unit} ({shown}): valore poco stabile. {note}".strip()
    observation.update(note=note, flag=True)
    return True


def _rows(data: bytes) -> list[dict[str, str]]:
    return list(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))


def core_counts(root: Path = ROOT) -> dict[str, dict[str, tuple[float | None, float | None]]]:
    """{indicator: {code: (cases, share in the same file)}} from the versioned files in data/."""
    result: dict[str, dict] = {}
    for iid, name, cases, share in (
            ("income_vulnerability", "income_vulnerability_2024.csv", "taxpayers_total", "share_income_le_15000_pct"),
            ("old_building_stock", "building_stock_2011.csv", "residential_buildings_total", "share_pre_1981_pct")):
        result[iid] = {row["municipality_code"]: (number(row[cases]), float(row[share]))
                       for row in _rows((root / "data/indicators" / name).read_bytes())}
    codes = {row["municipality"]: row["istat_code"] for row in _rows((root / "data/municipalities.csv").read_bytes())}
    with (root / "data/verification_matrix.csv").open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream)
        next(reader)
        result["population_65_plus"] = {
            codes[row[0]]: (number(found.group(1)), float(row[10])) for row in reader
            if row[1] == "population_65_plus" and (found := _RESIDENTS.search(row[-1]))}
    return result


def candidate_counts(kind: str, location: Path) -> dict[str, float | None]:
    """{code: cases} of an H46/H47/H50 preview already verified by the v0.3 loader."""
    member, column = _CANDIDATES[kind]
    if kind == "H47":
        with zipfile.ZipFile(location) as archive:
            data = archive.read(member)
    else:
        data = (location / member).read_bytes()
    return {row["municipality_code"].strip(): number(row[column]) for row in _rows(data)}


def apply_core(municipalities: list[dict], candidates: dict[str, Path | None],
               counts: dict | None = None) -> None:
    """Mark the core values of the atlas in place.

    A count from data/ is used only where its share equals the atlas value: a
    different release would otherwise lend its denominator to another number.
    """
    counts = core_counts() if counts is None else counts
    previews = {kind: candidate_counts(kind, path) for kind, path in candidates.items() if path is not None}
    for town in municipalities:
        code = town["code"]
        for iid, unit in CORE_UNITS.items():
            observation = town["values"].get(iid)
            if observation is None:
                continue
            if iid in counts:
                cases, share = counts[iid].get(code, (None, None))
                if share is None or abs(share - observation["value"]) > 0.011:
                    continue
            elif iid in _CANDIDATES:
                cases = previews.get(iid, {}).get(code)
            else:
                cases = number(observation.get("denominator"))
            mark(observation, cases, unit)
