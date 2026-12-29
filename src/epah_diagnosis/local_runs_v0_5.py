"""List local output runs and set failed ones aside; nothing is ever deleted.

Reader: the expert and Enercade, whose ``work/runs/`` fills with one folder per
``epah outputs run``. ``elenco`` shows status and contents of each run;
``pulisci`` moves only runs whose ``run.json`` says ``failed`` into
``work/runs/_da_cancellare/``, which the person empties by hand.
Successful, running and unreadable runs are never moved.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

from .review_workflow_v0_4 import ROOT

TRASH = "_da_cancellare"
SUCCESS = ("technical_review_incomplete", "technical_review_ready")
# One plain word per state: "riuscita (incompleta)" confused non-technical readers.
_LABEL = {"technical_review_incomplete": "da completare",
          "technical_review_ready": "completa",
          "failed": "fallita", "running": "in corso o interrotta",
          None: "illeggibile"}


def _runs_dir(runs_dir: Path | None, root: Path) -> Path:
    path = runs_dir or root / "work" / "runs"
    return (path if path.is_absolute() else Path.cwd() / path).resolve()


def _size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())


def read_receipt(path: Path) -> dict:
    """``run.json`` of a run; {} when missing, damaged or not an object."""
    try:
        receipt = json.loads((path / "run.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return receipt if isinstance(receipt, dict) else {}


def is_synthetic(path: Path) -> bool:
    """True when the atlas of the run declares made-up towns and values."""
    for name in ("atlas_data.json", "atlas_manifest.json"):
        try:
            atlas = json.loads((path / "hub" / "atlas" / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(atlas, dict) and atlas.get("synthetic_fixture") is True:
            return True
    return False


def _created(path: Path, receipt: dict) -> float:
    """When the run started: its receipt, else the date in its name, else the file date."""
    try:
        return datetime.fromisoformat(receipt["created_at"]).timestamp()
    except (KeyError, TypeError, ValueError, OSError, OverflowError):
        pass
    try:
        return datetime.strptime(path.name[:15], "%Y%m%d-%H%M%S").timestamp()
    except (ValueError, OSError, OverflowError):
        pass
    receipt_path = path / "run.json"
    return (receipt_path if receipt_path.is_file() else path).stat().st_mtime


def newest_first(base: Path) -> list[tuple[Path, dict]]:
    """Runs in `base` with their receipts, by date and not by name; the trash is not a run."""
    if not base.is_dir():
        return []
    runs = [(path, read_receipt(path)) for path in base.iterdir()
            if path.is_dir() and path.name != TRASH and not path.is_symlink()]
    return sorted(runs, key=lambda run: (_created(*run), run[0].name), reverse=True)


def latest_successful(base: Path) -> Path | None:
    """Most recent successful run on real data."""
    return next((path for path, receipt in newest_first(base)
                 if receipt.get("status") in SUCCESS and not is_synthetic(path)), None)


def inventory(runs_dir: Path | None = None, *, root: Path = ROOT) -> list[dict]:
    """Read-only list of runs, newest first; the trash folder is not a run."""
    base = _runs_dir(runs_dir, root)
    result = []
    for path, receipt in newest_first(base):
        status = receipt.get("status")
        status = status if isinstance(status, str) else None
        available, pending = (value if isinstance(value, list) else [] for value in (
            receipt.get("indicators_available"), receipt.get("indicators_pending")))
        result.append({
            "name": path.name, "path": str(path), "status": status,
            "label": _LABEL.get(status, str(status)),
            "failed_step": receipt.get("failed_step"),
            "indicators_available": len(available),
            "indicators_pending": len(pending),
            "synthetic": is_synthetic(path),
            "hub": (path / "hub" / "index.html").is_file(),
            "comuni": (path / "comuni.html").is_file(),
            "bytes": _size(path),
        })
    latest = next((r for r in result if r["status"] in SUCCESS and not r["synthetic"]), None)
    for run in result:
        run["latest_successful"] = run is latest
    return result


def set_aside_failed(runs_dir: Path | None = None, *, root: Path = ROOT,
                     dry_run: bool = False) -> list[dict]:
    """Move failed runs into the trash folder; return what moved (or would move)."""
    base = _runs_dir(runs_dir, root)
    moved = []
    for run in inventory(base, root=root):
        if run["status"] != "failed":
            continue
        source = Path(run["path"])
        target = base / TRASH / source.name
        suffix = 2
        while target.exists():
            target = base / TRASH / f"{source.name}-{suffix}"
            suffix += 1
        if not dry_run:
            target.parent.mkdir(exist_ok=True)
            source.rename(target)
        moved.append({"name": run["name"], "from": str(source), "to": str(target)})
    return moved


def _mb(size: int) -> str:
    return f"{size / 1_000_000:.1f} MB".replace(".", ",")


def format_inventory(runs: list[dict], base: Path) -> str:
    if not runs:
        return (f"Nessuna run in {base}.\n"
                "Lanciare: epah outputs run --data-dir work/dati-reali --allow-incomplete")
    lines = [f"RUN LOCALI in {base} (dalla più recente)", ""]
    for r in runs:
        extra = []
        if r["synthetic"]:
            extra.append("dati di prova")
        if r["status"] in SUCCESS:
            extra.append(f"{r['indicators_available']} indicatori")
            if r.get("indicators_pending"):
                extra.append(f"{r['indicators_pending']} indicatori in attesa di dati")
            extra.append("comuni.html" if r["comuni"]
                         else "comuni.html da creare (epah dashboard comuni)")
        if r["status"] == "failed" and r["failed_step"]:
            extra.append(f"fermata a: {r['failed_step']} (vedi logs/)")
        mark = "  <- ultima riuscita" if r["latest_successful"] else ""
        lines.append(f"{r['name']}  {r['label']:<22} {_mb(r['bytes']):>9}  "
                     + " · ".join(extra) + mark)
    failed = sum(r["status"] == "failed" for r in runs)
    trash = base / TRASH
    lines.append("")
    if failed:
        lines.append(f"{failed} run fallite: 'epah runs pulisci' le sposta in {TRASH}/ "
                     "(niente viene cancellato).")
    if trash.is_dir() and any(trash.iterdir()):
        lines.append(f"In {TRASH}/ ci sono run già spostate: si possono cancellare a mano.")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="epah runs", description="Run locali in work/runs")
    actions = parser.add_subparsers(dest="action", required=True)
    listing = actions.add_parser("elenco", help="Stato, dimensione e contenuto di ogni run")
    listing.add_argument("--json", action="store_true")
    clean = actions.add_parser("pulisci", help=f"Sposta le run fallite in {TRASH}/, senza cancellare")
    clean.add_argument("--prova", action="store_true", help="Mostra cosa sposterebbe, senza farlo")
    diff = actions.add_parser("confronta", help="Che cosa è cambiato fra due run (sola lettura)")
    diff.add_argument("prima", type=Path, nargs="?", help="Run più vecchia (predefinita: penultima riuscita)")
    diff.add_argument("dopo", type=Path, nargs="?", help="Run più nuova (predefinita: ultima riuscita)")
    diff.add_argument("--csv", type=Path, help="Scrive l'elenco anche in un NUOVO file CSV per Excel")
    for action in (listing, clean, diff):
        action.add_argument("--dir", type=Path, help="Cartella delle run (predefinita work/runs)")
    args = parser.parse_args(argv)
    base = _runs_dir(args.dir, ROOT)
    try:
        if args.action == "elenco":
            runs = inventory(base)
            print(json.dumps(runs, ensure_ascii=False, indent=2) if args.json
                  else format_inventory(runs, base))
            return 0
        if args.action == "confronta":
            from .confronto_run_v0_9 import run as compare_runs
            print(compare_runs(args.prima, args.dopo, base, args.csv))
            return 0
        moved = set_aside_failed(base, dry_run=args.prova)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    if not moved:
        print("Nessuna run fallita da spostare.")
        return 0
    verb = "Sposterei" if args.prova else "Spostate"
    print(f"{verb} {len(moved)} run fallite in {base / TRASH}:")
    for item in moved:
        print(f"  {item['name']} -> {Path(item['to']).name}")
    if not args.prova:
        print("Niente è stato cancellato: svuotare la cartella a mano quando si vuole.")
    return 0
