"""Synthetic orchestration regressions; no territorial approval is exercised."""
from dataclasses import replace
from functools import partial
from datetime import datetime
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from epah_diagnosis import review_workflow_v0_4 as workflow
from epah_diagnosis.atlas_registry_v0_6 import core_ids, open_ids
from epah_diagnosis.review_workflow_v0_4 import CANDIDATES, ReviewInputs, make_plan, run


def setup(tmp_path, complete=True):
    root = tmp_path / "checkout"
    (root / "scripts").mkdir(parents=True)
    for name in ("build_v0_4_visual_atlas.py", "build_v0_4_review_pack.py",
                 "build_v0_4_output_hub.py", "audit_v0_4_output_quality.py"):
        (root / "scripts" / name).write_text("# synthetic reviewed command\n")
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "pilot").mkdir()
    for name in ("registry.csv", "release.json", "h47.zip"):
        (sources / name).write_text("synthetic")
    optional = {}
    if complete:
        for name in CANDIDATES:
            path = sources / name
            if name.endswith("_dir"):
                path.mkdir()
            else:
                path.write_text("synthetic")
            optional[name] = path
    inputs = ReviewInputs(sources / "pilot", sources / "registry.csv", sources / "release.json", **optional)
    return root, inputs, tmp_path / "new-run"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def successful_runner(target, *, incomplete=False, bad_audit=False, ids=None, evidence=None):
    # Registry IDs (config/atlas_indicators.json): the contract now checks them.
    ids = list(core_ids()) if ids is None else ids
    def runner(command, **kwargs):
        script = Path(command[2]).name
        if script == "build_v0_4_visual_atlas.py":
            write(target / "atlas/atlas_manifest.json", {
                "synthetic_fixture": True, "status": "technical_draft_do_not_publish",
                "municipalities": 27, "indicator_slots": len(ids), "publication_allowed": False,
                "indicators_available": ids[:-1] if incomplete else ids,
                "indicators_pending": ids[-1:] if incomplete else [],
                **({"input_evidence": evidence} if evidence else {}),
            })
        elif script == "build_v0_4_review_pack.py":
            (target / "review").mkdir()
            (target / "review/observations.csv").write_bytes(b"")
            write(target / "review/manifest.json", {
                "synthetic_fixture": True, "outputs_sha256": {"observations.csv": hashlib.sha256(b"").hexdigest()}})
        elif script == "build_v0_4_output_hub.py":
            write(target / "hub/manifest.json", {"synthetic_fixture": True})
        else:
            pack = "--pack" in command
            write(target / "qa" / ("pack.json" if pack else "hub.json"), {
                "status": "failed" if bad_audit else ("technical_output_consistency_passed" if pack
                                                       else "technical_bundle_consistency_passed"),
                "scientific_approval": False, "publication_allowed": False,
            })
        return SimpleNamespace(returncode=0)
    return runner


def test_plan_is_read_only_and_preserves_candidate_count_inputs(tmp_path):
    root, inputs, target = setup(tmp_path)
    plan = make_plan(inputs, target, root=root)
    assert not target.exists() and plan["can_run"]
    assert plan["network_download"] is plan["scientific_approval"] is False
    atlas, review = [s["command"] for s in plan["steps"][:2]]
    for name in CANDIDATES[:3]:
        flag = "--" + name.replace("_", "-")
        assert atlas[atlas.index(flag) + 1] == review[review.index(flag) + 1]
    assert [s["name"] for s in plan["steps"]] == ["atlas", "review", "hub", "audit_pack", "audit_hub"]


def test_incomplete_run_requires_explicit_opt_in_before_any_write(tmp_path):
    root, inputs, target = setup(tmp_path, complete=False)
    assert not make_plan(inputs, target, root=root)["can_run"]
    with pytest.raises(ValueError, match="Incomplete"):
        run(inputs, target, root=root)
    assert not target.exists()


def test_review_with_absences_cannot_be_reported_as_complete(tmp_path):
    root, inputs, target = setup(tmp_path, complete=False)
    receipt = run(inputs, target, root=root, allow_incomplete=True,
                  runner=successful_runner(target, incomplete=True))
    assert receipt["status"] == "technical_review_incomplete"
    assert datetime.fromisoformat(receipt["created_at"]).tzinfo is not None
    assert receipt["complete_snapshot"] is receipt["scientific_approval"] is False
    assert len(receipt["artifacts_sha256"]) == 6
    assert (target / "valori_citabili.csv").is_file()


