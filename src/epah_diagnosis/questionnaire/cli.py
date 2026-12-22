"""``epah questionario modulo|modello|controlla|aggrega``."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ..local_data_folder_v0_5 import DEFAULT_DIR, RESERVED, _check_location, _resolve
from ..review_workflow_v0_4 import ROOT
from .aggregate import MUNICIPALITY_MIN, aggregate
from .check import check_file, format_report
from .kobo import write_form
from .schema import load_municipalities, load_schema
from .template import write_template

SUBFOLDER = "questionario"


def _say(text: str) -> None:
    """Print without failing on Windows code pages (a column name may hold any character)."""
    encoding = getattr(sys.stdout, "encoding", None) or "utf-8"
    print(text.encode(encoding, "replace").decode(encoding))


def reserved_folder(data_dir: Path, *, root: Path = ROOT) -> Path:
    target = _resolve(data_dir, root)
    _check_location(target, root)
    return target / RESERVED / SUBFOLDER


def _input_file(file: Path, data_dir: Path, root: Path) -> Path:
    """Row-level exports must already live inside riservato/."""
    target = _resolve(data_dir, root)
    _check_location(target, root)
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
    model = actions.add_parser("modello", help="Scrive CSV vuoto e codebook in riservato/questionario/")
    check = actions.add_parser("controlla", help="Controlla un CSV esportato dal modulo (sola lettura)")
    agg = actions.add_parser("aggrega", help="Conteggi per Comune con soppressione delle celle piccole")
    for sub in (form, model, check, agg):
        sub.add_argument("--dir", type=Path, default=DEFAULT_DIR, help="Cartella dati (predefinita work/dati-reali)")
    for sub in (check, agg):
        sub.add_argument("file", type=Path, help="CSV dentro riservato/")
    check.add_argument("--json", action="store_true", help="Esito in JSON (senza valori delle celle)")
    args = parser.parse_args(argv)
    try:
        if args.action == "modulo":
            path = write_form(reserved_folder(args.dir, root=root), load_schema(), load_municipalities(),
                              test=args.prova)
            print(f"Modulo pronto: {path}")
            print("In KoboToolbox (server UE): NEW, poi 'Upload an XLSForm'.")
            if not args.prova:
                print("ATTENZIONE: non usarlo con le famiglie finché i testi non sono validati e il titolare "
                      "del trattamento non ha fornito l'informativa, da mostrare prima del consenso.")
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
        print("Controllo in corso: può richiedere un minuto.", flush=True)
        done = aggregate(path, _resolve(args.dir, root))
    except (ValueError, OSError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    s = done["summary"]
    print("CONTEGGI DESCRITTIVI, NON STIME DI PREVALENZA - BOZZA TECNICA, NON PUBBLICARE")
    print(f"Risposte nel file: {s['responses']} (numero da non diffondere); già nei conteggi: "
          f"{done['manifest']['n_responses']}")
    print(f"Comuni aggiornati: {s['updated']}; invariati: {s['unchanged']}; "
          f"sotto {MUNICIPALITY_MIN} risposte: {s['below']}")
    if s["excluded"]:
        print(f"Righe escluse perché non approvate o in sospeso in KoboToolbox: {s['excluded']}")
    if s["waiting"]:
        print("Tabella precedente ripetuta, perché la differenza rivelerebbe troppo. Si riprova con le "
              f"prossime risposte: {', '.join(s['waiting'])}")
    if s["withdrawn"]:
        print("Tabella precedente ripetuta, perché alcune risposte già contate sono state ritirate, "
              f"modificate o non approvate: {', '.join(s['withdrawn'])}")
    print("Questo riepilogo resta sul PC: non inoltrarlo.")
    print(f"Scritto in {done['folder']} (nessun dato riga per riga fuori da riservato/)")
    return 0
