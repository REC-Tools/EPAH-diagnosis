"""`epah aggiorna`: one command for the daily chain on the maintainer's PC.

Readers: the expert and Enercade. Instead of five commands in the right order
they run one; each step prints what it is doing and the chain stops at the
first blocking step with its name, so the message says where to look.

Steps: data inventory -> (optional) online sources -> outputs run ->
Dashboard per Comune -> site/ for GitHub Pages. Online sources are opt-in
(`--con-fonti`) because they need the network and take minutes; a failing
online preview is reported and skipped, it never blocks the run. Nothing is
committed or pushed: publishing stays a human `git push`. The outputs run reads
`work/fonti/`: the open-source indicators approved for the atlas enter the atlas
after the v0.4 core (v0.6, `fonti_atlante_v0_6`).

The climate source (H03/H04) needs the ARPA regional mask, which has no
verified download URL: it runs only when `--maschera FILE` is given and is
otherwise listed as skipped, not as failed. It is never installed into the
`h03/`/`h04/` atlas slots from here (decisions D1/D2 are still open): the
package stays a preview in `work/fonti/clima-<data>/`.
"""
from __future__ import annotations

import argparse
import contextlib
import sys
from pathlib import Path

ONLINE_SOURCES = ("istat-famiglie", "gas", "fermate", "fermate-1km", "clima", "frequenza-bus")


def _call(cli_main, args: list[str]) -> int:
    try:
        return int(cli_main(args) or 0)
    except SystemExit as stop:  # argparse / parser.exit inside subcommands
        code = stop.code
        return code if isinstance(code, int) else 1


CLIMATE_SKIP = "clima, manca --maschera (maschera ARPA NWIOI, vedi docs/v0_5_fonti_online.md)"


def _source_args(name: str, mask: Path | None) -> list[str] | None:
    """Arguments for one online source, or None when it cannot run unattended."""
    if name != "clima":
        return ["fonti", name]
    if mask is None:
        return None
    # No --installa: H03/H04 stay a preview outside the atlas slots.
    return ["fonti", "clima", "--maschera", str(mask)]


def run(cli_main, *, data_dir: Path, with_sources: bool, with_site: bool,
        mask: Path | None = None, out=sys.stdout) -> int:
    steps: list[tuple[str, list[str], bool]] = [
        ("Inventario dei dati", ["dati", "inventario", "--dir", str(data_dir)], True),
    ]
    not_requested: list[str] = []
    if with_sources:
        for name in ONLINE_SOURCES:
            args = _source_args(name, mask)
            if args is None:
                not_requested.append(CLIMATE_SKIP)
            else:
                steps.append((f"Fonte online: {name}", args, False))
    steps += [
        ("Atlante, schede e controlli",
         ["outputs", "run", "--data-dir", str(data_dir), "--allow-incomplete"], True),
        ("Dashboard per Comune", ["dashboard", "comuni"], True),
    ]
    if with_site:
        steps.append(("Sito per GitHub Pages", ["sito", "prepara"], True))

    skipped = []
    for number, (title, args, blocking) in enumerate(steps, 1):
        print(f"\n[{number}/{len(steps)}] {title}: epah {' '.join(args)}", file=out, flush=True)
        code = _call(cli_main, args)
        if code == 0:
            continue
        if not blocking:
            skipped.append(title)
            print(f"ATTENZIONE: '{title}' non riuscita (codice {code}); proseguo senza.", file=out)
            continue
        print(f"\nBLOCKED al passo {number} ({title}). Leggere il messaggio sopra; "
              "i passi successivi non sono stati eseguiti.", file=out)
        return code

    print("\nFatto: tutti i passi sono riusciti" + (
        f", tranne le fonti online: {', '.join(skipped)}." if skipped else "."), file=out)
    for note in not_requested:
        print(f"Saltata per scelta: {note}", file=out)
    if with_site:
        print("Per pubblicare il sito: git add site; git commit -m \"sito: aggiorna\"; git push",
              file=out)
    return 0


def main(argv: list[str] | None = None) -> int:
    from .local_data_folder_v0_5 import DEFAULT_DIR
    from . import workflow_cli

    parser = argparse.ArgumentParser(
        prog="epah aggiorna",
        description="Inventario, (fonti online), run degli output, Dashboard per Comune e site/ in un comando.")
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DIR,
                        help="Cartella dei dati reali (predefinita: work/dati-reali)")
    parser.add_argument("--con-fonti", action="store_true",
                        help="Scarica prima le fonti online: " + ", ".join(ONLINE_SOURCES))
    parser.add_argument("--maschera", type=Path,
                        help="Maschera regionale NWIOI 0/1 di ARPA per la fonte clima (H03/H04, solo "
                             "anteprima); senza, la fonte clima viene saltata")
    parser.add_argument("--senza-sito", action="store_true", help="Non preparare site/")
    args = parser.parse_args(argv)
    if args.maschera is not None and not args.con_fonti:
        parser.error("--maschera serve solo con --con-fonti")
    if args.maschera is not None and not args.maschera.is_file():
        parser.error(f"maschera non trovata: {args.maschera}")
    with contextlib.suppress(AttributeError):
        sys.stdout.reconfigure(line_buffering=True)
    return run(workflow_cli.main, data_dir=args.data_dir, with_sources=args.con_fonti,
               with_site=not args.senza_sito, mask=args.maschera)


if __name__ == "__main__":
    raise SystemExit(main())
