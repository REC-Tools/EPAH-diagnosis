"""Covenant of Mayors status per Comune, collected by hand from the public signatory pages.

Reader: the expert and Enercade, who need a first, documented answer to the EPAH
Handbook 1 policy indicators (table 5, "Policy and regulatory framework"):
"Existence of energy poverty strategy / specific measures related to energy
poverty". The EPAH indicators come from the Covenant of Mayors, whose public
list (https://eu-mayors.ec.europa.eu/en/signatories) has no verified CSV
export: the maintainer reads each signatory page and fills a template, one row
per Comune. A Comune may adhere through a group (Unione, Comunità montana).

Three actions, no network access:
- ``modello``: writes the empty template for the 27 Comuni (never overwrites);
- ``controlla FILE``: lists problems row by row (codes, allowed values, ISO
  dates, source URL and check date for signatories, no detail without a
  confirmed signatory);
- ``FILE``: writes the preview with ``fonti_output_v0_5.write_preview``.

Output is a technical candidate preview: declared commitments as published by
the signatory, not a check on the ground, never a score or a ranking.
"""
from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass, field
from datetime import date
import io
from pathlib import Path
import re
import unicodedata

from . import fonti_output_v0_5 as out
from .review_workflow_v0_4 import ROOT

HELP = "Patto dei Sindaci: firmatari, PAESC e misure povertà energetica (raccolta guidata)"
PREFIX = "patto-sindaci"
TABLE = "patto_sindaci_per_comune.csv"
TEMPLATE_NAME = "patto_sindaci_27_comuni.csv"
DEFAULT_DIR = ROOT / "work" / "dati-reali" / "patto-sindaci"
LIST_URL = "https://eu-mayors.ec.europa.eu/en/signatories"
SIGNATORY_URL = "https://eu-mayors.ec.europa.eu/en/signatory/{id}"
GUIDELINES_URL = ("https://eu-mayors.ec.europa.eu/sites/default/files/2025-01/"
                  "Covenant-reporting-guidelines-energy%20poverty-2025-EN.pdf")
SOURCE = "Patto dei Sindaci (Covenant of Mayors), schede pubbliche dei firmatari - raccolta manuale"
FIRST_YEAR = 2008  # the Covenant of Mayors was launched in 2008
MAX_DESCRIPTION = 300

COLUMNS = ["codice_istat", "comune", "firmatario", "aderisce_tramite", "id_scheda_firmatario",
           "anno_adesione", "impegno", "data_piano_azione", "data_ultimo_monitoraggio",
           "misure_poverta_energetica", "descrizione_misure", "url_fonte", "data_verifica", "note"]
REQUIRED = [name for name in COLUMNS if name not in ("anno_adesione", "note")]
SIGNATORY = {"si", "no", "da_verificare"}
MEASURES = {"si", "no", "non_indicato"}
COMMITMENTS = {"2020", "2030", "2050"}
DETAIL_COLUMNS = ("aderisce_tramite", "id_scheda_firmatario", "anno_adesione", "impegno",
                  "data_piano_azione", "data_ultimo_monitoraggio", "descrizione_misure")
_PLACEHOLDER = re.compile(r"^(\?+|x+|-+|\.+|todo|tbd|n\.?\s*d\.?|n/?a|boh|da fare|vedi sopra|idem|0000-00-00)$", re.I)
_DMY = re.compile(r"^\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4}$")

ITEMS = [
    {"id": "PS01", "label": "Firmatario del Patto dei Sindaci",
     "note": ("Descrive l'adesione al Patto dei Sindaci come risulta dalla scheda pubblica del firmatario. "
              "Approssima solo in parte l'indicatore EPAH 'Existence of energy poverty strategy' "
              "(Handbook 1, tabella 5): aderire non equivale ad avere una strategia contro la povertà "
              "energetica. Livello: Comune, oppure l'aggregazione (Unione, Comunità montana) tramite cui aderisce. "
              "Raccolta manuale, non verificata da un secondo revisore.")},
    {"id": "PS02", "label": "Piano d'azione (PAESC/PAES) consegnato",
     "note": ("Descrive la data del piano d'azione indicata nella scheda pubblica (PAES per l'impegno 2020, "
              "PAESC per 2030/2050). La presenza di un piano non dice se contenga misure contro la povertà "
              "energetica né se sia attuato. 'Non risulta' significa che la scheda non lo mostra alla data di verifica.")},
    {"id": "PS03", "label": "Misure contro la povertà energetica dichiarate",
     "note": ("Approssima l'indicatore EPAH 'specific measures related to energy poverty' con quanto il firmatario "
              "dichiara nella scheda pubblica (azioni etichettate 'Energy Poverty', linee guida di rendicontazione "
              "2025, in gran parte facoltative). Non è una verifica sul territorio né una valutazione di efficacia. "
              "'Non indicato' non vuol dire 'No'.")},
]


