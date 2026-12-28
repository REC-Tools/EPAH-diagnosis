from __future__ import annotations

import re
from pathlib import Path

WORKFLOWS = sorted((Path(__file__).resolve().parents[1] / ".github" / "workflows").glob("*.y*ml"))
USES = re.compile(r"^\s*(?:-\s+)?uses:\s*(\S+)(.*)$", re.MULTILINE)


def test_actions_are_pinned_to_a_commit_with_the_version_in_a_comment():
    found = [(path.name, *match) for path in WORKFLOWS
             for match in USES.findall(path.read_text(encoding="utf-8"))]
    assert found
    loose = [item for item in found if not item[1].startswith("./")
             and not (re.search(r"@[0-9a-f]{40}$", item[1]) and re.match(r"\s+# v\d", item[2]))]
    assert loose == []


def test_public_logs_do_not_show_the_full_reviewer_output():
    for path in WORKFLOWS:
        assert "show_full_output: true" not in path.read_text(encoding="utf-8"), path.name
