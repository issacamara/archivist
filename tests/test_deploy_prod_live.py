"""deploy-prod.yml live path, offline.

Runs the workflow's real run blocks in step order with stub gcloud, terraform
and docker (real git, jq and scripts/deploy_*.py) in a workspace that is a real
git repository. Blocks are parsed from the YAML, so a change in workflow
behaviour fails these tests. Only the first real production run can verify GCP.
"""

import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from tests.test_deploy_dev_live import (
    FIRST_ROUTES,
    OK_ROUTES,
    PLACEHOLDER,
    PY_STUB,
    _cond,
    _expr,
)

ROOT = Path(__file__).resolve().parent.parent
STUBS = Path(__file__).parent / "deploy_stubs"
WORKFLOW = ROOT / ".github/workflows/deploy-prod.yml"
REPO = "europe-west1-docker.pkg.dev/prod-archivist/archivist/archivist"
PREV = "archivist-00001-aaa"
NEW = "archivist-00002-bbb"
DIGEST = "sha256:" + "a" * 64
VARS = {
    "PROD_GCP_WIF_PROVIDER": "projects/2/locations/global/workloadIdentityPools/p",
    "PROD_GCP_DEPLOYER_SA": "deployer@prod-archivist.iam.gserviceaccount.com",
    "PROD_GCP_PROJECT_ID": "prod-archivist",
    "PROD_OWNER_EMAIL": "owner@example.com",
    "DEV_GCP_PROJECT_ID": "dev-archivist",
    "PROD_IAP_OAUTH_CLIENT_ID": "123-abc.apps.googleusercontent.com",
    "PROD_SECRETS_READY": "true",
    "PROD_TF_EXTRA_VARS": "",
}
pytestmark = pytest.mark.skipif(
    shutil.which("jq") is None or shutil.which("git") is None,
    reason="jq and git are required",
)


def git(ws, *args):
    env = {
        **os.environ,
        "GIT_AUTHOR_NAME": "t",
        "GIT_AUTHOR_EMAIL": "t@example.com",
        "GIT_COMMITTER_NAME": "t",
        "GIT_COMMITTER_EMAIL": "t@example.com",
    }
    return subprocess.run(  # noqa: S603
        ["git", *args],  # noqa: S607
        cwd=ws,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    ).stdout.strip()


def make_repo(ws, merge):
    ws.mkdir(parents=True, exist_ok=True)
    git(ws, "init", "-q", "-b", "main")
    git(ws, "commit", "-q", "--allow-empty", "-m", "base")
    git(ws, "checkout", "-q", "-b", "dev")
    git(ws, "commit", "-q", "--allow-empty", "-m", "dev work")
    dev = git(ws, "rev-parse", "HEAD")
    git(ws, "checkout", "-q", "main")
    if merge:
        git(ws, "commit", "-q", "--allow-empty", "-m", "main only")
        git(ws, "merge", "-q", "--no-ff", "-m", "promote", "dev")
    else:
        git(ws, "merge", "-q", "--squash", "dev")
        git(ws, "commit", "-q", "--allow-empty", "-m", "squashed")
    return dev


