"""Find the tested release candidate before granting any job permission to publish."""
import json
import os
from pathlib import Path
import subprocess

from .image_plan import GROUPS


def verified_run(runs, repository, branch, sha):
    def matches(run, path, events):
        return (run.get("head_sha") == sha and run.get("head_branch") == branch
                and (run.get("head_repository") or {}).get("full_name") == repository
                and run.get("event") in events and run.get("path") == path
                and run.get("conclusion") == "success")

    if not any(matches(r, ".github/workflows/quality.yml", ("push",)) for r in runs):
        raise ValueError(f"No successful Quality push for {branch} at {sha}.")
    for run in runs:
        if matches(run, ".github/workflows/e2e.yml", ("push", "workflow_dispatch")):
            return int(run["id"])
    raise ValueError(f"No successful dual-mode E2E for {branch} at {sha}. Run E2E on that exact commit.")


def verify_assets(artifacts, sha):
    expected = {f"workspace-{sha}"} | {f"images-{name}" for name in GROUPS if name != "gpu"}
    available = {entry["name"] for entry in artifacts
                 if entry.get("expired") is False and entry.get("size_in_bytes", 0) > 0}
    missing = expected - available
    if missing:
        raise ValueError(f"Missing or expired artifacts: {', '.join(sorted(missing))}. "
                         "Re-run all jobs in the dual-mode E2E on this commit before retrying Release.")


def main():
    version = Path("VERSION").read_text().strip()
    repository = os.environ["GITHUB_REPOSITORY"]
    sha = os.environ["GITHUB_SHA"]
    branch = "release/" + version
    if os.environ["GITHUB_REF"] != "refs/tags/v" + version or version.endswith("-dev"):
        raise SystemExit("Tag does not match the stable distribution")
    endpoint = f"repos/{repository}/actions/runs"
    data = subprocess.check_output(["gh", "api", "--method", "GET", endpoint, "-f", f"branch={branch}",
                                    "-f", f"head_sha={sha}", "-f", "status=success", "-f", "per_page=100"])
    run = verified_run(json.loads(data)["workflow_runs"], repository, branch, sha)
    assets = subprocess.check_output(["gh", "api", f"{endpoint}/{run}/artifacts?per_page=100"])
    verify_assets(json.loads(assets)["artifacts"], sha)
    print(f"run_id={run}")
    print(f"groups={json.dumps(list(GROUPS))}")


if __name__ == "__main__":
    main()
