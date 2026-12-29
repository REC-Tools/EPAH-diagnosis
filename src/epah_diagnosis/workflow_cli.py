"""Single guarded entry point for EPAH diagnosis source-check and release tasks.

This is intentionally an orchestration layer over existing reviewed scripts.
It never changes approval state, canonical files, or individual builder gates.
Territorial workflows require a source checkout; the synthetic example is package-only.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from . import __version__

ROOT = Path(__file__).resolve().parents[2]


def _call(*args: str) -> int:
    """Run one existing Python entry point; no shell, inherited stdio."""
    return subprocess.run([sys.executable, *args], cwd=ROOT, check=False).returncode


def _script(name: str, *args: str) -> int:
    """Refuse to run when installed outside the expected source checkout."""
    path = ROOT / "scripts" / name
    if not path.is_file():
        print(
            f"ERROR: Missing {path}. Use an editable checkout of the repository.",
            file=sys.stderr,
        )
        return 2
    return _call(str(path), *args)


_DAILY = ("aggiorna", "dati", "questionario", "fonti", "decisioni", "outputs", "dashboard", "report", "sito", "runs", "examples")
_CHECKS = ("status", "sources", "data", "local", "methodology", "pipeline", "replay", "cit")
_HISTORICAL = ("build", "sheets", "analysis", "review-pack", "audit")
_HELP_EPILOG = """uso quotidiano con i dati reali:
  epah aggiorna [--con-fonti]           tutto in un comando: inventario, run, dashboard, site/
  epah dati init                       crea work/dati-reali/ (una volta)
  epah dati inventario                 fonti presenti, lacune e problemi
  epah questionario modulo --prova     modulo da importare in KoboToolbox ('modello': CSV vuoto e codebook)
  epah questionario controlla FILE     controlla l'esportazione del modulo; poi 'aggrega FILE'
  epah fonti istat-famiglie            famiglie per numero di componenti (ISTAT, online)
  epah fonti gas                       rete e consumo gas per Comune (Regione Piemonte, online)
  epah fonti ape-fg --installa         H05: APE residenziali F/G nella cartella dati (online)
  epah fonti abitazioni --installa     abitazioni non occupate da residenti (ISTAT 2023, online)
  epah fonti residenti-0-11 --installa   H47: residenti 0-11 anni, ZIP di revisione per l'atlante (ISTAT POSAS, online)
  epah fonti fermate                   fermate autobus per Comune (Regione Piemonte, online)
  epah fonti fermate-1km               residenti entro 1 km da una fermata (sezioni ISTAT 2021, online)
  epah fonti clima --maschera FILE --installa   H03/H04: gradi-giorno da griglie ARPA NWIOI (online)
  epah fonti frequenza-bus             H28 candidata: corse bus in un giorno feriale per Comune (GTFS, online)
  epah decisioni elenco                decisioni del manutentore sugli indicatori di 'epah fonti'
  epah decisioni approva IND --da NOME  registra una decisione (anche respingi / sospendi)
  epah outputs run --data-dir work/dati-reali --allow-incomplete
  epah dashboard comuni                vista per Comune dell'ultima run riuscita
  epah report controlla FILE.docx      confronta i numeri di un report Word con l'ultima run
  epah report testi [FILE]             segnala frasi che sembrano graduatorie, punteggi, prevalenze o cause
  epah sito prepara                    copia l'ultima run in site/ per GitHub Pages (bozza)
  epah runs elenco                     run locali; 'epah runs pulisci' sposta le fallite
  epah runs confronta                  che cosa è cambiato fra le ultime due run

prova senza dati reali:
  epah examples synthetic --out-dir work/prova-01

