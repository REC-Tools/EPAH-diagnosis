"""v0.4-only sparse geographic labels for thematic municipal maps.

Select at most five large *polygons*, not large indicator values or populations.
Labels are neutral cartographic anchors and never convey scientific priority.
The unchanged v0.3 chart builder remains the source of stable historical maps.
"""
from __future__ import annotations

from dataclasses import dataclass
import math
from pathlib import Path
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.colors import Normalize
from matplotlib.patches import Patch, PathPatch
from matplotlib.path import Path as Outline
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
FIGURE = (8.4, 5.5)                 # inches; everything below is placed on this sheet
MAP_AREA = (.03, .15, .84, .76)     # same map size and position for every indicator
BAR_AREA = (.895, .28, .017, .48)
ENTE_LINE = "#8A2A5B"             # plum: distinct from every blue of the scale, light or dark
_LAYOUTS: dict = {}                 # last layout of the outside names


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
            fontsize=6.5, color=brand.INK, fontweight="bold", zorder=8,
            bbox={"boxstyle": "round,pad=0.18", "facecolor": "white",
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


def _two_lines(ente: str) -> str:
    """'Unione Montana Valli Orco e Soana' -> 'UM Valli Orco / e Soana', balanced on two lines."""
    words = ente.replace("Unione Montana ", "UM ").split()
    if len(words) < 3:
        return " ".join(words)
    cut = min(range(1, len(words)), key=lambda n: abs(len(" ".join(words[:n])) - len(" ".join(words[n:]))))
    return " ".join(words[:cut]) + "\n" + " ".join(words[cut:])


def _main_outline(edges: list[tuple]) -> np.ndarray:
    """Points of the largest separate piece of an ente, where its name belongs."""
    neighbours: dict[tuple, list] = {}
    for a, b in edges:
        neighbours.setdefault(a, []).append(b)
        neighbours.setdefault(b, []).append(a)
    pieces, left = [], set(neighbours)
    while left:
        queue, piece = [min(left)], set()
        while queue:
            point = queue.pop()
            if point in left:
                left.remove(point)
                piece.add(point)
                queue.extend(neighbours[point])
        pieces.append(np.array(sorted(piece), dtype=float))
    return max(pieces, key=lambda points: float(np.prod(np.ptp(points, axis=0))))


def _segment_hits_box(start, end, box, margin: float) -> bool:
    """True when the segment passes over the box (x, y, width, height)."""
    points = np.linspace(start, end, 60)
    return bool(np.any((np.abs(points[:, 0] - box[0]) < box[2] / 2 + margin)
                       & (np.abs(points[:, 1] - box[1]) < box[3] / 2 + margin)))


def _nearest_free_spot(size: tuple[float, float], own: np.ndarray, land: np.ndarray,
                       placed: list[tuple], leaders: list[tuple], limits: tuple) -> tuple | None:
    """Label centre closest to ``own`` (outline points) that covers neither the map nor a label.

    Leader lines and names already placed never cross each other.

    Returns (x, y, anchor x, anchor y), or None when nothing fits. Leaders that run over
    other Comuni are penalised, so that a name sits beside its own ente.
    """
    (w, h), (x0, x1, y0, y1) = size, limits
    gap = h * .35
    best = None
    if w > x1 - x0 or h > y1 - y0:
        return None
    for x in np.linspace(x0 + w / 2, x1 - w / 2, 70):
        for y in np.linspace(y0 + h / 2, y1 - h / 2, 50):
            if any(abs(x - a) < (w + c) / 2 + gap and abs(y - b) < (h + d) / 2 + gap for a, b, c, d in placed):
                continue
            if np.any((np.abs(land[:, 0] - x) < w / 2 + gap) & (np.abs(land[:, 1] - y) < h / 2 + gap)):
                continue
            # distance from the box, not from its centre
            dx = np.maximum(np.abs(own[:, 0] - x) - w / 2, 0)
            dy = np.maximum(np.abs(own[:, 1] - y) - h / 2, 0)
            distance = np.hypot(dx, dy)
            k = int(np.argmin(distance))
            if best is not None and distance[k] >= best[0]:
                continue
            ax_, ay_ = own[k]
            if (any(_segment_hits_box((ax_, ay_), (x, y), box, gap / 2) for box in placed)
                    or any(_segment_hits_box(*line, (x, y, w, h), gap / 2) for line in leaders)):
                continue
            steps = np.linspace(.1, .9, 9)[:, None]
            line = np.array([[ax_, ay_]]) * (1 - steps) + np.array([[x, y]]) * steps
            near = np.hypot(land[:, None, 0] - line[None, :, 0], land[:, None, 1] - line[None, :, 1])
            crossing = int(np.sum(near.min(axis=0) < h * .25))
            cost = distance[k] + crossing * h
            if best is None or cost < best[0] - 1e-6:
                best = (cost, x, y, ax_, ay_)
    return best and best[1:]


def _land_points(geography: dict, transform: Transformer, step: float) -> np.ndarray:
    """Grid points covered by the 27 Comuni plus their vertices: where no outside name may go."""
    shapes = [np.array([transform.transform(x, y) for x, y in rings[0]])
              for feature in geography["features"] for rings in _polygons(feature["geometry"])]
    points = [np.vstack(shapes)]
    for shape in shapes:
        (x0, y0), (x1, y1) = shape.min(axis=0), shape.max(axis=0)
        grid = np.stack(np.meshgrid(np.arange(x0, x1, step), np.arange(y0, y1, step)), axis=-1).reshape(-1, 2)
        points.append(grid[Outline(shape).contains_points(grid)] if len(grid) else grid)
    return np.vstack(points)


def _draw_enti(fig, ax, geography: dict, transform: Transformer, enti: dict[str, str]) -> list[str]:
    """Plum outline per ente, edged in white, and its name in the free space next to it, with a short leader line.

    Purely administrative: the outline neither groups values nor ranks enti.
    """
    from matplotlib.collections import LineCollection
    boundaries = _ente_boundaries(geography, transform, enti)
    if not boundaries:
        return []
    every_edge = sorted({edge for edges in boundaries.values() for edge in edges})
    for color, width, order in (("#FFFFFF", 2.8, 5), (ENTE_LINE, 1.3, 6)):
        ax.add_collection(LineCollection(every_edge, colors=color, linewidths=width, zorder=order,
                                         capstyle="round", joinstyle="round"))
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    to_data = ax.transData.inverted()
    style = {"ha": "center", "va": "center", "fontsize": 7, "linespacing": 1.05, "color": brand.INK,
             "fontweight": "bold", "zorder": 9}

    def size(text: str) -> tuple[float, float]:
        probe = ax.text(0, 0, text, **style)
        (a, b), (c, d) = to_data.transform(probe.get_window_extent(renderer).get_points())
        probe.remove()
        return c - a, d - b

    texts = {ente: _two_lines(ente) for ente in sorted(boundaries)}
    sizes = {ente: size(text) for ente, text in texts.items()}
    limits = (*ax.get_xlim(), *ax.get_ylim())
    # Same Comuni, same names, same frame: the indicators of an atlas share one layout.
    key = (limits, tuple((ente, *sizes[ente], tuple(boundaries[ente])) for ente in texts))
    if key not in _LAYOUTS:
        land = _land_points(geography, transform, min(h for _, h in sizes.values()) * .4)
        placed: list[tuple] = []
        leaders: list[tuple] = []
        spots = {}
        for ente in texts:
            spot = _nearest_free_spot(sizes[ente], _main_outline(boundaries[ente]), land, placed, leaders, limits)
            if spot is None:
                continue  # no room: the outline stays, the name is left out rather than put over something
            spots[ente] = spot
            placed.append((*spot[:2], *sizes[ente]))
            leaders.append((spot[2:], spot[:2]))
        _LAYOUTS.clear()
        _LAYOUTS[key] = spots
    for ente, (x, y, px, py) in _LAYOUTS[key].items():
        ax.annotate(texts[ente], xy=(px, py), xytext=(x, y), **style,
                    arrowprops={"arrowstyle": "-", "color": brand.INK, "linewidth": .6,
                                "shrinkA": 1, "shrinkB": 0})
    return sorted(boundaries)


def _frame(ax, geography: dict, transform: Transformer, margin: float) -> None:
    """Fit the 27 Comuni in the map area with ``margin`` of free space, keeping the proportions."""
    points = np.array([transform.transform(x, y) for feature in geography["features"]
                       for rings in _polygons(feature["geometry"]) for x, y in rings[0]])
    (x0, y0), (x1, y1) = points.min(axis=0), points.max(axis=0)
    ratio = (MAP_AREA[2] * FIGURE[0]) / (MAP_AREA[3] * FIGURE[1])
    height = max((y1 - y0) * (1 + 2 * margin), (x1 - x0) * (1 + 2 * margin) / ratio)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    ax.set_xlim(cx - height * ratio / 2, cx + height * ratio / 2)
    ax.set_ylim(cy - height / 2, cy + height / 2)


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
    fig = plt.figure(figsize=FIGURE, facecolor="#FFFFFF")
    ax = fig.add_axes(MAP_AREA)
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
        _frame(ax, geography, transform, .05)
        ax.set_axis_off()
        drawn_enti = _draw_enti(fig, ax, geography, transform, enti) if enti else []
        fig.text(MAP_AREA[0], .955, metric.name, fontsize=14, fontweight="bold", color=brand.INK, va="center")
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
            ax.legend(handles=legend, loc="upper left", bbox_to_anchor=(0, .005), borderaxespad=0,
                      ncol=min(6 if not categories else 3, len(legend)), frameon=False, fontsize=7.5)
        else:
            bar = fig.colorbar(
                plt.cm.ScalarMappable(norm=scale, cmap=palette),
                cax=fig.add_axes(BAR_AREA),
            )
            bar.set_label(metric.unit, fontsize=7.5)
            bar.outline.set_visible(False)
            bar.ax.tick_params(colors=brand.MUTED, labelsize=7.5, length=2)
            bar.ax.yaxis.label.set_color(brand.MUTED)
            if missing:
                ax.legend(handles=[missing_patch], loc="upper left", bbox_to_anchor=(0, .005), borderaxespad=0,
                          frameon=False, fontsize=7.5)
        shown = _draw_sparse_labels(fig, ax, labels)
        notes = [
            f"{metric.source}  |  Copertura: {len(values)}/27  |  "
            + ("colori = categorie, non priorità" if categorical and categories else "valori assoluti"),
            "Nomi sulla mappa: fino a 5 Comuni con poligoni più estesi; tutti i 27 sono nella tabella.",
            ("Linee color prugna: confini degli enti della candidatura. " if drawn_enti else "")
            + "NON indica priorità. BOZZA TECNICA."]
        notes = [line for note in notes for line in textwrap.wrap(note, 150)]
        fig.text(MAP_AREA[0], .012 + .024 * len(notes), "\n".join(notes), fontsize=6.5, color=brand.MUTED, va="top", linespacing=1.45)
        output.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(output, format=fmt, dpi=200, facecolor="white")
        return shown
    finally:
        plt.close(fig)
