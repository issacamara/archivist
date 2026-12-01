"""deploy-prod.yml logic and structure (issue 22): HEAD^2, promotion, pins."""

import json
import re
import subprocess
from pathlib import Path

import pytest
import yaml

from scripts import deploy_prod as p

WORKFLOW = Path(".github/workflows/deploy-prod.yml")
DEV_WORKFLOW = Path(".github/workflows/deploy-dev.yml")
SHA = "a" * 40
DIGEST = "sha256:" + "a" * 64


def load(path=WORKFLOW):
    return yaml.safe_load(path.read_text())


def test_dev_commit_needs_a_merge_commit():
    assert p.dev_commit(lambda rev: SHA if rev == "HEAD^2" else None) == SHA
    for bad in (None, "", "HEAD^2", "abc123"):
        with pytest.raises(ValueError, match="merge commit"):
            p.dev_commit(lambda rev, bad=bad: bad)


def test_git_rev_parse_on_real_repos(tmp_path, monkeypatch):
    def git(*a):
        subprocess.run(  # noqa: S603
            ["git", "-c", "user.name=t", "-c", "user.email=t@e.com", *a],  # noqa: S607
            cwd=tmp_path,
            check=True,
            capture_output=True,
        )

    git("init", "-q", "-b", "main")
    git("commit", "-q", "--allow-empty", "-m", "a")
    monkeypatch.chdir(tmp_path)
    assert p.git_rev_parse("HEAD^2") is None  # not a merge
    git("checkout", "-q", "-b", "d")
    git("commit", "-q", "--allow-empty", "-m", "b")
    git("checkout", "-q", "main")
    git("commit", "-q", "--allow-empty", "-m", "c")
    git("merge", "-q", "--no-ff", "-m", "m", "d")
    assert p.dev_commit(p.git_rev_parse) == p.git_rev_parse("d")


def test_image_digest_and_same_digest():
    assert p.image_digest({"image_summary": {"digest": DIGEST}}) == DIGEST
    for bad in ({}, {"image_summary": {"digest": "latest"}}, {"image_summary": {}}):
        with pytest.raises(ValueError):
            p.image_digest(bad)
    p.same_digest(DIGEST, DIGEST)
    with pytest.raises(ValueError, match="differs"):
        p.same_digest(DIGEST, "sha256:" + "b" * 64)


def test_cli_exit_codes_and_outputs(tmp_path, monkeypatch, capsys):
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    f = tmp_path / "d.json"
    f.write_text(json.dumps({"image_summary": {"digest": DIGEST}}))
    assert p.main(["image-digest", str(f)]) == 0
    assert out.read_text() == f"digest={DIGEST}\n"
    assert p.main(["same-digest", DIGEST, "sha256:" + "b" * 64]) == 1
    assert "::error::" in capsys.readouterr().out
    f.write_text("{}")
    assert p.main(["image-digest", str(f)]) == 1


def test_config_names_the_prod_variables(monkeypatch, tmp_path, capsys):
    out = tmp_path / "out"
    monkeypatch.setenv("GITHUB_OUTPUT", str(out))
    for n in p.REQUIRED_VARS:
        monkeypatch.delenv(n, raising=False)
    assert p.main(["check-config"]) == 0
    err = capsys.readouterr().err
    for n in (
        "PROD_GCP_WIF_PROVIDER",
        "PROD_GCP_DEPLOYER_SA",
        "PROD_GCP_PROJECT_ID",
        "PROD_OWNER_EMAIL",
        "DEV_GCP_PROJECT_ID",
    ):
        assert n in err
    assert "configured=false" in out.read_text() and "deploy=false" in out.read_text()


def test_workflow_triggers_branch_guard_and_least_privilege():
    wf = load()
    on = wf.get("on") or wf[True]
    assert on["push"]["branches"] == ["main"] and "workflow_dispatch" in on
    assert wf["permissions"] == {"contents": "read"}
    assert list(wf["jobs"]) == ["deploy"]
    job = wf["jobs"]["deploy"]
    assert job["if"] == "github.ref == 'refs/heads/main'"
    assert job["permissions"] == {"contents": "read", "id-token": "write"}
    assert job["environment"] == "prod"
    assert wf["concurrency"]["cancel-in-progress"] is False


def test_workflow_actions_pinned_like_dev_and_no_inline_expressions_in_run():
    steps = load()["jobs"]["deploy"]["steps"]
    dev_pins = {
        s["uses"] for s in load(DEV_WORKFLOW)["jobs"]["deploy"]["steps"] if "uses" in s
    }
    for s in steps:
        if "uses" in s:
            assert len(s["uses"].split("@")[1]) == 40, s["uses"]
            assert s["uses"] in dev_pins  # same SHAs as the verified dev workflow
        if "run" in s:
            assert "${{" not in s["run"], s.get("name")


def test_nothing_precedes_checkout_and_resolve_precedes_every_gcp_step():
    steps = load()["jobs"]["deploy"]["steps"]
    assert steps[0]["uses"].startswith("actions/checkout@")
    assert steps[0]["with"]["fetch-depth"] == 2
    assert steps[0]["with"]["persist-credentials"] is False
    assert steps[1]["id"] == "dev" and "dev-commit" in steps[1]["run"]
    assert "if" not in steps[1]


def test_workflow_never_builds_and_uses_prod_variables_only():
    text = WORKFLOW.read_text()
    assert not re.search(r"buildx build|docker build\b", text)
    assert "imagetools create" in text
    for n in ("WIF_PROVIDER", "DEPLOYER_SA", "PROJECT_ID", "OWNER_EMAIL"):
        assert f"vars.PROD_GCP_{n}" in text or f"vars.PROD_{n}" in text
    assert (
        "vars.DEV_GCP_WIF_PROVIDER" not in text
        and "vars.DEV_GCP_DEPLOYER_SA" not in text
    )
    assert "backend.hcl" in text and "TF_ENV: prod" in text
