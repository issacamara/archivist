"""deploy-dev.yml logic: guard, digest, revision, smoke, structure (issue 21)."""

import json
from pathlib import Path

import pytest
import yaml

from scripts import deploy_dev as d

SHA = "sha256:" + "a" * 64
REG = "europe-west1-docker.pkg.dev/dev-archivist/archivist/archivist"
WORKFLOW = Path(".github/workflows/deploy-dev.yml")


def plan(*changes):
    return {
        "resource_changes": [
            {"address": f"{t}.x", "type": t, "change": {"actions": a}}
            for t, a in changes
        ]
    }


@pytest.mark.parametrize(
    "actions", [["delete"], ["delete", "create"], ["create", "delete"]]
)
@pytest.mark.parametrize("rtype", d.PROTECTED_TYPES)
def test_guard_blocks_destroy_and_replace_of_protected(rtype, actions):
    assert d.protected_destroys(plan((rtype, actions))) == [f"{rtype}.x"]


def test_guard_allows_other_changes_and_protected_updates():
    p = plan(
        ("google_storage_bucket", ["update"]),
        ("google_firestore_database", ["no-op"]),
        ("google_cloud_run_v2_service", ["delete", "create"]),
        ("google_storage_bucket", ["create"]),
    )
    assert d.protected_destroys(p) == []
    assert d.protected_destroys({}) == []


def test_guard_cli_exit_codes(tmp_path):
    bad, ok = tmp_path / "bad.json", tmp_path / "ok.json"
    bad.write_text(json.dumps(plan(("google_firestore_database", ["delete"]))))
    ok.write_text(json.dumps(plan(("google_cloud_run_v2_service", ["update"]))))
    assert d.main(["guard-plan", str(bad)]) == 1
    assert d.main(["guard-plan", str(ok)]) == 0


def test_parse_digest():
    assert d.parse_digest({"containerimage.digest": SHA}) == SHA
    for bad in (
        {},
        {"containerimage.digest": "sha256:abc"},
        {"containerimage.digest": "latest"},
    ):
        with pytest.raises(ValueError):
            d.parse_digest(bad)


def test_config_missing():
    full = dict.fromkeys(d.REQUIRED_VARS, "x")
    assert d.config_missing(full) == []
    assert d.config_missing({**full, "GCP_PROJECT_ID": ""}) == ["GCP_PROJECT_ID"]
    assert d.config_missing({}) == list(d.REQUIRED_VARS)


def service(image=REG + "@" + SHA, traffic=None, env=None):
    return {
        "spec": {
            "template": {"spec": {"containers": [{"image": image, "env": env or []}]}}
        },
        "status": {"traffic": traffic or []},
    }


def test_serving_revision_and_candidate_url():
    s = service(
        traffic=[
            {"revisionName": "archivist-00002", "percent": 100},
            {
                "revisionName": "archivist-00003",
                "tag": "cand-abc1234",
                "url": "https://cand---x.run.app",
            },
        ]
    )
    assert d.serving_revision(s) == "archivist-00002"
    assert d.candidate_url(s, "cand-abc1234") == "https://cand---x.run.app"
    with pytest.raises(ValueError):
        d.candidate_url(s, "cand-other")
    with pytest.raises(ValueError):
        d.serving_revision(service())


def test_first_deploy_detects_placeholder_image():
    assert d.is_first_deploy(service(image=d.PLACEHOLDER_IMAGE), REG)
    assert not d.is_first_deploy(service(), REG)


def test_model_ids():
    env = [{"name": "PRIMARY_MODEL_ID", "value": "m1"}, {"name": "OTHER", "value": "z"}]
    assert d.model_ids(service(env=env)) == {"PRIMARY_MODEL_ID": "m1"}


# Smoke (AC-2): any failure makes the CLI exit 1, which fails the workflow.

HEALTH = (
    200,
    "application/json",
    json.dumps({"status": "ok", "index_version": "v1", "build": "abc"}),
)
HTML = (200, "text/html; charset=utf-8", '<div id="root"></div>')
ENTRIES = (200, "application/json", "[]")
ASK = (200, "application/json", json.dumps({"status": "no_passage"}))


def fetcher(**override):
    routes = {
        "/": HTML,
        "/healthz": HEALTH,
        "/api/entries": ENTRIES,
        "/api/ask": ASK,
        **override,
    }
    return lambda method, path, body: routes[path]


def test_smoke_passes():
    assert d.smoke(fetcher(), False) == ([], [])


@pytest.mark.parametrize(
    "override",
    [
        {"/": (200, "text/html", "<html>sign in</html>")},
        {"/": (302, "text/html", "")},
        {"/healthz": (503, "application/json", "{}")},
        {"/healthz": (200, "application/json", json.dumps({"status": "ok"}))},
        {"/api/entries": (403, "application/json", "{}")},
        {"/api/ask": (500, "application/json", "{}")},
        {"/api/ask": (200, "application/json", json.dumps({"status": "bogus"}))},
        {"/api/ask": (503, "application/json", json.dumps({"error": "not_ready"}))},
    ],
)
def test_smoke_fails_on_each_bad_response(override):
    fails, _ = d.smoke(fetcher(**override), False)
    assert fails


def test_busy_is_a_warning_not_a_failure():
    busy = (503, "application/json", json.dumps({"error": "busy"}))
    fails, warns = d.smoke(fetcher(**{"/api/ask": busy}), False)
    assert fails == [] and len(warns) == 1


def test_first_deploy_503_exception_only_when_flagged():
    over = {
        "/healthz": (503, "application/json", "{}"),
        "/api/ask": (503, "application/json", json.dumps({"error": "not_ready"})),
    }
    fails, warns = d.smoke(fetcher(**over), True)
    assert fails == [] and len(warns) == 2
    assert d.smoke(fetcher(**over), False)[0]


def test_smoke_cli_needs_token_and_https(monkeypatch):
    monkeypatch.delenv("SMOKE_TOKEN", raising=False)
    assert d.main(["smoke", "https://x.run.app"]) == 2
    monkeypatch.setenv("SMOKE_TOKEN", "t")
    assert d.main(["smoke", "http://x.run.app"]) == 2


# Workflow structure (AC-4): federation, pins, no expression injection.


def load():
    return yaml.safe_load(WORKFLOW.read_text())


def test_workflow_triggers_and_least_privilege():
    wf = load()
    on = wf.get("on") or wf[True]
    assert on["push"]["branches"] == ["development"] and "workflow_dispatch" in on
    assert wf["permissions"] == {"contents": "read"}
    assert list(wf["jobs"]) == ["deploy"]
    assert wf["jobs"]["deploy"]["permissions"] == {
        "contents": "read",
        "id-token": "write",
    }
    assert wf["concurrency"]["cancel-in-progress"] is False


def test_workflow_actions_pinned_and_no_inline_expressions_in_run():
    steps = load()["jobs"]["deploy"]["steps"]
    for s in steps:
        if "uses" in s:
            assert len(s["uses"].split("@")[1]) == 40, s["uses"]
        if "run" in s:
            assert "${{" not in s["run"], s.get("name")
