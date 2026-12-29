"""v0.4 editorial crosswalk; semantic labels only, never numeric transformations.

Stable IDs, metric names, source strings, units, years, and values are owned by
the atlas builders. This file describes how to READ those metrics, not how to
recalculate them or whether their territorial sources are scientifically valid.
Its H.. labels are internal EPAH-handbook mapping, not official EPAH codes.

The admitted indicators come from `config/atlas_indicators.json` (v0.6 single
atlas): the complete v0.4 core in registry order, optionally followed by
open-source indicators of the registry, in registry order. Open-source
indicators get minimal editorial metadata built from the registry (name, unit,
group); their definitions stay in the documentation of their `epah fonti` command.
"""
from __future__ import annotations

from copy import deepcopy

from epah_diagnosis import atlas_registry_v0_6 as atlas_registry

VERSION = "0.4-editorial-crosswalk-1"
CANONICAL = (
    "population_65_plus", "income_vulnerability", "old_building_stock",
    "heating_degree_days", "mean_altitude", "dea_accessibility",
    "upper_secondary_accessibility", "rail_accessibility", "snai_classification",
)
CANDIDATES = ("H47", "H50", "H46", "H03", "H04", "H05", "ADD-HOUSING-01")


def _entry(role: str, universe: str, short: str, definition: str,
           caution: str, dimension: str) -> dict[str, str]:
    return {
        "role": role,
        "population_reference": universe,
        "short_population_reference": short,
        "operational_meaning": definition,
        "interpretation_limit": caution,
        "epah_dimension": dimension,
        "editorial_review": "technical_only_not_scientifically_approved",
    }