def test_successful_snapshot_is_still_not_scientifically_approved(tmp_path):
    root, inputs, target = setup(tmp_path)
    receipt = run(inputs, target, root=root, runner=successful_runner(target))
    assert receipt["status"] == "technical_review_ready" and receipt["complete_snapshot"]
    assert receipt["publication_allowed"] is receipt["scientific_approval"] is False
    assert receipt["visual_review_completed"] is False
    assert "active_step" not in receipt and "failed_step" not in receipt


def test_failure_stops_the_chain_and_retains_logs_and_receipt(tmp_path):
    root, inputs, target = setup(tmp_path)
    calls = []
    def fail(command, **kwargs):
        calls.append(command)
        kwargs["stdout"].write("synthetic input gate failure")
        return SimpleNamespace(returncode=2)
    with pytest.raises(RuntimeError, match="atlas failed"):
        run(inputs, target, root=root, runner=fail)
    assert len(calls) == 1
    assert json.loads((target / "run.json").read_text())["status"] == "failed"
    assert "synthetic input gate" in (target / "logs/atlas.log").read_text()
    assert not (target / "review").exists()
    receipt = json.loads((target / "run.json").read_text())
    assert receipt["failed_step"] == "atlas" and "active_step" not in receipt


@pytest.mark.parametrize("failure", [KeyboardInterrupt, OSError])
def test_interrupted_or_unstarted_stage_retains_a_terminal_receipt(tmp_path, failure):
    root, inputs, target = setup(tmp_path)
    complete_step = successful_runner(target)
    calls = []

    def stop_after_atlas(command, **kwargs):
        calls.append(Path(command[2]).name)
        if len(calls) == 1:
            return complete_step(command, **kwargs)
        running = json.loads((target / "run.json").read_text())
        assert running["status"] == "running" and running["active_step"] == "review"
        kwargs["stdout"].write("synthetic interrupted or unavailable subprocess")
        raise failure("synthetic interruption")

    with pytest.raises(failure, match="synthetic interruption"):
        run(inputs, target, root=root, runner=stop_after_atlas)
    receipt = json.loads((target / "run.json").read_text())
    assert receipt["status"] == "failed" and receipt["failed_step"] == "review"
    assert receipt["error"] == f"{failure.__name__}: synthetic interruption"
    assert receipt["steps"] == [{"name": "atlas", "exit_code": 0}]
    assert "active_step" not in receipt and not receipt.get("complete_snapshot")
    assert receipt["scientific_approval"] is receipt["publication_allowed"] is False
    assert calls == ["build_v0_4_visual_atlas.py", "build_v0_4_review_pack.py"]
    assert "synthetic interrupted" in (target / "logs/review.log").read_text()
    assert not (target / "hub").exists()


def test_zero_exit_code_cannot_hide_unsuccessful_audit(tmp_path):
    root, inputs, target = setup(tmp_path)
    with pytest.raises(ValueError, match="unsuccessful independent audit"):
        run(inputs, target, root=root, runner=successful_runner(target, bad_audit=True))
    assert json.loads((target / "run.json").read_text())["status"] == "failed"


def test_full_request_rejects_observations_missing_despite_supplied_directories(tmp_path):
    root, inputs, target = setup(tmp_path)
    with pytest.raises(ValueError, match="Missing indicator observations"):
        run(inputs, target, root=root, runner=successful_runner(target, incomplete=True))


def test_prior_run_is_never_touched(tmp_path):
    root, inputs, target = setup(tmp_path)
    target.mkdir()
    (target / "prior.txt").write_bytes(b"keep")
    with pytest.raises(FileExistsError):
        run(inputs, target, root=root)
    assert (target / "prior.txt").read_bytes() == b"keep"


def test_protected_output_and_source_overlap_are_rejected(tmp_path):
    root, inputs, _ = setup(tmp_path)
    with pytest.raises(ValueError, match="protected"):
        make_plan(inputs, root / "data/new", root=root)
    with pytest.raises(ValueError, match="overlap"):
        make_plan(inputs, inputs.bundle / "new", root=root)


