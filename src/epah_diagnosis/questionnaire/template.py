"""Empty CSV template and Italian codebook for the questionnaire export."""
from __future__ import annotations

import csv
from pathlib import Path

from .schema import NONE, columns, load_places, load_schema

TEMPLATE_NAME = "modello_questionario_v0_4.csv"
CODEBOOK_NAME = "codebook_questionario_v0_4.md"


def codebook(schema: dict, municipalities: dict[str, str]) -> str:
    sections = {s["id"]: s["title_it"] for s in schema["sections"]}
    lines = [f"# Codebook del questionario famiglie, schema v{schema['schema_version']}", "",
             "Bozza tecnica, non pubblicare. Questo file e il CSV vanno tenuti in `riservato/`.", "",
             schema["description_it"], "", schema["wording_note_it"], "",
             "Nel CSV esportato le colonne devono avere **esattamente** questi nomi e le risposte "
             "devono essere i **codici** indicati (non le etichette). Nessuna colonna aggiuntiva: "
             "niente nomi, indirizzi, telefoni, e-mail, codici fiscali, marche temporali.", ""]
    current = None
    for q in schema["questions"]:
        if q["section"] != current:
            current = q["section"]
            lines += [f"## {sections[current]}", ""]
        flags = ["obbligatoria" if q["required"] else "facoltativa"]
        if q["sensitive"]:
            flags.append("sensibile")
        lines += [f"### `{q['id']}`", "", f"{q['text_it']}", "",
                  f"- Tipo: {q['type']}; {', '.join(flags)}"]
        if q["type"] == "id":
            lines.append("- Valore: lettere, cifre, `-` o `_`, massimo 64 caratteri, casuale e unico. "
                         "Mai un nome, un numero di telefono o un codice fiscale.")
        elif q["type"] == "municipality":
            lines.append("- Valore: codice ISTAT a 6 cifre con zeri iniziali, oppure il codice del gruppo "
                         "dei Comuni più piccoli (vedi tabella in fondo).")
        else:
            lines += ["- Valori ammessi:", ""]
            lines += [f"  - `{v['value']}`: {v['label_it']}" for v in q["values"]]
        if q["type"] == "multiple_choice":
            lines += ["", f"- Più codici ammessi, separati da uno spazio; `{NONE}` solo da solo."]
        if not q["required"]:
            lines.append("- Cella vuota ammessa: viene contata come `non_risposto`.")
        lines.append("")
    lines += ["## Codici dei Comuni", "", "| Codice | Comune |", "| --- | --- |"]
    lines += [f"| `{code}` | {name} |" for code, name in sorted(municipalities.items())]
    return "\n".join(lines) + "\n"


def write_template(folder: Path) -> list[Path]:
    """Create the files in ``folder``; existing files are never overwritten."""
    schema = load_schema()
    folder.mkdir(parents=True, exist_ok=True)
    template, book = folder / TEMPLATE_NAME, folder / CODEBOOK_NAME
    existing = [p.name for p in (template, book) if p.exists()]
    if existing:
        raise FileExistsError("File già presenti, non sovrascritti: " + ", ".join(existing))
    with template.open("x", encoding="utf-8", newline="") as handle:
        csv.writer(handle).writerow(columns(schema))
    with book.open("x", encoding="utf-8", newline="\n") as handle:
        handle.write(codebook(schema, load_places(schema)))
    return [template, book]