CATALOG = {
    "population_65_plus": _entry(
        "proxy_demografico", "Popolazione residente di ogni età", "Residenti",
        "Quota dei residenti di 65 anni e più sul totale dei residenti.",
        "Non misura direttamente fabbisogno energetico né povertà delle famiglie.",
        "socio_economica"),
    "income_vulnerability": _entry(
        "proxy_economico", "Contribuenti IRPEF nel periodo di riferimento", "Contribuenti",
        "Quota dei contribuenti con reddito dichiarato fino a 15.000 euro.",
        "I contribuenti non sono nuclei familiari. Non coincide con AROP.",
        "socio_economica"),
    "old_building_stock": _entry(
        "proxy_edilizio", "Edifici residenziali censiti nella fonte 2011", "Edifici residenziali",
        "Quota di edifici residenziali costruiti prima del 1981.",
        "L'epoca di costruzione non è una misura della classe energetica.",
        "abitazioni_ed_edifici"),
    "heating_degree_days": _entry(
        "descrittore_normativo", "Ambito geografico comunale (parametro normativo)", "Comune (normativa)",
        "Gradi-giorno previsti dalla normativa DPR 412/1993, non serie meteorologica osservata.",
        "NON confrontare come se fosse lo stesso indicatore degli HDD climatici H03.",
        "clima"),
    "mean_altitude": _entry(
        "descrittore_geografico", "Territorio comunale e modello di quota della fonte", "Territorio comunale",
        "Altitudine media in metri, descrittore della morfologia comunale.",
        "Non è un indicatore orientato automaticamente verso minore o maggiore benessere.",
        "contesto_territoriale"),
    "dea_accessibility": _entry(
        "accessibilita_stradale", "Localizzazione comunale e rete stradale del modello", "Rete stradale",
        "Tempo stradale stimato verso il Comune sede di DEA I/II più vicino.",
        "Non equivale al tempo di ambulanza, al trasporto pubblico o all'accessibilità senza auto.",
        "mobilita_servizi"),
    "upper_secondary_accessibility": _entry(
        "accessibilita_stradale", "Localizzazione comunale e rete stradale del modello", "Rete stradale",
        "Tempo stradale stimato verso un polo scolastico superiore.",
        "Non misura accesso con TPL, servizi disponibili o tempo casa-scuola individuale.",
        "mobilita_servizi"),
    "rail_accessibility": _entry(
        "accessibilita_stradale", "Localizzazione comunale e rete stradale del modello", "Rete stradale",
        "Tempo stradale stimato per raggiungere il gateway ferroviario selezionato.",
        "Non misura frequenza dei treni, distanza pedonale o accessibilità ferroviaria con TPL.",
        "mobilita_servizi"),
    "snai_classification": _entry(
        "descrittore_istituzionale", "Comune classificato dalla strategia SNAI", "Comune",
        "Classe territoriale SNAI A–F, una categoria e non una grandezza numerica.",
        "Non è un punteggio energetico, una probabilità o una misura di trasporto pubblico.",
        "contesto_territoriale"),
    "H47": _entry(
        "proxy_demografico_candidato", "Residenti nella popolazione ISTAT POSAS al 1° gennaio 2026", "Residenti (POSAS)",
        "Quota di residenti da 0 a 11 anni sul totale della popolazione residente.",
        "La versione del file ISTAT usato e la metodologia devono essere documentate.",
        "socio_economica"),
    "H50": _entry(
        "proxy_istruzione_candidato", "Residenti di 25–64 anni, inclusi i casi con titolo non noto nella definizione dell'anteprima", "Residenti 25–64",
        "Quota di persone di 25–64 anni senza licenza media; non include chi ha la licenza media.",
        "Non confondere titolo di istruzione e povertà energetica; audit del mapping richiesto.",
        "socio_economica"),
    "H46": _entry(
        "proxy_lavoro_candidato", "Forze di lavoro di 15 anni e oltre (occupati + disoccupati)", "Forze di lavoro 15+",
        "Disoccupati divisi per forze di lavoro di almeno 15 anni; stime ISTAT anche decimali.",
        "Gli inattivi sono esclusi. Non arrotondare artificialmente le stime ufficiali.",
        "socio_economica"),
    "H03": _entry(
        "descrittore_climatico_candidato", "Cella di temperatura NWIOI associata tecnicamente al Comune", "Cella ARPA NWIOI",
        "HDD annui stimati da temperature minime e massime giornaliere, metodo Eurostat 15/18.",
        "Non equivale ai gradi-giorno normativi o a una media climatica pesata sulla popolazione.",
        "clima"),
    "H04": _entry(
        "descrittore_climatico_candidato", "Cella di temperatura NWIOI associata tecnicamente al Comune", "Cella ARPA NWIOI",
        "CDD annui stimati da temperature minime e massime giornaliere, metodo Eurostat 24/21.",
        "Non misura consumi elettrici, stress termico individuale o ondate di calore.",
        "clima"),
    "H05": _entry(
        "proxy_prestazione_edilizia_candidato", "Solo attestati APE residenziali validi nell'export filtrato", "APE residenziali validi",
        "Quota di attestati residenziali validi classificati F o G sul totale dei certificati del campione.",
        "Gli attestati non rappresentano automaticamente tutte le abitazioni; filtri da approvare.",
        "abitazioni_ed_edifici"),
    "ADD-HOUSING-01": _entry(
        "descrittore_abitativo_candidato", "Abitazioni rilevate nel Censimento ISTAT 2023", "Abitazioni censite",
        "Quota di abitazioni non occupate da persone residenti sul totale delle abitazioni censite.",
        "Non equivale a case vuote, seconde case, disponibilità per affitto o edifici inutilizzati.",
        "abitazioni_ed_edifici"),
}

assert list(CATALOG) == list(CANONICAL) + list(CANDIDATES)

OPEN_SOURCE_ROLE = "indicatore_da_fonte_aperta"


def registry_items() -> list[dict]:
    """Registry entries; the core must coincide with this hand-written catalog."""
    items = atlas_registry.load()
    if atlas_registry.core_ids(items) != list(CATALOG):
        raise ValueError(f"{atlas_registry.REGISTRY_LABEL}: il nucleo del registro non coincide "
                         "con il catalogo editoriale v0.4")
    return items


