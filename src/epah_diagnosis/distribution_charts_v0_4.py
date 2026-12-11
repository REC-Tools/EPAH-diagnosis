"""v0.4-only distribution charts with readable, consistently identified communes.

Numeric dot plots show all 27 names in ISTAT-code order (never vulnerability
order). The median is an unweighted contextual reference, not a risk cut-off.
Categorical SNAI charts show category counts, without ordinal scoring; open-source
categorical indicators (v0.6) show counts for their declared categories, with
colours that name a category and never an order of merit.
"""
from __future__ import annotations

from collections import Counter
import math
from pathlib import Path
import statistics
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator

from epah_diagnosis.release_artifacts import SNAI_COLORS
from epah_diagnosis import brand_v0_5 as brand
from epah_diagnosis.fonti_atlante_v0_6 import CATEGORY_COLORS

SNAI_CLASSES = tuple("ABCDEF")
STATUS = "technical_draft_do_not_publish"


def _ordered_observations(metric, values: dict, registry: dict) -> list[tuple[str, str, object]]:
    """Validate 27 unique municipality values without changing any observation."""
    if metric.category not in {"numeric", "categorical"}:
        raise ValueError("Unknown indicator category")
    # Numeric and open-source categorical series may lack some municipalities
    # (shown as "dato mancante", never as zero); categorical SNAI must stay complete.
    categories = tuple(getattr(metric, "categories", ()) or ())
    complete = len(values) == 27 and set(values) == set(registry)
    partial = ((metric.category == "numeric" or categories) and 0 < len(values) < 27
               and set(values) < set(registry))
    if len(registry) != 27 or len(set(registry.values())) != 27 or not (complete or partial):
        raise ValueError("The distribution requires all 27 registered municipalities")
    result = []
    for code in sorted(registry):
        if (not isinstance(code, str) or len(code) != 6 or not code.isascii()
                or not code.isdigit() or not isinstance(registry[code], str)
                or not registry[code].strip()):
            raise ValueError("Invalid ISTAT code or municipality label")
        record = values.get(code)
        if record is None:
            result.append((code, registry[code], None))
            continue
        if not isinstance(record, dict) or "value" not in record or not record.get("year"):
            raise ValueError(f"Missing value or period for {code}")
        value = record["value"]
        if metric.category == "numeric":
            # Explicitly forbid booleans and nonfinite values as source observations.
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f"Nonfinite or nonnumeric series: {code}")
        elif not isinstance(value, str) or value not in (categories or SNAI_CLASSES):
            raise ValueError(f"Invalid {'declared' if categories else 'SNAI'} category: {code}")
        result.append((code, registry[code], value))
    return result