def test_climate_pair_is_not_silently_separated(tmp_path):
    root, inputs, target = setup(tmp_path)
    with pytest.raises(ValueError, match="H03 and H04 together"):
        make_plan(replace(inputs, h04_dir=None), target, root=root, allow_incomplete=True)


def test_run_contract_accepts_core_plus_registry_open_indicators(tmp_path):
    root, inputs, target = setup(tmp_path)
    extra = ["APE_A", "CIT01"]
    assert all(i in open_ids() for i in extra)
    receipt = run(inputs, target, root=root,
                  runner=successful_runner(target, ids=list(core_ids()) + extra))
    assert receipt["status"] == "technical_review_ready"
    assert receipt["indicators_available"][-2:] == extra


@pytest.mark.parametrize("ids", [
    lambda: list(core_ids())[:-1],                       # incomplete core
    lambda: list(core_ids()) + ["NON_NEL_REGISTRO"],     # unknown ID
    lambda: list(core_ids()) + ["APE_A", "APE_A"],       # repeated ID
])
def test_run_contract_rejects_ids_outside_the_registry(tmp_path, ids):
    root, inputs, target = setup(tmp_path)
    with pytest.raises(ValueError, match="config/atlas_indicators.json"):
        run(inputs, target, root=root, runner=successful_runner(target, ids=ids()))
    assert json.loads((target / "run.json").read_text())["status"] == "failed"


def test_fonti_dir_reaches_only_the_atlas_step_and_is_not_a_missing_candidate(tmp_path):
    root, inputs, target = setup(tmp_path)
    plain = make_plan(inputs, target, root=root)
    assert all("--fonti-dir" not in step["command"] for step in plain["steps"])
    fonti = tmp_path / "fonti"
    fonti.mkdir()
    plan = make_plan(replace(inputs, fonti_dir=fonti), target, root=root)
    atlas = plan["steps"][0]["command"]
    assert atlas[atlas.index("--fonti-dir") + 1] == str(fonti.resolve())
    assert all("--fonti-dir" not in step["command"] for step in plan["steps"][1:])
    assert plan["missing_candidate_arguments"] == [] and plan["inputs"]["fonti_dir"] == str(fonti.resolve())
    with pytest.raises(ValueError, match="fonti_dir"):
        make_plan(replace(inputs, fonti_dir=tmp_path / "assente"), target, root=root)


def test_outputs_run_tells_the_maintainer_which_fingerprint_to_register(tmp_path, monkeypatch, capsys):
    root, inputs, target = setup(tmp_path)
    evidence = {"CIT01": {"command": "epah fonti impianti-termici", "decision_fingerprint": "non_registrata",
                          "decision": {"scelta": "", "voci_approvate": [], "ruolo": "manutentore"}}}
    monkeypatch.setattr(workflow.subprocess, "run", successful_runner(target, evidence=evidence))
    monkeypatch.setattr(workflow, "make_plan", partial(make_plan, root=root))
    monkeypatch.setattr(workflow, "run", partial(run, root=root))
    monkeypatch.setattr(workflow, "load_inputs_file", lambda path: (inputs, {"kind": "synthetic"}))
    code = workflow.main(["run", "--inputs-file", "x.json", "--out-dir", str(target), "--allow-incomplete"])
    shown = capsys.readouterr()
    assert code == 0
    assert json.loads(shown.out)["scientific_approval"] is False  # stdout stays pure JSON
    assert "epah decisioni approva impianti-termici" in shown.err


def test_atlas_command_prints_the_fingerprint_reminder_on_stderr(tmp_path, monkeypatch, capsys):
    """The atlas stage runs as its own script: its reminder must not crash after the build."""
    from epah_diagnosis import visual_atlas_v0_4 as atlas

    evidence = {"CIT01": {"command": "epah fonti impianti-termici", "decision_fingerprint": "non_registrata",
                          "decision": {"scelta": "", "voci_approvate": [], "ruolo": "manutentore"}}}

    def fake_build(bundle, out_dir, **options):
        out_dir.mkdir()
        (out_dir / "atlas_manifest.json").write_text(json.dumps({"input_evidence": evidence}), encoding="utf-8")
        return out_dir

    monkeypatch.setattr(atlas, "build", fake_build)
    assert atlas.main(["--out-dir", str(tmp_path / "atlas")]) == 0
    assert "epah decisioni approva impianti-termici" in capsys.readouterr().err