@dataclass
class Check:
    rows: list[dict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    columns: list[str] = field(default_factory=list)


def _norm(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    return plain.strip().lower().replace(" ", "_")


def write_template(folder: Path = DEFAULT_DIR, municipalities: dict[str, str] | None = None) -> Path:
    """Write the empty template; refuse to overwrite an existing file."""
    municipalities = municipalities or out.registry()
    target = folder / TEMPLATE_NAME
    if target.exists():
        raise FileExistsError(f"{target} esiste già: non lo sovrascrivo. Modificarlo, oppure rinominarlo "
                              "a mano se si vuole un modello nuovo.")
    folder.mkdir(parents=True, exist_ok=True)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=COLUMNS, lineterminator="\n")
    writer.writeheader()
    for code, name in sorted(municipalities.items()):
        writer.writerow({"codice_istat": code, "comune": name, "firmatario": "da_verificare"})
    with target.open("x", encoding="utf-8-sig", newline="") as stream:  # "x": never overwrite
        stream.write(buffer.getvalue())
    return target


def _read(path: Path) -> tuple[list[str], list[dict]]:
    text = path.read_text(encoding="utf-8-sig")
    first = text.splitlines()[0] if text.strip() else ""
    delimiter = ";" if first.count(";") > first.count(",") else ","  # Excel in italiano salva con ";"
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    columns = [(name or "").strip() for name in (reader.fieldnames or [])]
    rows = [{(k or "").strip(): (v or "").strip() if isinstance(v, str) else "" for k, v in row.items()}
            for row in reader]
    return columns, rows


def _date(value: str, today: date) -> tuple[date | None, str]:
    if _DMY.match(value):
        return None, f"'{value}' sembra GG/MM/AAAA (forse cambiata da Excel): scrivere AAAA-MM-GG"
    try:
        parsed = date.fromisoformat(value) if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value) else None
    except ValueError:
        parsed = None
    if parsed is None:
        return None, f"'{value}' non è una data AAAA-MM-GG valida"
    if parsed > today:
        return None, f"'{value}' è nel futuro"
    if parsed.year < FIRST_YEAR:
        return None, f"'{value}' è prima del {FIRST_YEAR}, anno di avvio del Patto dei Sindaci"
    return parsed, ""