def render_distribution(metric, values: dict, registry: dict,
                        output: Path, fmt: str) -> dict:
    """Save PNG/SVG and return an audit-friendly policy for the exact same data."""
    if fmt not in {"png", "svg"}:
        raise ValueError("Distribution output format must be PNG or SVG")
    observations = _ordered_observations(metric, values, registry)
    categorical = metric.category == "categorical"
    categories = tuple(getattr(metric, "categories", ()) or ())
    fig_height = 5.8 if categorical else 12.0
    fig, ax = plt.subplots(figsize=(11.5, fig_height), facecolor="white")
    try:
        if categorical and categories:
            counts = Counter(value for _, _, value in observations if value is not None)
            missing_count = sum(value is None for _, _, value in observations)
            keys = list(categories) + (["Dato mancante"] if missing_count else [])
            count_series = [counts.get(k, 0) for k in categories] + ([missing_count] if missing_count else [])
            palette = [CATEGORY_COLORS[i] for i in range(len(categories))] + (
                [brand.MISSING] if missing_count else [])
            labels = [textwrap.fill(k, 18, break_long_words=False) for k in keys]
            bars = ax.bar(labels, count_series, color=palette, width=.65,
                          hatch=None)
            if missing_count:
                bars[-1].set_hatch("///")
            ax.bar_label(bars, labels=[str(v) for v in count_series],
                         padding=4, fontsize=10, color=brand.INK)
            ax.set_ylim(0, max(count_series) + max(2, int(max(count_series) * .2)))
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
            ax.set_ylabel("Numero di Comuni (totale 27)")
            ax.set_xlabel("Categoria (non punteggio; colori = categorie, non priorità)")
            ax.grid(axis="y", alpha=.18)
            order = "declared_categories"
            median = None
            category_counts = {key: counts.get(key, 0) for key in categories}
            fig.subplots_adjust(left=.12, right=.94, top=.82, bottom=.27)
            description = (
                "Conteggio dei 27 Comuni per categoria. Lo zero indica una categoria senza Comuni; "
                "un dato mancante non vale zero e non è una categoria."
            )
        elif categorical:
            counts = Counter(value for _, _, value in observations)
            count_series = [counts.get(k, 0) for k in SNAI_CLASSES]
            bars = ax.bar(
                SNAI_CLASSES, count_series,
                color=[SNAI_COLORS[k] for k in SNAI_CLASSES],
                width=.65,
            )
            ax.bar_label(bars, labels=[str(v) for v in count_series],
                         padding=4, fontsize=10, color=brand.INK)
            ax.set_ylim(0, max(count_series) + max(2, int(max(count_series) * .2)))
            ax.yaxis.set_major_locator(MaxNLocator(integer=True))
            ax.set_ylabel("Numero di Comuni (totale 27)")
            ax.set_xlabel("Classe territoriale SNAI (categoria, non punteggio)")
            ax.grid(axis="y", alpha=.18)
            order = "SNAI_classes_A_to_F"
            median = None
            category_counts = {key: counts.get(key, 0) for key in SNAI_CLASSES}
            fig.subplots_adjust(left=.12, right=.94, top=.82, bottom=.21)
            description = (
                "Conteggio dei 27 Comuni per classe SNAI. "
                "Lo zero indica una classe senza Comuni, non un dato comunale mancante."
            )
        else:
            # Unchanging ISTAT order makes different indicators easier to navigate;
            # sorting dots by numeric value could imply a priority ranking.
            present = [(i, float(value)) for i, (_, _, value) in enumerate(observations)
                       if value is not None]
            missing_rows = [i for i, (_, _, value) in enumerate(observations) if value is None]
            data = [value for _, value in present]
            median = statistics.median(data)
            n = len(observations)
            for i in range(0, n, 2):
                ax.axhspan(i - .5, i + .5, color=brand.PALE, zorder=0)
            ax.scatter(data, [i for i, _ in present], s=51, color=brand.BLUE, zorder=3)
            for i in missing_rows:
                ax.text(0.01, i, "dato mancante", transform=ax.get_yaxis_transform(),
                        va="center", ha="left", fontsize=8.5, style="italic", color=brand.MUTED)
            ax.set_yticks(range(n), [name for _, name, _ in observations],
                          fontsize=9.3)
            ax.set_ylim(n - .35, -.65)
            ax.axvline(median, color=brand.NAVY, linestyle="--",
                       linewidth=1.5, label=f"Mediana descrittiva: {median:.2f} {metric.unit}")
            ax.legend(loc="lower right", bbox_to_anchor=(1, 1.012),
                      frameon=False, fontsize=9)
            ax.set_xlabel(metric.unit)
            ax.set_ylabel("Comuni (ordine codice ISTAT)")
            ax.grid(axis="x", alpha=.2)
            ax.set_axisbelow(True)
            order = "ascending_ISTAT_code_not_value"
            category_counts = None
            # Reserve a wider margin for full municipal names, never ellipsize.
            fig.subplots_adjust(left=.37, right=.93, top=.88, bottom=.11)
            description = (
                "27 Comuni in ordine ISTAT; mediana non ponderata, non una soglia "
                "di rischio. Le scale si riferiscono al singolo indicatore."
            )
            if missing_rows:
                description = (
                    f"27 Comuni in ordine ISTAT, {len(present)} con valore; mediana non ponderata "
                    "sui Comuni con valore, non una soglia di rischio. Dato mancante non vale zero."
                )
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        if not categorical:
            ax.spines["left"].set_visible(False)
            ax.tick_params(axis="y", length=0, pad=10)
        # Reserve the full figure width for the heading. An axes title starts
        # after the long municipal labels and can collide with the median legend.
        fig.suptitle(
            textwrap.fill("Confronto descrittivo · " + metric.name, width=72,
                          break_long_words=False, break_on_hyphens=False),
            x=.08, y=.965, ha="left", va="top", color=brand.INK, fontsize=15.5,
        )
        fig.text(.08 if categorical else .10, .035, description,
                 fontsize=8.3, color=brand.MUTED)
        fig.text(.08 if categorical else .10, .016,
                 f"{metric.source}  |  BOZZA TECNICA · dati non validati",
                 fontsize=8, color=brand.MUTED)
        output.parent.mkdir(parents=True, exist_ok=True)
        # Keep SVG text machine-readable for accessibility and inspection.
        with plt.rc_context({"svg.fonttype": "none"}):
            fig.savefig(output, format=fmt, dpi=170, facecolor="white")
    finally:
        plt.close(fig)
    return {
        "category": metric.category,
        "municipalities": 27,
        "municipality_order": [code for code, _, _ in observations],
        "display_order_rule": order,
        "names_displayed": 27 if not categorical else 0,
        "median_unweighted_descriptive": median,
        "municipalities_with_value": sum(value is not None for _, _, value in observations),
        "missing_municipalities": [code for code, _, value in observations if value is None],
        "snai_class_counts": None if categories else category_counts,
        **({"category_counts": category_counts} if categories else {}),
        "same_values_as_atlas": True,
        "scientific_approval": False,
        "publication_allowed": False,
        "status": STATUS,
    }
