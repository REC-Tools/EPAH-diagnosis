"""`epah report testi`: sentences that read like a ranking, a score, a prevalence or a cause (v0.6.1).

Reader: whoever writes the reports. The project rule is "no rankings, scores or
estimates of energy-poor households". This finds sentences that may break it, in
the pages and sheets of a run or in the report, and says where they are. It works
on words, not on meaning: a person decides, and a clean result proves nothing.
Sentences that deny ("non è una graduatoria") are not reported.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys

SUFFIXES = (".docx", ".html", ".htm", ".pdf", ".md", ".txt")
_POVERTY = r"povertà energetica"
_COUNTED = r"(?:famigli\w+|person\w+|residenti|abitanti|nuclei|popolazione|cittadin\w+)"

RULES: tuple[tuple[str, str], ...] = tuple((kind, "|".join(parts)) for kind, parts in (
    ("graduatoria", (
        r"\bgraduatori[ae]\b", r"\branking\b",
        r"\b(?:la|una|nella|della|in|alla|dalla|sulla) classifica\b(?! energetica)", r"\bclassifiche\b",
        r"\b(?:al|il|in) (?:primo|secondo|terzo|quarto|quinto|penultimo|ultimo) posto\b",
        r"\b(?:primo|prima|ultimo|ultima|peggiore|migliore) (?:comune|in classifica)\b",
        r"\b(?:peggiori|migliori|primi|ultimi) (?:\w+ )?comuni\b",
        r"\bcomun[ei] (?:\w+ )?(?:più|meno) (?:pover|vulnerabil|fragil|critic|svantaggiat|disagiat|a rischio|virtuos)\w*",
        r"\b(?:più|meno) (?:pover|vulnerabil|fragil|svantaggiat|disagiat|virtuos)\w* (?:tra|fra|de[il]|dell\w+) ",
        r"\bcomun[ei] (?:\w+ )?priorit\w+",
    )),
    ("punteggio", (
        r"\bpunteggi\w*", r"\bscore\b",
        r"\bindic[ei] (?:composit|sintetic|complessiv|global|unic)\w*",
        r"\bindic[ei] di (?:vulnerabilità|povertà|rischio|disagio|fragilità|priorità)\b",
    )),
    ("prevalenza", (
        r"\bprevalenz[ae]\b",
        rf"\b{_COUNTED}\b[^.;:]{{0,40}}\b(?:in|di|da|a rischio(?: di)?) {_POVERTY}",
        rf"\b(?:quota|tasso|percentuale|incidenza|numero|stima|livello|diffusione)\b[^.;:]{{0,40}}{_POVERTY}",
        rf"\bmisura(?:no)? (?:direttamente )?la {_POVERTY}", rf"\d\s*%[^.;:]{{0,40}}{_POVERTY}",
        rf"\b{_POVERTY} (?:è|sono|riguarda|colpisce|interessa|tocca|supera|raggiunge)\b",
    )),
    ("nesso causale", (
        r"\b(?:a|per) causa (?:di|de\w+)\b", r"\b(?:è|sono|sia) (?:la |una )?(?:princip\w+ )?caus[ae] (?:di|de\w+)\b",
        r"\bcausa(?:no|t[oaie])\b", r"\bche causa\b", r"\bcausal[ei]\b", r"\bcausalità\b",
        r"\bprovoca(?:no|t[oaie])?\b", r"\bdetermina(?:no)? (?:un|una|il|la|l'|i|le|gli|maggior\w*|minor\w*)\b",
        r"\bdovut[oaie] a\w*\b", r"\b(?:porta|portano) a (?:un|una|maggior\w*)\b", r"\bcomporta(?:no)?\b",
        r"\bdi conseguenza\b", r"\b(?:è|sono) (?:il risultato|l'effetto|una conseguenza|responsabil\w+)\b",
        r"\bspiega(?:no)? (?:il|la|l'|i|le|gli|perché)\b",
    )),
))
_RULES = tuple((kind, re.compile(pattern, re.IGNORECASE)) for kind, pattern in RULES)
_DENIAL = re.compile(r"\b(?:non|né|nessun\w*|senza|niente|mai|evitare|vietat\w+|esclus\w+|escludere"
                     r"|no|not|never|without)\b", re.IGNORECASE)
# "Non solo" affirms; an adversative ends what was denied before it.
_NOT_ONLY = re.compile(r"\bnon (?:solo|soltanto|solamente)\b", re.IGNORECASE)
_TURN = re.compile(r";|\b(?:ma|però|tuttavia|bensì|invece|mentre|eppure|quindi|perciò|perché|poiché)\b", re.IGNORECASE)
# After a comma, a colon or "e", a new verb starts a statement of its own; without one it is still the same list.
_NEW_CLAUSE = re.compile(r"(?:[,:]|\bed?\b)[^,]*(?<!\w)(?:è|sono|ha|hanno|risulta|risultano|resta|restano|ottiene|occupa|mostra)(?!\w)",
                         re.IGNORECASE)
_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[\"«(]?[A-ZÀ-Ü0-9])")


@dataclass(frozen=True)
class Finding:
    kind: str
    words: str
    sentence: str
    place: str


def _clean(text: str) -> str:
    return re.sub(r"\s+", " ", text.replace("\u00ad", "").replace("’", "'")).strip()


def _denied(before: str) -> bool:
    """True when a negation still holds where ``before`` ends."""
    cues = [m for m in _DENIAL.finditer(before) if not _NOT_ONLY.match(before, m.start())]
    if not cues:
        return False
    rest = before[cues[-1].end():]
    return not (_TURN.search(rest) or _NEW_CLAUSE.search(rest))


def check_text(text: str, place: str = "") -> list[Finding]:
    found = []
    for sentence in _SENTENCE.split(_clean(text)):
        # A question asks, it does not state.
        if sentence.endswith("?"):
            continue
        for kind, pattern in _RULES:
            for match in pattern.finditer(sentence):
                # The words themselves may hold the negation ("famiglie non in povertà energetica").
                if not _denied(sentence[:match.end()]):
                    found.append(Finding(kind, match[0].strip(), sentence, place))
                    break
    return found


# --- text of the files ------------------------------------------------------------------

def _long_strings(value):
    """Sentences inside embedded data; short strings are names, units and codes."""
    if isinstance(value, str):
        if len(value) >= 25:
            yield value
    elif isinstance(value, (dict, list)):
        for item in value.values() if isinstance(value, dict) else value:
            yield from _long_strings(item)


class _Page(HTMLParser):
    """Visible text of a page, one block per paragraph, heading, cell or list item."""
    INLINE = {"a", "abbr", "b", "code", "em", "i", "mark", "small", "span", "strong", "sub", "sup", "time", "u", "wbr"}
    HIDDEN = {"script", "style", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.blocks: list[tuple[int, str]] = []
        self._parts: list[str] = []
        self._line = 0
        self._hidden = 0
        self._data = False

    def flush(self) -> None:
        text = _clean("".join(self._parts))
        if text:
            self.blocks.append((self._line, text))
        self._parts = []

    def handle_starttag(self, tag, attrs):
        if tag in self.HIDDEN:
            self._hidden += 1
            self._data = tag == "script" and ("type", "application/json") in attrs
        if tag not in self.INLINE:
            self.flush()
        for name, value in attrs:
            if name in ("alt", "title", "aria-label") and value:
                self.blocks.append((self.getpos()[0], _clean(value)))

    def handle_endtag(self, tag):
        if tag in self.HIDDEN and self._hidden:
            self._hidden -= 1
            self._data = False
        if tag not in self.INLINE:
            self.flush()

    def handle_data(self, data):
        if self._data:  # the atlas and "Dashboard per Comune" build their text from here
            self.blocks += [(self.getpos()[0], _clean(text)) for text in _long_strings(json.loads(data))]
            return
        if self._hidden or not data.strip():
            if not self._hidden and self._parts:
                self._parts.append(" ")
            return
        if not self._parts:
            self._line = self.getpos()[0]
        self._parts.append(data)


def read_blocks(path: Path) -> list[tuple[str, str]]:
    """(place, text) of every block of a file."""
    suffix = path.suffix.lower()
    if suffix == ".docx":
        from .valori_citabili_v0_6 import read_docx
        return [(f"paragrafo {n}", block.text) for n, block in enumerate(read_docx(path), 1)]
    if suffix == ".pdf":
        from pypdf import PdfReader
        from pypdf.errors import PyPdfError
        try:
            return [(f"pagina {n}", page.extract_text() or "") for n, page in enumerate(PdfReader(str(path)).pages, 1)]
        except PyPdfError as exc:
            raise ValueError(f"{path.name} non è un PDF leggibile") from exc
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{path.name} non è un testo UTF-8") from exc
    if suffix in (".html", ".htm"):
        page = _Page()
        page.feed(text)
        page.close()
        page.flush()
        return [(f"riga {line}", block) for line, block in page.blocks]
    blocks, line = [], 1
    for part in re.split(r"(\n\s*\n)", text):
        if part.strip():
            blocks.append((f"riga {line}", part))
        line += part.count("\n")
    return blocks


def files_of(paths: list[Path]) -> list[Path]:
    result = []
    for path in paths:
        if path.is_dir():
            result += sorted(p for p in path.rglob("*") if p.is_file() and p.suffix.lower() in SUFFIXES
                             and not p.name.startswith("~$"))
        elif not path.is_file():
            raise ValueError(f"{path} non esiste")
        elif path.suffix.lower() not in SUFFIXES:
            raise ValueError(f"{path.name}: formato non letto, usare {', '.join(SUFFIXES)}")
        else:
            result.append(path)
    if not result:
        raise ValueError("Nessun testo da controllare")
    return result


def check_files(paths: list[Path]) -> list[Finding]:
    base = paths[0] if len(paths) == 1 and paths[0].is_dir() else None
    return [finding for path in files_of(paths) for place, text in read_blocks(path)
            for finding in check_text(text, f"{path.relative_to(base).as_posix() if base else path.name}, {place}")]


def render(findings: list[Finding], files: int) -> str:
    """The same sentence repeated on many pages is one item, with how many times it occurs."""
    grouped: dict[tuple[str, str], list[Finding]] = {}
    for item in findings:
        grouped.setdefault((item.kind, item.sentence), []).append(item)
    lines = [f"File letti: {files}. Frasi da rileggere: {len(grouped)}."]
    for kind, _ in RULES:
        items = [(sentence, found) for (name, sentence), found in grouped.items() if name == kind]
        if not items:
            continue
        lines += ["", f"{kind.upper()} ({len(items)})"]
        for sentence, found in items:
            at = max(0, sentence.find(found[0].words) - 100)
            cut = sentence[at:at + 240]
            more = f" e altri {len(found) - 1} punti" if len(found) > 2 else " e un altro punto" if len(found) == 2 else ""
            lines += [f"- {found[0].place}{more}: «{found[0].words}»",
                      f"    {'…' if at else ''}{cut}{'…' if at + 240 < len(sentence) else ''}"]
    lines += ["", "Il controllo cerca parole, non significati: decide una persona. "
              "Nessuna segnalazione non vuol dire che il testo sia corretto."]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="epah report testi",
        description="Segnala frasi che sembrano graduatorie, punteggi, prevalenze o nessi causali. "
                    "Sola lettura: i file restano sul computer. Le segnalazioni non sono errori (codice di uscita 0).")
    parser.add_argument("file", type=Path, nargs="*",
                        help=f"File ({', '.join(SUFFIXES)}) o cartelle; predefinita: ultima run riuscita in work/runs")
    args = parser.parse_args(argv)
    try:
        paths = args.file
        if not paths:
            from .municipal_dashboard_v0_5 import run_targets
            paths = [run_targets(None)[0].parents[1]]
        text = render(check_files(paths), len(files_of(paths)))
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(2, f"BLOCKED: {exc}\n")
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(text)
    return 0
