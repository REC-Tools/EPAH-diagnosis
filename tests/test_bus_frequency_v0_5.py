"""Synthetic regressions for the H28 bus-frequency preview (no network, no real data)."""
from __future__ import annotations

import csv
from datetime import date, datetime, timezone
import io
import json
from pathlib import Path
import zipfile

import pytest

from epah_diagnosis import bus_frequency_v0_5 as freq
from epah_diagnosis import workflow_cli as cli

NOW = datetime(2026, 1, 2, tzinfo=timezone.utc)
STOPS = {"A": (45.35, 7.55), "B": (45.36, 7.57), "C": (45.35, 7.65), "X": (46.0, 8.5)}  # X: outside the 3


def square(lon0, lat0=45.30):
    return [[(lon0, lat0), (lon0 + 0.1, lat0), (lon0 + 0.1, lat0 + 0.1), (lon0, lat0 + 0.1), (lon0, lat0)]]


def boundaries(tmp_path):
    features = [{"type": "Feature", "properties": {"municipality": f"Comune {c}", "municipality_code": c},
                 "geometry": {"type": "Polygon", "coordinates": square(lon0)}}
                for c, lon0 in (("001001", 7.5), ("001002", 7.6), ("001003", 7.7))]
    path = tmp_path / "confini.geojson"
    path.write_text(json.dumps({"type": "FeatureCollection", "features": features}), encoding="utf-8")
    return path


def registry(tmp_path):
    path = tmp_path / "registry.csv"
    path.write_text("municipality,istat_code\nComune 001001,001001\nComune 001002,001002\nComune 001003,001003\n",
                    encoding="utf-8")
    return path


