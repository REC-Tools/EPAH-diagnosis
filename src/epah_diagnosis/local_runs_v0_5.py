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


def inventory(runs_dir: Path | None = None, *, root: Path = ROOT) -> list[dict]:
    """Read-only list of runs, newest first; the trash folder is not a run."""
    base = _runs_dir(runs_dir, root)
    if not base.is_dir():
        return []
    result = []
    for path in sorted((p for p in base.iterdir() if p.is_dir() and p.name != TRASH
                        and not p.is_symlink()), reverse=True):
        try:
            receipt = json.loads((path / "run.json").read_text(encoding="utf-8"))
            status = receipt.get("status") if isinstance(receipt, dict) else None
        except (OSError, ValueError):
            receipt, status = {}, None
        result.append({
            "name": path.name, "path": str(path), "status": status,
            "label": _LABEL.get(status, str(status)),
            "failed_step": receipt.get("failed_step") if isinstance(receipt, dict) else None,
            "indicators_available": len(receipt.get("indicators_available") or [])
            if isinstance(receipt, dict) else 0,
            "indicators_pending": len(receipt.get("indicators_pending") or [])
            if isinstance(receipt, dict) else 0,
            "hub": (path / "hub" / "index.html").is_file(),
            "comuni": (path / "comuni.html").is_file(),
            "bytes": _size(path),
        })
    latest = next((r for r in result if r["status"] in SUCCESS), None)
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
    for action in (listing, clean):
        action.add_argument("--dir", type=Path, help="Cartella delle run (predefinita work/runs)")
    args = parser.parse_args(argv)
    base = _runs_dir(args.dir, ROOT)
    try:
        if args.action == "elenco":
            runs = inventory(base)
            print(json.dumps(runs, ensure_ascii=False, indent=2) if args.json
                  else format_inventory(runs, base))
            return 0
        moved = set_aside_failed(base, dry_run=args.prova)
    except OSError as exc:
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