def run_workflow(tmp_path, **sc):
    job = yaml.safe_load(WORKFLOW.read_text())["jobs"]["deploy"]
    runner_temp, state, bindir, ws = (
        tmp_path / n for n in ("rt", "state", "bin", "ws")
    )
    for d in (runner_temp, state, bindir):
        d.mkdir(parents=True)
    dev_commit = make_repo(ws, sc.get("merge", True))
    shutil.copytree(
        ROOT / "scripts", ws / "scripts", ignore=shutil.ignore_patterns("__pycache__")
    )
    shutil.copytree(ROOT / "infra/app/env", ws / "infra/app/env")
    for n in ("gcloud", "terraform", "docker"):
        shutil.copy(STUBS / n, bindir / n)
    (bindir / "python3").write_text(PY_STUB)
    for f in bindir.iterdir():
        f.chmod(0o755)
    calls, summary = tmp_path / "calls.log", tmp_path / "summary.md"
    calls.write_text("")
    summary.write_text("")

    serving = sc.get("serving", PLACEHOLDER)
    svc = {
        "spec": {"template": {"spec": {"containers": [{"image": serving, "env": []}]}}},
        "status": {
            "latestCreatedRevisionName": PREV,
            "traffic": [{"revisionName": PREV, "percent": 100, "latestRevision": True}],
        },
        "revision_images": {PREV: serving},
    }
    (state / "service.json").write_text(json.dumps(svc))
    (state / "scenario.json").write_text(json.dumps({"routes": OK_ROUTES, **sc}))
    if "plan" in sc:
        (state / "plan.json").write_text(json.dumps(sc["plan"]))

    vars_ = {**VARS, **sc.get("vars", {})}
    for k in sc.get("unset", []):
        vars_.pop(k, None)
    ctx = {"steps": {}, "env": {}}
    jobenv = {k: _expr(v, vars_, ctx) for k, v in job["env"].items()}
    ctx["env"] = jobenv
    ref = sc.get("ref", "refs/heads/main")
    result = {"ran": [], "failed": False, "dev_commit": dev_commit}
    if not _cond(job.get("if"), ctx, False, ref):
        result["skipped_job"] = True
        return result
    failed = False
    for i, step in enumerate(job["steps"]):
        name = step.get("name") or step["uses"].split("@")[0]
        sid = step.get("id")
        if not _cond(step.get("if"), ctx, failed, ref):
            if sid:
                ctx["steps"][sid] = {"outcome": "skipped", "outputs": {}}
            continue
        out = tmp_path / f"out-{i}"
        out.write_text("")
        outputs, rc = {}, 0
        if "uses" in step:
            with_ = step.get("with", {})
            if with_.get("token_format") == "id_token":
                rc = 1 if sc.get("fail_idtoken") else 0
                outputs["id_token"] = "FAKE.ID.TOKEN"  # noqa: S105
        else:
            env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}", **jobenv}
            env.update(
                {k: _expr(v, vars_, ctx) for k, v in (step.get("env") or {}).items()}
            )
            env.update(
                RUNNER_TEMP=str(runner_temp),
                GITHUB_OUTPUT=str(out),
                GITHUB_STEP_SUMMARY=str(summary),
                GITHUB_WORKSPACE=str(ws),
                GITHUB_SHA=git(ws, "rev-parse", "HEAD"),
                SIM_STATE=str(state),
                SIM_CALLS=str(calls),
                SIM_REPO_ROOT=str(ROOT),
            )
            p = subprocess.run(  # noqa: S603
                [shutil.which("bash"), "-e", "-c", step["run"]],
                cwd=ws / step.get("working-directory", "."),
                env=env,
                capture_output=True,
                text=True,
            )
            rc = p.returncode
            result.setdefault("output", {})[name] = p.stdout + p.stderr
        for line in out.read_text().splitlines():
            k, _, v = line.partition("=")
            outputs[k] = v
        result["ran"].append((name, rc))
        ctx["steps"][sid or f"_{i}"] = {
            "outcome": "failure" if rc else "success",
            "outputs": outputs,
        }
        failed = failed or bool(rc)
    result["failed"] = failed
    result["calls"] = calls.read_text()
    result["traffic"] = json.loads((state / "service.json").read_text())["status"][
        "traffic"
    ]
    result["summary"] = summary.read_text()
    result["steps"] = ctx["steps"]
    return result


def serving_revision(r):
    return max(r["traffic"], key=lambda t: t["percent"])["revisionName"]


def ran(r, name):
    return any(n.startswith(name) for n, _ in r["ran"])


OURS = REPO + "@sha256:" + "d" * 64


def test_promotion_copies_the_dev_digest_and_never_builds(tmp_path):
    r = run_workflow(tmp_path, serving=OURS)
    assert not r["failed"] and serving_revision(r) == NEW
    c = r["calls"]
    tag = f"{REPO}:sha-{r['dev_commit']}"
    assert (
        f"docker buildx imagetools create --prefer-index=false --tag {tag} "
        f"europe-west1-docker.pkg.dev/dev-archivist/archivist/archivist@{DIGEST}"
    ) in c
    assert "buildx build" not in c
    assert f"--image {REPO}@{DIGEST}" in c  # AC-2: deployed digest == dev digest
    assert f"run jobs update archivist-ingest --image {REPO}@{DIGEST}" in c
    assert "-backend-config=env/prod.backend.hcl" in c
    assert "--project prod-archivist" in c and '"environment": "prod"' not in c
    for needle in (r["dev_commit"], "a" * 64, NEW, PREV, "| Traffic shift | success |"):
        assert needle in r["summary"]
    assert r["steps"]["dev"]["outputs"]["dev_commit"] == r["dev_commit"]


def test_non_merge_push_fails_before_any_deploy_step(tmp_path):
    r = run_workflow(tmp_path, merge=False)
    assert r["failed"]
    assert r["ran"] == [
        ("actions/checkout", 0),
        ("Resolve development commit (HEAD^2)", 1),
    ]
    assert r["calls"] == ""
    assert "merge commit" in r["output"]["Resolve development commit (HEAD^2)"]


