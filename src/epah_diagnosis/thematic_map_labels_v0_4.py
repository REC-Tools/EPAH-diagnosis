"""v0.4-only sparse geographic labels for thematic municipal maps.

Select at most five large *polygons*, not large indicator values or populations.
Labels are neutral cartographic anchors and never convey scientific priority.
The unchanged v0.3 chart builder remains the source of stable historical maps.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import Normalize
from matplotlib.patches import Patch, PathPatch
from matplotlib.transforms import Bbox
from pyproj import Transformer

from epah_diagnosis.cartography import (
    _oriented_polygon_path, _polygons, check_source_crs, RENDER_CRS,
)
from epah_diagnosis.municipality_locator_v0_4 import interior_label_point
from epah_diagnosis.release_artifacts import SNAI_COLORS
from epah_diagnosis import brand_v0_5 as brand
from epah_diagnosis.fonti_atlante_v0_6 import CATEGORY_COLORS

MAX_LABELS = 5


@dataclass(frozen=True)
class MapLabel:
    code: str
    name: str
    x: float
    y: float
    polygon_area_m2: float


def _ring_area_m2(ring: list, transform: Transformer) -> float:
    points = [transform.transform(float(x), float(y)) for x, y in ring]
    return abs(sum(
        ax * by - bx * ay
        for (ax, ay), (bx, by) in zip(points, points[1:])
    )) / 2.0


def polygon_area_m2(geometry: dict, transform: Transformer) -> float:
    """Total projected geometric polygon area, with holes subtracted."""
    total = 0.0
    for rings in _polygons(geometry):
        area = _ring_area_m2(rings[0], transform)
        area -= sum(_ring_area_m2(hole, transform) for hole in rings[1:])
        if not math.isfinite(area) or area <= 0:
            raise ValueError("Invalid projected municipality polygon area")
        total += area
    if not math.isfinite(total) or total <= 0:
        raise ValueError("Invalid municipality area")
    return total


def select_map_labels(geography: dict, *, max_labels: int = MAX_LABELS) -> list[MapLabel]:
    """Stable selection by drawn municipal surface only, tie-break ISTAT code."""
    check_source_crs(geography)
    if not 0 <= max_labels <= MAX_LABELS:
        raise ValueError("Map labels are limited to at most five municipalities")
    transform = Transformer.from_crs("EPSG:4326", RENDER_CRS, always_xy=True)
    indexed = []
    seen = set()
    for feature in geography["features"]:
        props = feature["properties"]
        code, name = props["municipality_code"], props["municipality"]
        if (not isinstance(code, str) or len(code) != 6 or not code.isascii()
                or not code.isdigit() or code in seen
                or not isinstance(name, str) or not name.strip()):
            raise ValueError("Invalid map label municipality name/code")
        seen.add(code)
        area = polygon_area_m2(feature["geometry"], transform)
        x, y = interior_label_point(feature["geometry"], transform)
        indexed.append(MapLabel(code, name, x, y, area))
    if len(indexed) != 27:
        raise ValueError("The v0.4 map label selection requires exactly 27 municipalities")
    indexed.sort(key=lambda r: (-r.polygon_area_m2, r.code))
    return indexed[:max_labels]


def _draw_sparse_labels(fig, ax, labels: list[MapLabel]) -> list[str]:
    """Skip colliding/off-plot labels instead of hiding geometry or shrinking text."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    allowed = ax.get_window_extent(renderer)
    shown = []
    placed: list[Bbox] = []
    for item in labels:
        artist = ax.text(
            item.x, item.y, item.name, ha="center", va="center",
            fontsize=7.5, color=brand.INK, fontweight="bold", zorder=8,
            bbox={"boxstyle": "round,pad=0.22", "facecolor": "white",
                  "edgecolor": "none", "alpha": 0.9},
        )
        fig.canvas.draw()
        bounds = artist.get_window_extent(fig.canvas.get_renderer()).padded(4)
        if (bounds.x0 < allowed.x0 or bounds.x1 > allowed.x1
                or bounds.y0 < allowed.y0 or bounds.y1 > allowed.y1
                or any(bounds.overlaps(previous) for previous in placed)):
            artist.remove()
            continue
        shown.append(item.code)
        placed.append(bounds)
    return shown