Dettagli: README.md (Inizia qui) e 'epah COMANDO --help'.
Tutti gli output sono technical_draft_do_not_publish."""


def _organise_help(command) -> None:
    """Order the command list for readers and tag groups; parsing is unchanged."""
    order = (*_DAILY, *_CHECKS, *_HISTORICAL)
    actions = {action.dest: action for action in command._choices_actions}
    if set(actions) != set(order):
        raise RuntimeError("Help groups out of date: " + ", ".join(sorted(set(actions) ^ set(order))))
    for name in _CHECKS:
        actions[name].help = "[controlli] " + actions[name].help
    for name in _HISTORICAL:
        actions[name].help = "[storico v0.1-v0.2] " + actions[name].help
    command._choices_actions[:] = [actions[name] for name in order]


def _help_epilog() -> str:
    """Static daily commands plus the `epah fonti` sources found by the registry."""
    from .fonti_registry_v0_5 import help_lines
    extra = help_lines()
    if not extra:
        return _HELP_EPILOG
    marker = "  epah decisioni elenco"
    head, tail = _HELP_EPILOG.split(marker, 1)
    return head + "\n".join(extra) + "\n" + marker + tail

def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv[:1] == ["aggiorna"]:
        # Options come right after the command, which argparse.REMAINDER rejects.
        from .update_all_v0_5 import main as update_main
        return update_main(argv[1:])
    if argv[:2] == ["report", "controlla"]:
        from .valori_citabili_v0_6 import main as report_check_main
        return report_check_main(argv[2:])
    if argv[:2] == ["report", "testi"]:
        from .controllo_testi_v0_6 import main as text_check_main
        return text_check_main(argv[2:])
    parser = argparse.ArgumentParser(
        prog="epah",
        description="EPAH diagnosis - comandi protetti (i flussi territoriali richiedono il checkout dei sorgenti).",
        epilog=_help_epilog(),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    command = parser.add_subparsers(dest="command", required=True, metavar="COMANDO",
                                    title="comandi (uso quotidiano in cima, storici in fondo)")

    command.add_parser("status", help="Report pilot input availability and canonical readiness")

    sources = command.add_parser("sources", help="Inspect locally available pilot source inputs")
    sources_commands = sources.add_subparsers(dest="sources_command", required=True)
    sources_check = sources_commands.add_parser("check", help="Offline pilot input inventory")
    sources_check.add_argument("--json-out", type=Path, help="Write inventory to a NEW JSON file")
    acquire = sources_commands.add_parser("acquire", help="Acquire public APE or gas evidence for source review")
    acquire.add_argument("source", choices=("ape", "gas"))
    acquire.add_argument("--registry", type=Path, default=ROOT / "data/municipalities.csv")
    acquire.add_argument("--out-dir", type=Path, required=True, help="New directory; existing evidence is never overwritten")
    acquire.add_argument("--years", type=int, nargs="+", help="Required explicit reference years for gas only")
    audit_open = sources_commands.add_parser("audit-open", help="Verify saved evidence and replay it without network access")
    audit_open.add_argument("--run", type=Path, required=True)

    data = command.add_parser("data", help="Validate canonical data and methodology")
    data_commands = data.add_subparsers(dest="data_command", required=True)
    data_commands.add_parser("validate", help="Read-only matrix, registry and catalog checks")

    local = command.add_parser("local", help="Inspect local untracked and ignored data")
    local_commands = local.add_subparsers(dest="local_command", required=True)
    audit = local_commands.add_parser("audit", help="Read-only Git inventory of local artifacts")
    audit.add_argument("--json-out", type=Path, help="Save to a NEW JSON file")

    build = command.add_parser("build", help="Generate an explicitly selected v0.1 bundle")
    build.add_argument("--profile", choices=("pilot", "canonical"), required=True)
    build.add_argument("--output-dir", type=Path, help="Choose a new output directory")
    build.add_argument("--archive", type=Path, help="Pilot only: choose a new ZIP path")

    pipeline = command.add_parser("pipeline", help="Plan or run guarded technical QA pipelines")
    pipeline.add_argument("pipeline_args", nargs=argparse.REMAINDER,
                          help="plan|run --profile <name> --out-dir <fresh-folder> ...")

    outputs = command.add_parser("outputs", help="Costruisce atlante, schede e controlli (usare --data-dir work/dati-reali)")
    outputs.add_argument("outputs_args", nargs=argparse.REMAINDER,
                         help="plan|run --bundle <pilot> --out-dir <new-run> ...")

    dati = command.add_parser("dati", help="Cartella dei dati reali: init e inventario di fonti e lacune")
    dati.add_argument("dati_args", nargs=argparse.REMAINDER, help="init|inventario [--dir work/dati-reali]")

    questionario = command.add_parser("questionario", help="Questionario famiglie: modello, controllo e conteggi aggregati (dati riservati)")
    questionario.add_argument("questionario_args", nargs=argparse.REMAINDER, help="modello|controlla FILE|aggrega FILE")

    methodology = command.add_parser("methodology", help="Check v0.5 proposal metadata; not scientific approval")
    methodology.add_argument("methodology_args", nargs=argparse.REMAINDER)

    from .fonti_registry_v0_5 import listing as fonti_listing
    fonti = command.add_parser("fonti", help="Scarica fonti pubbliche online in work/fonti/ (senza NOME: elenco)",
                               usage="epah fonti [-h] [NOME [opzioni]]", epilog=fonti_listing(),
formatter_class=argparse.RawDescriptionHelpFormatter)
    fonti.add_argument("fonti_args", nargs=argparse.REMAINDER, metavar="NOME [opzioni]",
                       help="una delle fonti elencate sotto, poi le sue opzioni ('epah fonti NOME --help')")

    decisioni = command.add_parser("decisioni", help="Registro delle decisioni sugli indicatori di 'epah fonti' (elenco, mostra, approva)")
    decisioni.add_argument("decisioni_args", nargs=argparse.REMAINDER,
                           help="elenco|mostra IND|approva IND --da NOME|respingi IND|sospendi IND")

    update = command.add_parser("aggiorna", help="Inventario, run, Dashboard per Comune e site/ in un comando")
    update.add_argument("aggiorna_args", nargs=argparse.REMAINDER, help="[--con-fonti] [--senza-sito] [--data-dir ...]")

    site = command.add_parser("sito", help="Prepara site/ per GitHub Pages dall'ultima run (bozza tecnica)")
    site.add_argument("sito_args", nargs=argparse.REMAINDER, help="prepara [--run-dir ...]")

    runs = command.add_parser("runs", help="Elenca le run in work/runs e mette da parte quelle fallite")
    runs.add_argument("runs_args", nargs=argparse.REMAINDER, help="elenco|pulisci [--prova]|confronta [PRIMA] [DOPO]")

    examples = command.add_parser("examples", help="Esempio completo con dati fittizi, senza fonti reali")
    example_actions = examples.add_subparsers(dest="example_command", required=True)
    synthetic = example_actions.add_parser("synthetic", help="Build the offline v0.4 demonstration")
    synthetic.add_argument("--out-dir", type=Path, required=True, help="New output directory; never overwritten")

    cit = command.add_parser("cit", help="Prepare a human-only CIT source review dossier")
    cit_actions = cit.add_subparsers(dest="cit_command", required=True)
    packet = cit_actions.add_parser("review-packet", help="Create an internal Pont source clarification packet")
    packet.add_argument("--run-dir", type=Path, required=True)
    packet.add_argument("--out-dir", type=Path, required=True)

    report = command.add_parser("report", help="Controlla i numeri di un report Word (controlla); PDF v0.2 storico")
    report_versions = report.add_subparsers(dest="report_version", required=True)
    report_v02 = report_versions.add_parser("v0.2", help="V0.2 technical PDF from verified v0.1 pilot")
    report_v02.add_argument("--bundle", type=Path, help="Existing v0.1 pilot bundle")
    report_v02.add_argument("--out-dir", type=Path, help="New output directory, never overwritten")

    report_versions.add_parser(  # handled above: listed here for 'epah report --help'
        "controlla", help="Confronta i numeri di un report .docx con i valori citabili di una run")

    sheets = command.add_parser("sheets", help="Build 27 technical municipal PDF factsheets")
    sheets_actions = sheets.add_subparsers(dest="sheets_version", required=True)
    sheets_v02 = sheets_actions.add_parser("v0.2")
    sheets_v02.add_argument("--bundle", type=Path)
    sheets_v02.add_argument("--out-dir", type=Path)

    analysis = command.add_parser("analysis", help="Independent municipal comparisons")
    analysis_commands = analysis.add_subparsers(dest="analysis_version", required=True)
    analysis_v02 = analysis_commands.add_parser("v0.2")
    analysis_v02.add_argument("--bundle", type=Path)
    analysis_v02.add_argument("--out-dir", type=Path)

    dashboard = command.add_parser("dashboard", help="Vista per Comune dall'ultima run (comuni); v0.2 storica")
    dashboard_actions = dashboard.add_subparsers(dest="dashboard_version", required=True)
    dashboard_v02 = dashboard_actions.add_parser("v0.2")
    dashboard_v02.add_argument("--analysis-dir", type=Path)
    dashboard_v02.add_argument("--bundle", type=Path)
    dashboard_v02.add_argument("--out-dir", type=Path)
    dashboard_town = dashboard_actions.add_parser(
        "comuni", help="One offline page per-Comune view from a v0.4 atlas snapshot")
    dashboard_town.add_argument("--run-dir", type=Path,
                                help="Output run folder; default: latest successful work/runs/<timestamp>")
    dashboard_town.add_argument("--atlas-dir", type=Path)
    dashboard_town.add_argument("--out", type=Path)
    dashboard_town.add_argument("--sheets-dir", type=Path)
    dashboard_town.add_argument("--fonti-dir", type=Path,
                                help="Cartella delle anteprime epah fonti (predefinita work/fonti)")
    dashboard_town.add_argument("--senza-anteprime", action="store_true",
                                help="Non includere le anteprime da fonti online")

    review = command.add_parser("review-pack", help="Generate internal nonpublishable v0.2 review bundle")
    review_versions = review.add_subparsers(dest="review_version", required=True)
    review_v02 = review_versions.add_parser("v0.2")
    for option in ("bundle", "report-dir", "sheets-dir", "analysis-dir",
                   "dashboard-dir", "out-dir"):
        review_v02.add_argument("--" + option, type=Path)

    audit_release = command.add_parser("audit", help="Read-only postbuild technical v0.2 checks")
    audit_actions = audit_release.add_subparsers(dest="audit_version", required=True)
    audit_v02 = audit_actions.add_parser("v0.2", help="Verify local review folder and ZIP integrity")
    audit_v02.add_argument("--dir", type=Path)

    replay = command.add_parser("replay", help="Compare existing build core datasets")
    replay_commands = replay.add_subparsers(dest="replay_command", required=True)
    compare = replay_commands.add_parser("compare", help="Read-only CSV/GeoJSON core comparison")
    compare.add_argument("first", type=Path)
    compare.add_argument("second", type=Path)

    _organise_help(command)
    args = parser.parse_args(argv)

    if args.command == "status":
        print("=== Canonical v0.1 input readiness (read-only, report-only) ===", flush=True)
        canonical = _script("check_v0_1_readiness.py", "--phase", "inputs", "--report-only")
        if canonical:
            return canonical
        print("=== Technical pilot local input inventory (not an approval) ===", flush=True)
        pilot = _script("check_pilot_inputs.py")
        if pilot == 1:
            print("Pilot input inventory is incomplete; this is not a canonical readiness failure.")
            return 0
        return pilot

    if args.command == "sources":
        if args.sources_command != "check":
            from .open_energy_intake import run_cli
            return run_cli(args)
        argv = ["--json-out", str(args.json_out)] if args.json_out else []
        return _script("check_pilot_inputs.py", *argv)

    if args.command == "data":
        matrix = ROOT / "data" / "verification_matrix.csv"
        catalog = ROOT / "config" / "indicators.json"
        checks = (
            ("-m", "epah_diagnosis.cli", "validate-matrix", str(matrix),
             "--catalog", str(catalog),
             "--municipalities", str(ROOT / "data" / "municipalities.csv")),
        )
        for check in checks:
            code = _call(*check)
            if code:
                return code
        for script in ("check_municipality_registry.py", "check_framework.py"):
            code = _script(script)
            if code:
                return code
        return 0

    if args.command == "local":
        argv = ["--json-out", str(args.json_out)] if args.json_out else []
        return _script("audit_local_artifacts.py", *argv)

    if args.command == "build":
        if args.profile == "canonical" and args.archive is not None:
            parser.error("--archive is only supported for --profile pilot")
        argv = ["--output-dir", str(args.output_dir)] if args.output_dir else []
        if args.profile == "pilot":
            if args.archive:
                argv.extend(["--archive", str(args.archive)])
            return _script("build_v0_1_owner_accepted.py", *argv)
        return _script("build_v0_1_bundle.py", *argv)

    if args.command == "pipeline":
        from .pipeline import main as pipeline_main
        return pipeline_main(args.pipeline_args)

    if args.command == "outputs":
        from .review_workflow_v0_4 import main as outputs_main
        return outputs_main(args.outputs_args)

    if args.command == "fonti":
        from .fonti_registry_v0_5 import listing as fonti_listing, sources as fonti_sources
        sources = fonti_sources()
        if not args.fonti_args:
            print(fonti_listing())
            return 0
        if args.fonti_args[0] not in sources:
            parser.exit(2, f"BLOCKED: fonte sconosciuta '{args.fonti_args[0]}'; fonti disponibili:\n"
                        + fonti_listing() + "\n")
        from importlib import import_module
        module = import_module(f".{sources[args.fonti_args[0]]}", __package__)
        return module.main(args.fonti_args[1:])

    if args.command == "decisioni":
        from .decisioni_indicatori_v0_5 import main as decisioni_main
        return decisioni_main(args.decisioni_args)

    if args.command == "sito":
        from .pages_site_v0_5 import main as site_main
        return site_main(args.sito_args)

    if args.command == "runs":
        from .local_runs_v0_5 import main as runs_main
        return runs_main(args.runs_args)

    if args.command == "dati":
        from .local_data_folder_v0_5 import main as data_folder_main
        return data_folder_main(args.dati_args)

    if args.command == "questionario":
        from .questionnaire.cli import main as questionnaire_main
        return questionnaire_main(args.questionario_args)

    if args.command == "methodology":
        from .methodology_v0_5 import main as methodology_main
        return methodology_main(args.methodology_args)

    if args.command == "examples":
        from .synthetic_example_v0_4 import build as build_example
        try:
            output = build_example(args.out_dir)
        except (OSError, ValueError, TypeError, KeyError) as exc:
            parser.exit(2, f"BLOCKED: {exc}\n")
        print(f"ESEMPIO SINTETICO - NON PUBBLICARE: {output / 'hub/index.html'}")
        return 0

    if args.command == "cit":
        return _script(
            "build_cit_source_review_packet.py",
            "--run-dir", str(args.run_dir), "--out-dir", str(args.out_dir),
        )

    if args.command == "report":
        cmd = []
        if args.bundle is not None:
            cmd.extend(["--bundle", str(args.bundle)])
        if args.out_dir is not None:
            cmd.extend(["--out-dir", str(args.out_dir)])
        return _script("build_v0_2_territorial_report.py", *cmd)

    if args.command == "sheets":
        flags = []
        if args.bundle is not None:
            flags.extend(["--bundle", str(args.bundle)])
        if args.out_dir is not None:
            flags.extend(["--out-dir", str(args.out_dir)])
        return _script("build_v0_2_municipality_sheets.py", *flags)

    if args.command == "analysis":
        values = []
        if args.bundle is not None:
            values.extend(["--bundle", str(args.bundle)])
        if args.out_dir is not None:
            values.extend(["--out-dir", str(args.out_dir)])
        return _script("build_v0_2_multidimensional_analysis.py", *values)

    if args.command == "dashboard" and args.dashboard_version == "comuni":
        from .municipal_dashboard_v0_5 import build as build_town_dashboard, next_free, run_targets
        try:
            if args.atlas_dir is None:
                if args.sheets_dir is not None:
                    raise ValueError("--sheets-dir requires --atlas-dir; otherwise use --run-dir")
                atlas_dir, sheets_dir, default_out = run_targets(args.run_dir)
                out = args.out or next_free(default_out)
            else:
                if args.run_dir is not None:
                    raise ValueError("Use either --run-dir or --atlas-dir, not both")
                if args.out is None:
                    raise ValueError("--out is required with --atlas-dir")
                atlas_dir, sheets_dir, out = args.atlas_dir, args.sheets_dir, args.out
            from .review_workflow_v0_4 import ROOT as REPO_ROOT
            fonti = None if args.senza_anteprime else (args.fonti_dir or REPO_ROOT / "work" / "fonti")
            path = build_town_dashboard(atlas_dir, out, sheets_dir, fonti)
        except (OSError, ValueError) as error:
            parser.exit(2, f"BLOCKED: {error}\n")
        print(f"BOZZA TECNICA - NON PUBBLICARE: {path}")
        return 0

    if args.command == "dashboard":
        flags = []
        for key, flag in (("analysis_dir", "--analysis-dir"), ("bundle", "--bundle"),
                          ("out_dir", "--out-dir")):
            value = getattr(args, key)
            if value is not None:
                flags.extend([flag, str(value)])
        return _script("build_v0_2_dashboard.py", *flags)

    if args.command == "review-pack":
        flags = []
        for option in ("bundle", "report_dir", "sheets_dir", "analysis_dir",
                       "dashboard_dir", "out_dir"):
            value = getattr(args, option)
            if value is not None:
                flags.extend(["--" + option.replace("_", "-"), str(value)])
        return _script("build_v0_2_review_package.py", *flags)

    if args.command == "audit":
        flags = ["--dir", str(args.dir)] if args.dir else []
        return _script("check_v0_2_review_package.py", *flags)

    if args.command == "replay":
        return _script("check_pilot_replay.py", str(args.first), str(args.second))

    parser.error("Unknown command")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