def test_tfvars_name_prod_environment_and_project(tmp_path):
    run_workflow(tmp_path, vars={"PROD_TF_EXTRA_VARS": '{"primary_model_id":"m1"}'})
    seen = json.loads((tmp_path / "state/tfvars_seen.json").read_text())
    assert seen["environment"] == "prod" and seen["project_id"] == "prod-archivist"
    assert seen["secrets_ready"] is True and seen["primary_model_id"] == "m1"


def test_missing_dev_image_fails_before_apply(tmp_path):
    r = run_workflow(tmp_path, dev_missing=True)
    assert r["failed"] and not ran(r, "Terraform") and "terraform" not in r["calls"]


@pytest.mark.parametrize(
    "sc", [{"copied_digest": "sha256:" + "b" * 64}, {"fail": "copy"}]
)
def test_digest_mismatch_or_copy_failure_deploys_nothing(tmp_path, sc):
    r = run_workflow(tmp_path, serving=OURS, **sc)
    assert (
        r["failed"]
        and not ran(r, "Deploy candidate")
        and "run deploy" not in r["calls"]
    )
    assert serving_revision(r) == PREV


def test_first_deploy_503_accepted_only_for_placeholder_serving_revision(tmp_path):
    r = run_workflow(tmp_path, routes=FIRST_ROUTES)
    assert not r["failed"] and serving_revision(r) == NEW and "flag=True" in r["calls"]
    r = run_workflow(tmp_path / "strict", routes=FIRST_ROUTES, serving=OURS)
    assert r["failed"] and not ran(r, "Shift") and serving_revision(r) == PREV
    assert "flag=False" in r["calls"]


@pytest.mark.parametrize(
    "sc",
    [
        {"routes": {**OK_ROUTES, "/api/entries": [500, "application/json", "{}"]}},
        {"routes": {k: [302, "", "accounts.google.com"] for k in OK_ROUTES}},
        {"fail_idtoken": True},
        {"unauth": [200, "text/html", '<div id="root">']},
    ],
)
def test_smoke_failure_skips_shift_and_keeps_previous_revision(tmp_path, sc):
    r = run_workflow(tmp_path, serving=OURS, **sc)
    assert r["failed"] and not ran(r, "Shift") and not ran(r, "Roll back")
    assert serving_revision(r) == PREV and "jobs update" not in r["calls"]
    assert "| Traffic shift | skipped |" in r["summary"]


@pytest.mark.parametrize("fail", ["jobs", "shift_first"])
def test_shift_failure_rolls_back_to_previous_revision(tmp_path, fail):
    r = run_workflow(tmp_path, fail=fail, serving=OURS)
    assert r["failed"] and ran(r, "Roll back") and serving_revision(r) == PREV


@pytest.mark.parametrize(
    "rtype", ["google_firestore_database", "google_storage_bucket"]
)
def test_destroy_guard_blocks_apply_and_promotion(tmp_path, rtype):
    plan = {
        "resource_changes": [
            {
                "address": rtype + ".x",
                "type": rtype,
                "change": {"actions": ["delete", "create"]},
            }
        ]
    }
    r = run_workflow(tmp_path, plan=plan)
    assert (
        r["failed"]
        and not ran(r, "Terraform apply")
        and "terraform apply" not in r["calls"]
    )
    assert "imagetools" not in r["calls"] and "run deploy" not in r["calls"]


@pytest.mark.parametrize(
    "vars_",
    [
        {"PROD_SECRETS_READY": "false"},
        {"PROD_SECRETS_READY": ""},
        {"PROD_IAP_OAUTH_CLIENT_ID": ""},
    ],
)
def test_staged_apply_only_without_secrets_or_client_id(tmp_path, vars_):
    r = run_workflow(tmp_path, vars=vars_)
    assert not r["failed"] and ran(r, "Terraform apply")
    assert "docker" not in r["calls"] and "run deploy" not in r["calls"]
    assert "artifacts docker" not in r["calls"]
    assert "apply only" in r["output"]["Check configuration"]


@pytest.mark.parametrize("name", ["PROD_GCP_DEPLOYER_SA", "DEV_GCP_PROJECT_ID"])
def test_unset_variables_skip_everything_with_warning(tmp_path, name):
    r = run_workflow(tmp_path, unset=[name])
    assert not r["failed"] and r["calls"] == ""
    assert "::warning title=Deploy prod skipped" in r["output"]["Check configuration"]
    assert "SKIPPED" in r["summary"] and name in r["summary"]


@pytest.mark.parametrize("ref", ["refs/heads/development", "refs/heads/feature"])
def test_other_branch_skips_job(tmp_path, ref):
    assert run_workflow(tmp_path, ref=ref)["skipped_job"]