def _csv(rows, header):
    out = io.StringIO()
    writer = csv.writer(out, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue()


def gtfs(path, *, nested=False, shift_route_ids=""):
    """Two bus routes + a tram route; WK service Mon-Fri; WK removed on Wed 2026-01-07,
    ONEOFF added on Wed 2026-01-14; one stop (X) outside the three municipalities."""
    r1, r2 = "R1" + shift_route_ids, "R2" + shift_route_ids
    files = {
        "feed_info.txt": _csv([["Test", "v1", "20260101", "20261231"]],
                              ["feed_publisher_name", "feed_version", "feed_start_date", "feed_end_date"]),
        "stops.txt": _csv([[k, k, lat, lon, ""] for k, (lat, lon) in STOPS.items()] + [["P", "Parent", 45.35, 7.55, 1]],
                          ["stop_id", "stop_name", "stop_lat", "stop_lon", "location_type"]),
        "routes.txt": _csv([[r1, 3], [r2, 3], ["R3", 0]], ["route_id", "route_type"]),
        "calendar.txt": _csv([["WK", 1, 1, 1, 1, 1, 0, 0, "20260101", "20261231"]],
                             ["service_id", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday",
                              "sunday", "start_date", "end_date"]),
        "calendar_dates.txt": _csv([["WK", "20260107", 2], ["ONEOFF", "20260114", 1]],
                                   ["service_id", "date", "exception_type"]),
    }
    trips = [("T1", r1, "WK"), ("T2", r1, "WK"), ("T3", r1, "WK"), ("T4", r2, "WK"), ("T5", r2, "WK"),
             ("T6", r2, "ONEOFF"), ("T7", "R3", "WK"), ("T8", r2, "WK"), ("T9", r2, "WK"), ("T10", r1, "WK"),
             ("T11", r1, "WK")]
    files["trips.txt"] = _csv([[r, s, t, 0] for t, r, s in trips], ["route_id", "service_id", "trip_id", "direction_id"])
    st = []

    def trip(tid, *rows):
        for seq, (stop, time, *pickup) in enumerate(rows, 1):
            st.append([tid, seq, stop, time, time, pickup[0] if pickup else 0])
    trip("T1", ("A", "07:00:00"), ("B", "07:10:00"), ("C", "07:30:00"))
    trip("T2", ("A", "12:00:00"), ("B", "12:10:00"), ("C", "12:30:00"))
    trip("T3", ("A", "21:00:00"), ("B", "21:10:00"), ("C", "21:30:00"))          # after the window
    trip("T4", ("X", "06:00:00"), ("A", "06:05:00"), ("C", "06:20:00"))          # X is outside
    trip("T5", ("A", "06:00:00"), ("B", "20:00:00"), ("C", "20:10:00"))          # 06:00 in, 20:00 out
    trip("T6", ("A", "08:00:00"), ("C", "08:30:00"))                              # only 2026-01-14
    trip("T7", ("A", "08:00:00"), ("C", "08:30:00"))                              # tram
    trip("T8", ("A", "30:30:00"), ("C", "31:00:00"))                              # 06:30 of the next day
    trip("T9", ("A", "09:00:00", 1), ("B", "09:10:00"), ("C", "09:20:00"))        # no boarding at A
    trip("T10", ("A", "07:00:00"), ("B", "07:10:00"), ("C", "07:30:00"))          # duplicate of T1
    trip("T11", ("C", "08:00:00"), ("A", "08:20:00"))
    files["stop_times.txt"] = _csv(st, ["trip_id", "stop_sequence", "stop_id", "arrival_time", "departure_time",
                                        "pickup_type"])
    with zipfile.ZipFile(path, "w") as z:
        for name, text in files.items():
            z.writestr(name, text)
    if nested:
        inner = path.read_bytes()
        with zipfile.ZipFile(path, "w") as z:
            z.writestr("GTFS_BUS_IT_PIE_PARTIAL.zip", b"not a zip")
            z.writestr("GTFS_BUS_IT_PIE.zip", inner)
    return path


def run(tmp_path, **kw):
    kw.setdefault("gtfs", [gtfs(tmp_path / "feed.zip")])
    return freq.build(tmp_path / "out", boundaries=boundaries(tmp_path), registry=registry(tmp_path), now=NOW, **kw)


def table(tmp_path, name=freq.TABLE):
    return {r["codice_istat"]: r for r in csv.DictReader((tmp_path / "out" / name).open(encoding="utf-8"))}


def test_counts_for_the_representative_day(tmp_path):
    manifest = run(tmp_path)
    # Wed 2026-01-07 has no trip (WK removed), so the first usable Wednesday is 2026-01-14.
    assert manifest["definizione"]["giorno"] == "2026-01-14"
    assert [s["giorno"] for s in manifest["definizione"]["giorni_scartati"]] == ["2026-01-07"]
    rows = table(tmp_path)
    m1, m2, m3 = rows["001001"], rows["001002"], rows["001003"]
    # A: T1, T2, T4, T5(06:00), T6 (calendar_dates add), T8 (previous day after midnight); B: T1, T2, T9.
    assert (m1["corse_giorno"], m1["linee"], m1["fermate_servite"], m1["fermate_nel_comune"]) == ("7", "2", "2", "2")
    assert (m1["ore_fascia"], m1["corse_per_ora_fascia"]) == ("14", "0.50")
    assert (m2["corse_giorno"], m2["linee"], m2["fermate_servite"]) == ("1", "1", "1")   # only C -> A (T11)
    # T1 and T2 leave from A and from B: two departures, one trip each.
    assert (m1["partenze_giorno"], m2["partenze_giorno"]) == ("9", "1")
    assert (m3["corse_giorno"], m3["fermate_nel_comune"], m3["esito"]) == ("0", "0", "nessuna_fermata_nel_feed")
    feed = manifest["feeds"][0]
    assert feed["duplicati_scartati"] == 2 and feed["linee_non_bus_escluse"] == 1
    assert feed["fermate_nel_feed"] == 4 and feed["fermate_nei_27_comuni"] == 3   # X outside, parent skipped
    assert len(feed["sha256"]) == 64 and feed["feed_info"]["feed_version"] == "v1"
    assert manifest["publication_allowed"] is False and manifest["no_ranking"] is True
    assert "vero zero solo se il feed copre l'area" in manifest["zero_meaning"]
    assert manifest["esiti"]["nessuna_fermata_nel_feed"] == 1
    assert "povertà energetica" in manifest["label"]


def test_explicit_day_and_missing_service(tmp_path):
    with pytest.raises(ValueError, match="nessuna corsa autobus attiva"):
        run(tmp_path, day=date(2026, 1, 7))
    assert not (tmp_path / "out").exists()                 # no partial folder
    manifest = run(tmp_path, day=date(2026, 1, 21))
    assert manifest["definizione"]["scelta_del_giorno"] == "indicato con --giorno"


def test_day_outside_validity_is_blocked(tmp_path):
    with pytest.raises(ValueError, match="fuori dalla validità"):
        run(tmp_path, day=date(2027, 1, 13))


def test_nested_zip_and_two_feeds_flag_double_counting(tmp_path):
    one = gtfs(tmp_path / "one.zip", nested=True)
    two = gtfs(tmp_path / "two.zip")
    manifest = run(tmp_path, gtfs=[one, two])
    assert manifest["feeds"][0]["zip_interno"] == "GTFS_BUS_IT_PIE.zip"
    row = table(tmp_path)["001001"]
    assert (row["corse_giorno"], row["partenze_giorno"]) == ("14", "18") and row["possibile_doppio_conteggio"] == "True"
    assert len(list(csv.DictReader((tmp_path / "out" / freq.FEED_TABLE).open(encoding="utf-8")))) == 6


def test_calendar_helpers():
    assert freq.easter(2026) == date(2026, 4, 5)
    assert freq.holiday_reason(date(2026, 1, 6)) and freq.holiday_reason(date(2026, 4, 6))
    assert freq.holiday_reason(date(2026, 3, 11)) is None
    day, skipped = freq.pick_day(date(2025, 12, 22), date(2026, 12, 31))
    assert day == date(2026, 1, 7) and [s["giorno"] for s in skipped] == ["2025-12-24", "2025-12-31"]
    with pytest.raises(ValueError):
        freq.pick_day(date(2026, 7, 1), date(2026, 8, 31))


def test_missing_boundaries_or_files_block(tmp_path):
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("stops.txt", "stop_id\n")
    with pytest.raises(ValueError, match="obbligatori mancanti"):
        run(tmp_path, gtfs=[bad])
    with pytest.raises(ValueError, match="Confini"):
        freq.build(tmp_path / "x", gtfs=[gtfs(tmp_path / "f.zip")], boundaries=tmp_path / "nope.json",
                   registry=registry(tmp_path))


def test_preview_card_and_cli_wiring(tmp_path, capsys):
    from epah_diagnosis.online_previews_v0_5 import load_previews
    from epah_diagnosis import update_all_v0_5 as update
    fonti = tmp_path / "fonti"
    out = fonti / "frequenza-bus-20260102-000000"
    freq.build(out, gtfs=[gtfs(tmp_path / "f.zip")], boundaries=boundaries(tmp_path), registry=registry(tmp_path), now=NOW)
    previews = load_previews(fonti)
    items = {c: i[0] for c, i in previews["by_code"].items()}
    # Read through the generic "preview" block (no H28-specific dashboard code).
    assert items["001001"]["id"] == "H28" and items["001001"]["value"] == "0,50 corse/ora"
    assert not items["001001"]["flag"] and "7 corse in 14 ore (9 partenze dalle fermate)" in items["001001"]["detail"]
    assert items["001003"]["value"] == "" and items["001003"]["flag"] is True
    assert "non dimostra" in items["001003"]["note"] and "non vale zero" in items["001003"]["note"]
    assert "non misura la povertà energetica" in items["001001"]["note"]
    assert "frequenza-bus" in update.ONLINE_SOURCES
    assert "frequenza-bus" in cli._HELP_EPILOG


def test_cli_routes_to_the_module(capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["fonti", "frequenza-bus", "--help"])
    assert stop.value.code == 0
    assert "--gtfs" in capsys.readouterr().out


class _Response:
    def __init__(self, body: bytes):
        import io as _io
        self._stream = _io.BytesIO(body)

    def read(self, size=-1):
        return self._stream.read(size)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _zip_bytes():
    import io as _io
    import zipfile as _zip
    buffer = _io.BytesIO()
    with _zip.ZipFile(buffer, "w") as archive:
        archive.writestr("stops.txt", "stop_id,stop_name,stop_lat,stop_lon\n")
    return buffer.getvalue()


def test_regional_feed_is_resolved_via_odata_and_retried_on_html_401(tmp_path):
    import json as _json
    from epah_diagnosis import bus_frequency_v0_5 as freq
    api = freq.REGIONAL_FEED["api"]
    entity = api + "/DataEntities('abc')"
    attachment = "/api/X/attachment/1/1/GTFS_BUS_IT_PIE.zip"
    answers = {"zip": [b"<html>Error 401 Authentication required</html>", _zip_bytes()]}
    seen = []

    def opener(request, timeout=None):
        url = request.full_url
        seen.append(url)
        if url == api + "/DataEntities?$format=json":
            return _Response(_json.dumps({"d": {"results": [{"__metadata": {"uri": entity}}]}}).encode())
        if url == entity + "/Binaries?$format=json":
            return _Response(_json.dumps({"d": {"results": [
                {"filenameBinary": "GTFS_BUS_IT_PIE.zip", "urlDownloadBinary": attachment}]}}).encode())
        assert url == "https://api.smartdatanet.it" + attachment
        return _Response(answers["zip"].pop(0))

    waits = []
    target = tmp_path / "feed.zip"
    url = freq.download_regional(target, opener, sleep=waits.append)
    assert url.endswith("GTFS_BUS_IT_PIE.zip") and waits == [3.0]
    import zipfile as _zip
    assert _zip.is_zipfile(target)


def test_regional_feed_gives_up_after_repeated_non_zip(tmp_path):
    import pytest as _pytest
    from epah_diagnosis import bus_frequency_v0_5 as freq

    def opener(request, timeout=None):
        if "$format=json" in request.full_url:
            raise OSError("API giù")
        return _Response(b"\"Descrizione\";\"GTFS_BUS_IT_PIE\"\n")

    with _pytest.raises(ValueError, match="non è uno ZIP"):
        freq.download_regional(tmp_path / "feed.zip", opener, attempts=2, sleep=lambda s: None)


def test_h28_columns_keep_missing_as_missing(tmp_path):
    manifest = run(tmp_path)
    rows = table(tmp_path)
    assert manifest["preview"] == {"prefix": "frequenza-bus", "table": freq.TABLE, "year": "2026", "complete": True,
                                   "source": "feed.zip", "items": [freq.PREVIEW_ITEM]}
    assert rows["001001"]["H28_valore"] == "0,50 corse/ora" and rows["001001"]["H28_segnala"] == "False"
    assert rows["001002"]["H28_valore"] == "0,07 corse/ora"            # 1 departure in 14 hours
    assert rows["001001"]["H28_anno"] == manifest["definizione"]["giorno"]
    m3 = rows["001003"]                                                 # no stop in the feed
    assert m3["H28_valore"] == "" and m3["H28_segnala"] == "True" and "non vale zero" in m3["H28_nota"]
    assert m3["corse_giorno"] == "0"                                    # raw count kept for the expert
    assert list(rows["001001"])[:3] == ["codice_istat", "comune", "H28_valore"]


def test_h28_two_feeds_flag_possible_double_counting(tmp_path):
    run(tmp_path, gtfs=[gtfs(tmp_path / "one.zip"), gtfs(tmp_path / "two.zip")])
    row = table(tmp_path)["001001"]
    assert row["H28_valore"] == "1,00 corse/ora" and row["H28_segnala"] == "True"
    assert "possibile doppio conteggio" in row["H28_nota"]


def test_h28_is_decidable_and_enters_the_atlas_without_zeros(tmp_path):
    from epah_diagnosis import decisioni_indicatori_v0_5 as dec
    from epah_diagnosis.fonti_atlante_v0_6 import atlas_series
    assert dec.indicators()["frequenza-bus"] == "frequenza-bus"
    fonti = tmp_path / "fonti"
    freq.build(fonti / "frequenza-bus-20260102-000000", gtfs=[gtfs(tmp_path / "f.zip")],
               boundaries=boundaries(tmp_path), registry=registry(tmp_path), now=NOW)
    preview = dec.latest_preview(fonti, "frequenza-bus")
    assert preview is not None and preview.table == freq.TABLE
    register = tmp_path / "decisioni.json"
    register.write_text(json.dumps({"schema_version": dec.SCHEMA_VERSION, "scientific_approval": False,
                                    "decisioni": [{
        "indicatore": "frequenza-bus", "decisione": "approvato", "scelta": "", "voci_approvate": ["H28"],
        "atlante": True, "approvato_da": "Persona di prova", "ruolo": "manutentore", "data": "2026-12-14",
        "origine": "comando", "dati_verificati": {"cartella": preview.folder.name, "tabella_sha256": preview.sha256},
        "note": "", "limiti_aperti": []}]}), encoding="utf-8")
    names = {"001001": "Comune 001001", "001002": "Comune 001002", "001003": "Comune 001003"}
    indicators, values, evidence, missing = atlas_series(fonti, register, names)
    [h28] = [i for i in indicators if i["id"] == "H28"]
    assert h28["unit"] == "corse/ora" and h28["count"] == 2 and h28["family"] == "Servizi"
    assert values["H28"]["001001"]["value"] == pytest.approx(0.5)
    assert values["H28"]["001002"]["value"] == pytest.approx(0.07)
    assert "001003" not in values["H28"]                                 # missing, never zero
    assert evidence["H28"]["decision_fingerprint"] == "coincide"
    assert "H28" not in {m["id"] for m in missing}


def test_folders_without_preview_block_still_reach_the_dashboard_once(tmp_path):
    """Runs made before 2026-12-14 have no "preview" block: shown as before, never twice."""
    from epah_diagnosis.online_previews_v0_5 import load_previews
    fonti = tmp_path / "fonti"
    old = fonti / "frequenza-bus-20260101-000000"
    freq.build(old, gtfs=[gtfs(tmp_path / "f.zip")], boundaries=boundaries(tmp_path), registry=registry(tmp_path),
               now=NOW)
    manifest = json.loads((old / "manifest.json").read_text(encoding="utf-8"))
    del manifest["preview"]
    (old / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    [card] = [i for i in load_previews(fonti, None)["by_code"]["001001"] if i["id"] == "H28"]
    assert card["value"] == "7 partenze"                                 # legacy card
    freq.build(fonti / "frequenza-bus-20260102-000000", gtfs=[gtfs(tmp_path / "g.zip")],
               boundaries=boundaries(tmp_path), registry=registry(tmp_path), now=NOW)
    cards = [i for i in load_previews(fonti, None)["by_code"]["001001"] if i["id"] == "H28"]
    assert [c["value"] for c in cards] == ["0,50 corse/ora"]             # new block only, no duplicate


def _edit(source, target, name, change):
    with zipfile.ZipFile(source) as old, zipfile.ZipFile(target, "w") as new:
        for info in old.infolist():
            text = old.read(info).decode("utf-8")
            new.writestr(info.filename, change(text) if info.filename == name else text)
    return target


def test_trip_without_times_is_not_called_absence_of_service(tmp_path):
    # Only T11 can be boarded at C: without its time the Comune has no countable trip.
    feed = _edit(gtfs(tmp_path / "f.zip"), tmp_path / "blank.zip", "stop_times.txt",
                 lambda text: text.replace("T11,1,C,08:00:00,08:00:00,0", "T11,1,C,,,0"))
    manifest = run(tmp_path, gtfs=[feed])
    row = table(tmp_path)["001002"]
    assert row["esito"] == "corse_senza_orario" and row["H28_valore"] == "" and row["orari_mancanti"] == "1"
    assert "non è assenza di servizio" in row["H28_nota"] and manifest["esiti"]["corse_senza_orario"] == 1


def test_run_recomputes_on_the_feed_of_an_earlier_run(tmp_path, monkeypatch):
    def fetched(target, *args, **kw):
        gtfs(target)
        return "https://fonte.example/feed.zip"
    monkeypatch.setattr(freq, "download_regional", fetched)
    places = {"boundaries": boundaries(tmp_path), "registry": registry(tmp_path), "now": NOW}
    first = freq.build(tmp_path / "one", **places)
    again = freq.build(tmp_path / "two", run=tmp_path / "one", **places)
    assert again["tabella_sha256"] == first["tabella_sha256"]
    assert again["preview"]["source"] == freq.REGIONAL_FEED["name"]
    assert again["feeds"][0]["riuso_da"] == "one" and again["feeds"][0]["origine"] == first["feeds"][0]["origine"]
    (tmp_path / "one" / "raw" / freq.RAW_NAME).write_bytes(b"altro")
    with pytest.raises(ValueError, match="diverso da quello del suo manifest"):
        freq.build(tmp_path / "three", run=tmp_path / "one", **places)