def _ente_boundaries(geography: dict, transform: Transformer,
                     enti: dict[str, str]) -> dict[str, list[tuple]]:
    """Outer edges of each ente: polygon edges not shared by two of its Comuni.

    Coordinates are rounded to 1 m so that shared municipal borders cancel even
    with tiny floating-point differences; without shared vertices the Comuni of
    an ente simply keep their own outline (never a wrong merge).
    """
    counts: dict[str, dict[tuple, int]] = {}
    for feature in geography["features"]:
        ente = enti.get(feature.get("properties", {}).get("municipality_code"))
        if not ente:
            continue
        edges = counts.setdefault(ente, {})
        for rings in _polygons(feature["geometry"]):
            for ring in rings:
                pts = [tuple(round(c) for c in transform.transform(x, y)) for x, y in ring]
                for a, b in zip(pts, pts[1:] + pts[:1]):
                    if a != b:
                        key = (a, b) if a < b else (b, a)
                        edges[key] = edges.get(key, 0) + 1
    return {ente: [edge for edge, n in edges.items() if n == 1] for ente, edges in counts.items()}


def _draw_enti(ax, geography: dict, transform: Transformer, enti: dict[str, str]) -> list[str]:
    """Dark outline per ente and its name outside the map, with a leader line.

    Purely administrative: the outline neither groups values nor ranks enti.
    """
    from matplotlib.collections import LineCollection
    boundaries = _ente_boundaries(geography, transform, enti)
    if not boundaries:
        return []
    for edges in boundaries.values():
        ax.add_collection(LineCollection(edges, colors=brand.INK, linewidths=1.6, zorder=6,
                                         capstyle="round", joinstyle="round"))
    x0, x1 = ax.get_xlim()
    y0, y1 = ax.get_ylim()
    cx, cy, half = (x0 + x1) / 2, (y0 + y1) / 2, max(x1 - x0, y1 - y0) / 2
    anchors = []
    for ente, edges in boundaries.items():
        xs = [p[0] for edge in edges for p in edge]
        ys = [p[1] for edge in edges for p in edge]
        ax_, ay_ = sum(xs) / len(xs), sum(ys) / len(ys)
        anchors.append((math.atan2(ay_ - cy, ax_ - cx), ente, ax_, ay_))
    anchors.sort()
    # Spread the angles so that labels on the ring around the map never touch.
    gap = min(math.radians(40), 2 * math.pi / max(len(anchors), 1))
    angles = [a for a, *_ in anchors]
    for _ in range(50):
        moved = False
        for i in range(1, len(angles)):
            if angles[i] - angles[i - 1] < gap:
                shift = (gap - (angles[i] - angles[i - 1])) / 2
                angles[i - 1] -= shift
                angles[i] += shift
                moved = True
        if not moved:
            break
    radius = half * 1.3
    for angle, (_, ente, _, _) in zip(angles, anchors):
        # The leader line starts on the ente's outline, on the side facing its label.
        ux, uy = math.cos(angle), math.sin(angle)
        px, py = max((p for edge in boundaries[ente] for p in edge),
                     key=lambda p: (p[0] - cx) * ux + (p[1] - cy) * uy)
        tx, ty = cx + radius * ux, cy + radius * uy
        ax.annotate(
            ente.replace("Unione Montana ", "UM "), xy=(px, py), xytext=(tx, ty),
            ha="left" if math.cos(angle) > .2 else "right" if math.cos(angle) < -.2 else "center",
            va="center", fontsize=8.5, color=brand.INK, fontweight="bold", zorder=9,
            arrowprops={"arrowstyle": "-", "color": brand.INK, "linewidth": .8,
                        "shrinkA": 2, "shrinkB": 0},
            annotation_clip=False,
        )
    pad = half * .7
    ax.set_xlim(cx - half - pad, cx + half + pad)
    ax.set_ylim(cy - half - pad * .5, cy + half + pad * .5)
    return sorted(boundaries)