def check(path: Path, municipalities: dict[str, str] | None = None, today: date | None = None) -> Check:
    """Validate the filled template. Errors block the preview; warnings do not."""
    municipalities = municipalities or out.registry()
    today = today or date.today()
    result = Check()
    columns, rows = _read(path)
    result.columns = columns
    missing = [name for name in REQUIRED if name not in columns]
    if missing:
        result.errors.append(f"Colonne mancanti: {', '.join(missing)}. Colonne trovate: "
                             f"{', '.join(columns) or '(nessuna)'}")
        return result
    unknown = [name for name in columns if name not in COLUMNS]
    if unknown:
        result.warnings.append(f"Colonne non previste, ignorate: {', '.join(unknown)}")
    seen: dict[str, int] = {}
    for index, row in enumerate(rows):
        line = index + 2  # header is line 1, as in the editor
        raw_code = row.get("codice_istat", "")
        code = raw_code.zfill(6) if raw_code.isdigit() and len(raw_code) <= 6 else raw_code
        where = f"Riga {line} ({' '.join(part for part in (code, row.get('comune', '')) if part) or 'vuota'})"

        def err(message: str) -> None:
            result.errors.append(f"{where}: {message}")

        def warn(message: str) -> None:
            result.warnings.append(f"{where}: {message}")

        if code not in municipalities:
            err(f"codice ISTAT '{raw_code}' non è tra i 27 Comuni")
            continue
        if code != raw_code:
            warn(f"codice '{raw_code}' letto come '{code}' (zeri iniziali persi, forse da Excel)")
        if code in seen:
            err(f"codice ripetuto, già alla riga {seen[code]}")
            continue
        seen[code] = line
        if _norm(row.get("comune", "")) != _norm(municipalities[code]):
            warn(f"nome '{row.get('comune', '')}' diverso dal registro ('{municipalities[code]}')")
        for name in COLUMNS[2:]:
            if _PLACEHOLDER.match(row.get(name, "")):
                err(f"{name}='{row[name]}' è un segnaposto: lasciare vuoto se il dato non c'è")
        status = _norm(row.get("firmatario", "")).replace("si'", "si")
        measures = _norm(row.get("misure_poverta_energetica", ""))
        if status not in SIGNATORY:
            err(f"firmatario='{row.get('firmatario', '')}': ammessi si, no, da_verificare")
            continue
        if measures and measures not in MEASURES:
            err(f"misure_poverta_energetica='{row['misure_poverta_energetica']}': ammessi si, no, non_indicato")
        dates = {}
        for name in ("data_piano_azione", "data_ultimo_monitoraggio", "data_verifica"):
            if row.get(name):
                dates[name], problem = _date(row[name], today)
                if problem:
                    err(f"{name}: {problem}")
        if status != "si":
            filled = [name for name in DETAIL_COLUMNS if row.get(name)]
            if filled:
                err(f"firmatario={status} ma compilati {', '.join(filled)}: i dettagli valgono solo per "
                    "firmatario=si (nessun valore non verificato)")
            if measures not in ("", "non_indicato"):
                err(f"firmatario={status}: misure_poverta_energetica deve restare vuoto o non_indicato")
            if status == "no" and not (row.get("url_fonte") and row.get("data_verifica")):
                warn("firmatario=no senza url_fonte o data_verifica: indicare dove e quando si è controllato")
        else:
            for name in ("url_fonte", "data_verifica"):
                if not row.get(name):
                    err(f"{name} obbligatorio quando firmatario=si")
            if not measures:
                err("misure_poverta_energetica obbligatorio quando firmatario=si (si, no, non_indicato)")
            if not row.get("id_scheda_firmatario"):
                warn("id_scheda_firmatario vuoto: indicare il numero in fondo all'indirizzo della scheda")
            commitments = [part.strip() for part in row.get("impegno", "").split(";") if part.strip()]
            bad = [part for part in commitments if part not in COMMITMENTS]
            if bad:
                err(f"impegno='{row['impegno']}': ammessi 2020, 2030, 2050 (più valori separati da ';')")
            year = row.get("anno_adesione", "")
            if year and not (year.isdigit() and FIRST_YEAR <= int(year) <= today.year):
                err(f"anno_adesione='{year}': anno AAAA tra {FIRST_YEAR} e {today.year}")
            plan, monitor = dates.get("data_piano_azione"), dates.get("data_ultimo_monitoraggio")
            if plan and monitor and monitor < plan:
                warn("data_ultimo_monitoraggio precedente a data_piano_azione: ricontrollare la scheda")
        if row.get("id_scheda_firmatario") and not row["id_scheda_firmatario"].isdigit():
            err(f"id_scheda_firmatario='{row['id_scheda_firmatario']}': solo cifre (es. 12587)")
        url = row.get("url_fonte", "")
        if url and not re.match(r"^https?://\S+$", url):
            err(f"url_fonte='{url}' non è un indirizzo http(s)")
        linked = re.search(r"/signatory/(\d+)", url)
        if linked and row.get("id_scheda_firmatario") and linked.group(1) != row["id_scheda_firmatario"]:
            err(f"url_fonte punta alla scheda {linked.group(1)}, id_scheda_firmatario è "
                f"{row['id_scheda_firmatario']}")
        description = row.get("descrizione_misure", "")
        if measures == "si" and not description:
            err("misure_poverta_energetica=si senza descrizione_misure (breve, dalla scheda)")
        if description and measures != "si":
            err("descrizione_misure compilata ma misure_poverta_energetica non è si")
        if len(description) > MAX_DESCRIPTION:
            err(f"descrizione_misure di {len(description)} caratteri: massimo {MAX_DESCRIPTION}")
        result.rows.append({**{name: row.get(name, "") for name in COLUMNS}, "codice_istat": code,
                            "firmatario": status, "misure_poverta_energetica": measures})
    absent = sorted(set(municipalities) - set(seen))
    if absent:
        result.errors.append(f"Attese 27 righe, una per Comune: mancano {', '.join(absent)}")
    elif len(rows) != len(municipalities):
        result.errors.append(f"Attese {len(municipalities)} righe, trovate {len(rows)}")
    return result


