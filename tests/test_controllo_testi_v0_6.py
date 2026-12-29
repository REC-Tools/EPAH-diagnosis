"""Sentences that must and must not be reported, on invented texts."""
from __future__ import annotations

import zipfile

import pytest

from epah_diagnosis import controllo_testi_v0_6 as mod
from epah_diagnosis import workflow_cli


def _kinds(text):
    return {item.kind for item in mod.check_text(text)}


@pytest.mark.parametrize("kind, sentence", [
    ("graduatoria", "La graduatoria dei Comuni mette Alfa in testa."),
    ("graduatoria", "Alfa è il Comune più vulnerabile dell'area."),
    ("graduatoria", "Beta è al primo posto per redditi bassi."),
    ("graduatoria", "Alfa e Beta sono i peggiori Comuni dell'area."),
    ("graduatoria", "Alfa è il più povero tra i Comuni montani."),
    ("graduatoria", "I Comuni prioritari sono tre."),
    ("punteggio", "Alfa ottiene un punteggio di 7,5."),
    ("punteggio", "L’indice sintetico di Alfa è alto."),
    ("punteggio", "L'indice di vulnerabilità cresce."),
    ("prevalenza", "Il 12 % delle famiglie è in povertà energetica."),
    ("prevalenza", "Ad Alfa 40 famiglie vivono in povertà energetica."),
    ("prevalenza", "La prevalenza stimata è alta."),
    ("prevalenza", "Il numero di nuclei in povertà energetica aumenta."),
    ("prevalenza", "L'indicatore misura la povertà energetica."),
    ("prevalenza", "La povertà energetica riguarda un terzo dei residenti."),
    ("nesso causale", "Le case vecchie causano spese più alte."),
    ("nesso causale", "I decessi aumentano a causa del freddo."),
    ("nesso causale", "Il freddo provoca più decessi."),
    ("nesso causale", "Il ritardo è dovuto alla distanza."),
    ("nesso causale", "Il reddito basso determina una spesa minore."),
])
def test_statements_are_reported(kind, sentence):
    assert kind in _kinds(sentence)


@pytest.mark.parametrize("sentence", [
    "Non è una graduatoria.",
    "Nessuna classifica, nessun punteggio, nessuna prevalenza di povertà energetica.",
    "Non misura la povertà energetica familiare, non produce indici compositi o graduatorie di bisogno.",
    "Confronti descrittivi senza punteggi, soglie di rischio o graduatorie di povertà energetica.",
    "Tutti gli indicatori affiancati, senza punteggio composito né graduatoria.",
    "I segnali non dimostrano un nesso causale.",
    "No composite score and no ranking.",
    "Gli APE in classe G sono il 40 %.",
    "La classifica energetica degli edifici va da A4 a G.",
    "Il valore di Alfa è 45,5 %, la mediana dei 27 Comuni è 40,0 %.",
    "Il report riguarda la povertà energetica nei Comuni montani.",
    "Il primo passo è scegliere i Comuni.",
    "È una graduatoria?",
])
def test_allowed_sentences_are_not_reported(sentence):
    assert _kinds(sentence) == set()


@pytest.mark.parametrize("sentence", [
    "Non è una graduatoria, ma Alfa è il Comune più povero.",
    "Alfa non ha dati recenti, è il Comune più povero.",
    "Alfa non ha dati recenti ed è il Comune più povero.",
    "Il dato non è recente: Alfa è il Comune più povero.",
    "Non è un punteggio. Alfa è il Comune più povero.",
    "Non solo Alfa è il Comune più povero.",
])
def test_a_denial_covers_only_its_own_statement(sentence):
    assert "graduatoria" in _kinds(sentence)


def test_page_text_attributes_and_embedded_data_but_not_code(tmp_path):
    page = tmp_path / "pagina.html"
    page.write_text("""<html><head><style>.graduatoria{}</style></head><body>
<h1>Titolo</h1><p>Il <b>punteggio</b> di Alfa.</p>
<img alt="Graduatoria dei Comuni"><script>const ranking = 1;</script>
<script type="application/json">{"nota": "Il freddo provoca molti più decessi."}</script>
<p>Non è una <em>graduatoria</em>.</p></body></html>""", encoding="utf-8")
    found = {(f.kind, f.place) for f in mod.check_files([page])}
    assert found == {("punteggio", "pagina.html, riga 2"), ("graduatoria", "pagina.html, riga 3"),
                     ("nesso causale", "pagina.html, riga 4")}


def test_pdf_and_word_give_page_and_paragraph(tmp_path):
    from reportlab.pdfgen.canvas import Canvas
    pdf = Canvas(str(tmp_path / "a.pdf"))
    pdf.drawString(50, 700, "Testo neutro.")
    pdf.showPage()
    pdf.drawString(50, 700, "Il punteggio di Alfa.")
    pdf.save()
    ns = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    with zipfile.ZipFile(tmp_path / "b.docx", "w") as archive:
        archive.writestr("word/document.xml", f'<w:document xmlns:w="{ns}"><w:body><w:p><w:r><w:t>Neutro.</w:t></w:r>'
                         "</w:p><w:p><w:r><w:t>Una graduatoria.</w:t></w:r></w:p></w:body></w:document>")
    assert [f.place for f in mod.check_files([tmp_path])] == ["a.pdf, pagina 2", "b.docx, paragrafo 2"]


def test_command_groups_repeats_and_never_fails_on_findings(tmp_path, capsys):
    for name in ("a.md", "b.md", "c.md"):
        (tmp_path / name).write_text("# Titolo\n\nIl punteggio di Alfa.\n", encoding="utf-8")
    assert workflow_cli.main(["report", "testi", str(tmp_path)]) == 0
    text = capsys.readouterr().out
    assert "File letti: 3. Frasi da rileggere: 1." in text
    assert "a.md, riga 3 e altri 2 punti" in text and "decide una persona" in text


@pytest.mark.parametrize("name, content", [("x.xlsx", b"x"), ("x.pdf", b"x"), ("x.docx", b"x"), ("x.txt", b"\xff\xfe")])
def test_unreadable_files_are_blocked(tmp_path, capsys, name, content):
    (tmp_path / name).write_bytes(content)
    with pytest.raises(SystemExit) as stop:
        workflow_cli.main(["report", "testi", str(tmp_path / name)])
    assert stop.value.code == 2 and "BLOCKED" in capsys.readouterr().err
