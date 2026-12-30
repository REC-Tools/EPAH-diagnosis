"""Notice on the bodies whose official authorization is still awaited.

Reader: whoever opens the Segnali and Decisioni pages and needs to know that the
bodies have not authorized the platform yet. It is information only: no
command reads it to allow or refuse a run, a release or the site.
"""
from __future__ import annotations

import html

IN_ATTESA = ("tutte le Unioni Montane (Valli Orco e Soana, Alto Canavese, Gran Paradiso, Val Gallenca, Valle Sacra)",
             "CERS FERVORES, dopo le Unioni Montane", "Enercade srl")
NOTA = ("Le autorizzazioni saranno date tramite procedimenti ufficiali. Nel frattempo le uscite restano bozze "
        "tecniche, senza approvazione scientifica.")


def html_block() -> str:
    items = "".join(f"<li>{html.escape(ente)}</li>" for ente in IN_ATTESA)
    return ('<section class="panel" id="autorizzazioni"><h2>Autorizzazioni degli enti</h2>'
            f'<p>Siamo in attesa di:</p><ul>{items}</ul><p class="meta">{html.escape(NOTA)}</p></section>')


def manifest_entry() -> dict:
    return {"in_attesa": list(IN_ATTESA), "nota": NOTA}