def _counts(rows: list[dict]) -> dict[str, int]:
    counts = {name: 0 for name in sorted(SIGNATORY)}
    for row in rows:
        counts[row["firmatario"]] += 1
    return counts


def _plan_kind(commitments: str) -> str:
    years = [part.strip() for part in commitments.split(";") if part.strip()]
    if not years:
        return "piano d'azione"
    return "PAES" if years == ["2020"] else ("PAESC" if "2020" not in years else "PAES e PAESC")


def _values(row: dict) -> dict[str, dict]:
    status, checked = row["firmatario"], row["data_verifica"]
    year = checked[:4]
    when = f"verificato il {checked}" if checked else "data di verifica non indicata"
    if status == "da_verificare":
        note = "Non ancora verificato sulla scheda pubblica: dato mancante, non vale 'No'."
        return {entry["id"]: out.item("Da verificare", "", "", note, True) for entry in ITEMS}
    if status == "no":
        source = f"Non risulta tra i firmatari ({when})."
        return {"PS01": out.item("No", source, year, "", not checked),
                "PS02": out.item("non risulta", "Non firmatario: nessun piano nella fonte.", year),
                "PS03": out.item("Non indicato", "Non firmatario: nessuna dichiarazione nella fonte.", year,
                                 "", True)}
    group = row["aderisce_tramite"]
    detail = [f"impegno {row['impegno'].replace(';', ', ')}" if row["impegno"] else "impegno non indicato"]
    if row["anno_adesione"]:
        detail.append(f"aderente dal {row['anno_adesione']}")
    if group:
        detail.append(f"tramite {group}")
    if row["id_scheda_firmatario"]:
        detail.append(f"scheda n. {row['id_scheda_firmatario']}")
    detail.append(when)
    group_note = (f"Adesione tramite aggregazione ({group}): impegni e piano possono riferirsi all'insieme "
                  "dei Comuni, non al solo Comune." if group else "")
    plan = row["data_piano_azione"]
    monitor = row["data_ultimo_monitoraggio"]
    plan_detail = f"{_plan_kind(row['impegno'])}; ultimo monitoraggio: {monitor or 'non indicato'}"
    measures = row["misure_poverta_energetica"]
    label = {"si": "Sì", "no": "No", "non_indicato": "Non indicato"}[measures]
    return {"PS01": out.item("Sì", "; ".join(detail), year, group_note, bool(group)),
            "PS02": out.item(plan or "non risulta", plan_detail, plan[:4] if plan else year, group_note,
                             not plan),
            "PS03": out.item(label, row["descrizione_misure"], year, group_note, measures == "non_indicato")}


def build(path: Path, out_dir: Path, municipalities: dict[str, str] | None = None,
          today: date | None = None) -> dict:
    municipalities = municipalities or out.registry()
    result = check(path, municipalities, today)
    if result.errors:
        raise ValueError(f"{len(result.errors)} problemi nel file: lanciare "
                         f"'epah fonti patto-sindaci controlla {path}'")
    counts = _counts(result.rows)
    if counts["si"] + counts["no"] == 0:
        raise ValueError("Nessun Comune verificato (tutti da_verificare): compilare prima il file")
    values = {row["codice_istat"]: _values(row) for row in result.rows}
    extra = {row["codice_istat"]: {"firmatario": row["firmatario"], "id_scheda_firmatario": row["id_scheda_firmatario"],
                                   "aderisce_tramite": row["aderisce_tramite"], "url_fonte": row["url_fonte"],
                                   "data_verifica": row["data_verifica"]} for row in result.rows}
    checks = sorted(row["data_verifica"] for row in result.rows if row["data_verifica"])
    manifest = {
        "schema_version": "0.5-patto-sindaci-1",
        "origin": "file_locale",
        "collection": "raccolta manuale dalle schede pubbliche dei firmatari (nessuna esportazione verificata)",
        "source_urls": [LIST_URL, GUIDELINES_URL],
        "input_file": path.name,
        "verified_rows": f"{counts['si'] + counts['no']}/{len(municipalities)}",
        "signatory_counts": counts,
        "check_dates": {"first": checks[0], "last": checks[-1]} if checks else {},
        "warnings": result.warnings,
        "epah_indicators": ["Existence of energy poverty strategy / specific measures related to energy poverty "
                            "(EPAH Handbook 1, tabella 5, Policy and regulatory framework)"],
    }
    return out.write_preview(out_dir, prefix=PREFIX, table=TABLE, source=SOURCE,
                             year=checks[-1][:4] if checks else "", items=ITEMS, values=values,
                             municipalities=municipalities, extra_columns=extra, manifest=manifest,
                             raw_files={"patto_sindaci_compilato.csv": path.read_bytes()})