def render_thematic_map(geography: dict, metric, values: dict,
                        output: Path, fmt: str, labels: list[MapLabel],
                        enti: dict[str, str] | None = None) -> list[str]:
    """Draw the same v0.3 absolute numeric/categorical scale with sparse labels.

    ``enti`` ({ISTAT code: ente}, unioni_v0_6) adds the outline of each
    Unione Montana and its name outside the map; absent for synthetic codes.
    """
    if fmt not in {"png", "svg"}:
        raise ValueError("Map output must be PNG or SVG")
    if not values:
        raise ValueError("No mapped observations")
    categorical = metric.category == "categorical"
    present = [entry["value"] for entry in values.values()]
    # Open-source categorical indicators (v0.6) declare their own categories;
    # colours name a category, never an order of merit. SNAI keeps its palette.
    categories = tuple(getattr(metric, "categories", ()) or ())
    if categorical and categories:
        if len(categories) > len(CATEGORY_COLORS) or set(present) - set(categories):
            raise ValueError(f"{metric.id}: categories not declared or too many for a legend")
        category_colors = {label: CATEGORY_COLORS[i] for i, label in enumerate(categories)}
    else:
        category_colors = SNAI_COLORS
    transform = Transformer.from_crs("EPSG:4326", RENDER_CRS, always_xy=True)
    fig, ax = plt.subplots(figsize=(9.4, 7.3), facecolor="#FFFFFF")
    try:
        if not categorical:
            lo, hi = min(present), max(present)
            if lo == hi:
                lo -= .5
                hi += .5
            scale = Normalize(vmin=lo, vmax=hi)
            palette = brand.SEQUENTIAL_CMAP
        for feature in geography["features"]:
            code = feature["properties"]["municipality_code"]
            observation = values.get(code)
            if observation:
                color = (category_colors[observation["value"]] if categorical
                         else palette(scale(observation["value"])))
            else:
                color = brand.MISSING
            for rings in _polygons(feature["geometry"]):
                ax.add_patch(PathPatch(
                    _oriented_polygon_path(rings, transform),
                    facecolor=color, edgecolor="#FFFFFF", linewidth=.6,
                    hatch=None if observation else "///",
                ))
        ax.autoscale_view()
        drawn_enti = _draw_enti(ax, geography, transform, enti) if enti else []
        ax.set_aspect("equal", adjustable="box")
        ax.set_axis_off()
        ax.set_title(metric.name, loc="left", fontsize=17,
                     fontweight="bold", color=brand.INK, pad=17)
        missing = len(geography["features"]) - len(values)
        missing_patch = Patch(facecolor=brand.MISSING, hatch="///", edgecolor="#FFFFFF",
                              label=f"Dato mancante ({missing})")
        if categorical:
            if categories:
                legend = [Patch(facecolor=category_colors[key], label=key)
                          for key in categories if key in set(present)]
            else:
                legend = [Patch(facecolor=SNAI_COLORS[key], label="SNAI " + key)
                          for key in sorted(set(present))]
            legend += [missing_patch] if missing else []
            ax.legend(handles=legend, loc="upper left", bbox_to_anchor=(0, -.01),
                      ncol=min(6 if not categories else 2, len(legend)), frameon=False, fontsize=9)
        else:
            bar = fig.colorbar(
                plt.cm.ScalarMappable(norm=scale, cmap=palette),
                ax=ax, fraction=.033, pad=.024, shrink=.74, label=metric.unit,
            )
            bar.outline.set_visible(False)
            bar.ax.tick_params(colors=brand.MUTED, labelsize=9)
            bar.ax.yaxis.label.set_color(brand.MUTED)
            if missing:
                ax.legend(handles=[missing_patch], loc="upper left", bbox_to_anchor=(0, -.01),
                          frameon=False, fontsize=9)
        shown = _draw_sparse_labels(fig, ax, labels)
        fig.text(
            .07, .075,
            f"{metric.source}  |  Copertura: {len(values)}/27  |  "
            + ("colori = categorie, non priorità" if categorical and categories else "valori assoluti"),
            fontsize=9, color=brand.MUTED,
        )
        fig.text(
            .07, .045,
            "Nomi: fino a 5 Comuni con poligoni più estesi; tutti i 27 nella tabella. "
            + ("Linee scure: confini degli enti della candidatura (nomi fuori dalla mappa). "
               if drawn_enti else "")
            + "NON indica priorità. BOZZA TECNICA.",
            fontsize=7.5, color=brand.MUTED,
        )
        output.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output, format=fmt, dpi=170, facecolor="white",
                    bbox_inches="tight", pad_inches=.24)
        return shown
    finally:
        plt.close(fig)
