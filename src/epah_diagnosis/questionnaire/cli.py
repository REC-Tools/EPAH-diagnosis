"""``epah questionario modulo|modello|controlla|aggrega``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..local_data_folder_v0_5 import DEFAULT_DIR, RESERVED, _check_location, _resolve
from ..review_workflow_v0_4 import ROOT
from .aggregate import aggregate
from .check import check_file, format_report
from .kobo import read_notice, write_form
from .page import PAGE_NAME
from .schema import load_places, load_schema
from .template import TEMPLATE_NAME, write_template

SUBFOLDER = "questionario"


def _say(text: str) -> None:
    """Print without failing on Windows code pages (a column name may hold any character)."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(text.encode(encoding, "replace").decode(encoding))


def reserved_folder(data_dir: Path, *, root: Path = ROOT) -> Path:
    target = _resolve(data_dir, root)
    _check_location(target, root)
    return target / RESERVED / SUBFOLDER


def _only_export(folder: Path) -> Path:
    """The one CSV in riservato/questionario/, the empty template aside; never a guess between two."""
    found = sorted(p for p in folder.glob("*") if p.suffix.lower() == ".csv" and p.name != TEMPLATE_NAME)
    if not found:
        raise ValueError(f"Nessun CSV in {folder}: salvarci l'export di KoboToolbox e ripetere")
    if len(found) > 1:
        raise ValueError(f"Più di un CSV in {folder}: indicare quale usare dopo il comando ("
                         + ", ".join(p.name for p in found) + ")")
    return found[0]


def _input_file(file: Path | None, data_dir: Path, root: Path) -> Path:
    """Row-level exports must already live inside riservato/."""
    target = _resolve(data_dir, root)
    _check_location(target, root)
    if file is None:
        return _only_export(target / RESERVED / SUBFOLDER)
    path = (Path.cwd() / file).resolve()
    if not path.is_relative_to((target / RESERVED).resolve()):
        raise ValueError(f"Il file va tenuto in {target / RESERVED / SUBFOLDER} "
                         "(materiale riservato, GDPR): spostarlo lì e ripetere. "
                         "Non copiarlo altrove.")
    return path


def main(argv: list[str] | None = None, *, root: Path = ROOT) -> int:
    parser = argparse.ArgumentParser(prog="epah questionario",
                                     description="Questionario famiglie: modello, controllo e conteggi aggregati")
    actions = parser.add_subparsers(dest="action", required=True)
    form = actions.add_parser("modulo", help="Scrive il modulo Excel (XLSForm) da importare in KoboToolbox")
    form.add_argument("--prova", action="store_true", help="Modulo di prova, con l'avviso di usare risposte inventate")
    form.add_argument("--informativa", type=Path, metavar="FILE",
                      help="Testo dell'informativa del titolare (.txt o .md); obbligatorio senza --prova")
    model = actions.add_parser("modello", help="Scrive CSV vuoto e codebook in riservato/questionario/")
    check = actions.add_parser("controlla", help="Controlla un CSV esportato dal modulo (sola lettura)")
    agg = actions.add_parser("aggrega", help="Conteggio unico su tutta l'area, a raccolta chiusa, con le celle piccole nascoste")
    for sub in (form, model, check, agg):
        sub.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="Cartella dati (predefinita work/dati-reali)")
    for sub in (check, agg):
        sub.add_argument("file", type=Path, nargs="?",
                         help="CSV dentro riservato/; se manca, l'unico CSV in riservato/questionario/")
    agg.add_argument("--prova", action="store_true",
                     help="Solo per risposte inventate: conteggio di prova, che non blocca quello vero")
    agg.add_argument("--per-comune", action="store_true",
                     help="Conta ogni Comune da solo invece dell'area: serve solo con molte risposte per Comune")
    check.add_argument("--json", action="store_true", help="Esito in JSON (senza valori delle celle)")
    args = parser.parse_args(argv)
    try:
        if args.action == "modulo":
            notice = read_notice(args.informativa) if args.informativa else None
            schema = load_schema()
            path = write_form(reserved_folder(args.dir, root=root), schema, load_places(schema),
                              test=args.prova, notice=notice)
            print(f"Modulo pronto: {path}")
            print("In KoboToolbox (server UE): NEW, poi 'Upload an XLSForm'.")
            if notice is None:
                print("Al posto dell'informativa c'è uno spazio segnato: il testo si aggiunge con --informativa FILE.")
            if not args.prova:
                print("ATTENZIONE: non usarlo con le famiglie finché le domande non sono validate e il titolare "
                      "del trattamento non ha approvato l'informativa.")
            return 0
        if args.action == "modello":
            folder = reserved_folder(args.dir, root=root)
            written = write_template(folder)
            print(f"Modello e codebook pronti in {folder} (materiale riservato, non pubblicare):")
            print("\n".join(f"  {p.name}" for p in written))
            return 0
        path = _input_file(args.file, args.dir, root)
        if args.action == "controlla":
            result = check_file(path)
            if args.json:
                _say(json.dumps({k: v for k, v in result.items() if k != "records"},
                                ensure_ascii=False, indent=2))
            else:
                _say(format_report(result, path.name))
            return 0 if result["status"] == "OK" else 2
        done = aggregate(path, _resolve(args.dir, root), test=args.prova, area=not args.per_comune)
    except (ValueError, OSError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    m = done["manifest"]
    print("CONTEGGI DESCRITTIVI, NON STIME DI PREVALENZA - BOZZA TECNICA, NON PUBBLICARE")
    print(f"File letto: {path.name}")
    if m["test_data"]:
        print("PROVA: risposte inventate, questi numeri non descrivono il territorio.")
    print(f"Risposte ricevute: {done['received']} (numero da non diffondere); contate nelle tabelle: "
          f"{m['n_responses']}; Comuni con campione insufficiente: {len(m['insufficient_municipalities'])}")
    print(f"Scritto in {done['folder']} (nessun dato riga per riga fuori da riservato/)")
    print(f"Da aprire nel browser: {PAGE_NAME}")
    return 0