def _print_check(result: Check) -> None:
    for line in result.errors:
        print(f"ERRORE  {line}")
    for line in result.warnings:
        print(f"AVVISO  {line}")
    if result.rows:
        counts = _counts(result.rows)
        print(f"Righe lette: {len(result.rows)}; firmatario si {counts['si']}, no {counts['no']}, "
              f"da_verificare {counts['da_verificare']}")
    print(f"{len(result.errors)} errori, {len(result.warnings)} avvisi")


def main(argv: list[str] | None = None) -> int:
    argv = list(argv or [])
    usage = ("epah fonti patto-sindaci modello [--dir CARTELLA]\n"
             "       epah fonti patto-sindaci controlla FILE\n"
             "       epah fonti patto-sindaci FILE [--out-dir CARTELLA]")
    parser = argparse.ArgumentParser(prog="epah fonti patto-sindaci", usage=usage,
                                     description=__doc__.splitlines()[0])
    action = argv[0] if argv and argv[0] in ("modello", "controlla") else "anteprima"
    if action == "modello":
        parser.add_argument("--dir", type=Path, default=DEFAULT_DIR,
                            help="Cartella del modello (predefinita work/dati-reali/patto-sindaci)")
        argv = argv[1:]
    else:
        parser.add_argument("file", type=Path, help="CSV compilato a partire dal modello")
        if action == "controlla":
            argv = argv[1:]
        else:
            parser.add_argument("--out-dir", type=Path, help="Cartella nuova; predefinita work/fonti/patto-sindaci-<data>")
    args = parser.parse_args(argv)
    try:
        if action == "modello":
            target = write_template(args.dir)
            print(f"Modello creato: {target}")
            print("Per ogni Comune: cercarlo su " + LIST_URL + " (filtro Paese: Italy), aprire la scheda "
                  "/en/signatory/<numero> e compilare la riga; lasciare da_verificare finché non è controllato.")
            print(f"Poi: epah fonti patto-sindaci controlla {target}")
            return 0
        if not args.file.is_file():
            raise FileNotFoundError(f"File non trovato: {args.file}")
        if action == "controlla":
            result = check(args.file)
            _print_check(result)
            if result.errors:
                print(f"BLOCKED: {len(result.errors)} errori da correggere nel file", flush=True)
                return 2
            if _counts(result.rows)["da_verificare"] == len(result.rows):
                print("Nessun errore, ma nessun Comune è ancora verificato: compilare le righe.")
            else:
                print(f"Nessun errore: si può creare l'anteprima con 'epah fonti patto-sindaci {args.file}'")
            return 0
        out_dir = args.out_dir or out.default_out_dir(PREFIX)
        manifest = build(args.file, out_dir)
        print(f"BOZZA TECNICA - NON PUBBLICARE: {out_dir}")
        print(f"Comuni verificati {manifest['verified_rows']} "
              f"(si {manifest['signatory_counts']['si']}, no {manifest['signatory_counts']['no']}); "
              "i Comuni da_verificare restano dato mancante. Nessun punteggio, nessuna classifica.")
        for line in manifest["warnings"]:
            print(f"AVVISO  {line}")
    except (ValueError, OSError, csv.Error, UnicodeDecodeError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    return 0