def check_layout(ids: list, *, items: list[dict] | None = None) -> list[str]:
    """Validate atlas indicator IDs against `config/atlas_indicators.json`.

    Admitted: the complete v0.4 core in registry order, followed by zero or more
    open-source indicators of the registry, in registry order. Returns the
    open-source IDs present; raises ValueError with an Italian message otherwise.
    """
    items = registry_items() if items is None else items
    core, extra = atlas_registry.core_ids(items), atlas_registry.open_ids(items)
    label = atlas_registry.REGISTRY_LABEL
    ids = list(ids)
    unknown = [str(i) for i in ids if i not in core and i not in extra]
    if unknown:
        raise ValueError(f"Catalogo editoriale: indicatori non presenti in {label}: "
                         + ", ".join(unknown))
    if len(set(ids)) != len(ids):
        raise ValueError(f"Catalogo editoriale: indicatori ripetuti rispetto a {label}")
    if ids[:len(core)] != core:
        raise ValueError(f"Catalogo editoriale: servono tutti i {len(core)} indicatori del nucleo "
                         f"nell'ordine di {label}, prima di ogni indicatore da fonte aperta")
    rest = ids[len(core):]
    if rest != [i for i in extra if i in rest]:
        raise ValueError("Catalogo editoriale: gli indicatori da fonti aperte vanno nell'ordine "
                         f"di {label}")
    return rest


def editorial_entry(indicator_id: str, *, items: list[dict] | None = None) -> dict[str, str]:
    """Editorial metadata: hand-written for the core, built from the registry otherwise."""
    if indicator_id in CATALOG:
        return deepcopy(CATALOG[indicator_id])
    items = registry_items() if items is None else items
    item = next((i for i in items
                 if i["id"] == indicator_id and i["origine"] == "fonte_aperta"), None)
    if item is None:
        raise ValueError(f"Catalogo editoriale: {indicator_id!r} non è in "
                         f"{atlas_registry.REGISTRY_LABEL}")
    unit = item["unita"] or "categoria"
    return _entry(
        OPEN_SOURCE_ROLE,
        f"Universo dichiarato dalla fonte aperta ({item['comando']})", "Fonte aperta",
        f"{item['nome']} ({unit}); indicatore da fonte aperta, gruppo {item['gruppo']}.",
        "Bozza tecnica da fonte aperta: definizione, periodo e limiti nella documentazione di "
        f"'{item['comando']}'. Non sommare agli altri indicatori.",
        item["gruppo"])


def annotate_v04(indicators: list[dict]) -> list[dict]:
    """Return a deep copy with additive metadata. Refuse unknown/reordered slots."""
    items = registry_items()
    check_layout([item.get("id") for item in indicators], items=items)
    enriched = deepcopy(indicators)
    declared = {item["id"]: item for item in items}
    for item in enriched:
        if (not all(isinstance(item.get(key), str) and item[key].strip()
                    for key in ("id", "name", "unit", "family", "source", "description"))
                or item.get("available") not in (True, False)):
            raise ValueError(f"Incomplete original indicator metadata for {item.get('id')}")
        item["editorial"] = editorial_entry(item["id"], items=items)
        item["data_nature"] = declared[item["id"]]["natura"]
        item["spatial_detail"] = declared[item["id"]]["dettaglio"]
        item["editorial"]["provenance_class"] = (
            "historical_pilot_technical" if item["id"] in CANONICAL
            else "candidate_technical_not_canonical" if item["id"] in CATALOG
            else "open_source_technical_not_canonical"
        )
        item["editorial"]["publication_allowed"] = False
    return enriched


def snapshot(indicators: list[dict]) -> dict:
    """Serialize only fields already bound to the atlas, without editorial inference."""
    rows = []
    items = None
    for metric in indicators:
        label = metric.get("editorial")
        if label is None:
            continue
        if metric.get("id") not in CATALOG and items is None:
            items = registry_items()
        try:
            expected = editorial_entry(metric.get("id"), items=items)
        except (ValueError, TypeError):
            expected = None
        if (expected is None or not isinstance(label, dict)
                or any(label.get(key) != value for key, value in expected.items())):
            raise ValueError("Editorial crosswalk on atlas is incomplete or inconsistent")
        rows.append({
            "id": metric["id"], "name": metric["name"],
            "unit": metric["unit"], "family": metric["family"],
            "description": metric.get("description", ""),
            "source": metric["source"], "available": metric["available"],
            "years": metric.get("years", []), "editorial": deepcopy(label),
        })
    if rows and len(rows) != len(indicators):
        raise ValueError("Some atlas metrics have editorial metadata while others do not")
    return {
        "schema_version": VERSION,
        "status": "technical_draft_do_not_publish",
        "scientific_approval": False,
        "publication_allowed": False,
        "no_composite_score": True,
        "indicators": rows,
        "semantic_only": True,
        "note": "The reference population is descriptive; it never fills missing observation denominators.",
    }
