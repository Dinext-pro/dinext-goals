"""Prepare the pinned Goals unit and HRMS integration dependency layers."""

import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import sys


APP = "dinext_goals"
RUNTIME = Path("/home/frappe/goals-ci")
SNAPSHOT = RUNTIME / "dependencies.sql.gz"
RECIPE = RUNTIME / "recipe.json"
IMAGE_REPOSITORY = "ghcr.io/dinext-pro/dinext-goals-ci-bench"
SHARED = "6bfac99263af1a2c8ebcd4c37f179bd49ea58fdc"
UNIT_SUPPORT = "ebf810420404d802ecd1d11bf5f331dd70ebe492"
INTEGRATION_SUPPORT = "845181891228a7dc75b156db42702f541d14c7dc"
INTEGRATION_COMMON = "8db272812199deef9dbf8f4e79f287d7aacaa7ba"
PROFILES = ("unit", "integrated")
RECIPE_FILES = (".github/ci/goals_bench.py", ".github/dinext-ci.json", "pyproject.toml",
                "setup.py", "setup.cfg", "requirements.txt", "package.json", "yarn.lock")


def key(source):
    hashes = {name: hashlib.sha256((source / name).read_bytes()).hexdigest()
              for name in RECIPE_FILES if (source / name).is_file()}
    return hashlib.sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()


def resolve(source):
    try:
        proof = json.loads(os.environ.get("DINEXT_GOALS_CI_IMAGES", ""))
        images = {profile: proof[profile] for profile in PROFILES}
        expected = re.escape(IMAGE_REPOSITORY) + r"@sha256:[a-f0-9]{64}"
        if proof["key"] != key(source) or any(not re.fullmatch(expected, image) for image in images.values()):
            return {}
        for image in images.values():
            if subprocess.run(["docker", "manifest", "inspect", image], capture_output=True, timeout=20).returncode:
                return {}
        return images
    except (ValueError, TypeError, KeyError, OSError, subprocess.TimeoutExpired):
        return {}


def integrated_catalog(support):
    catalog = json.loads((support / "public-apps.json").read_text())
    pins = runpy.run_path(str(support / "workflow_acceptance.py"))["DEPENDENCIES"]
    for name, revision in (pins | {"dinext_common": INTEGRATION_COMMON}).items():
        catalog[name]["ci_sha"] = revision
    dependencies = catalog[APP].setdefault("test_dependencies", [])
    if "hrms" not in dependencies:
        dependencies.append("hrms")
    return catalog


def prepare(source, profile):
    RUNTIME.mkdir()
    shutil.copytree("/inputs/shared", RUNTIME / "shared")
    shutil.copyfile("/inputs/legacy/site_seed.py", RUNTIME / "site_seed.py")
    sys.path.insert(0, str(RUNTIME / "shared"))
    from bench_tests import Bench, dependency_order
    from common_bench import BENCH, INPUTS, SITE

    config = json.loads((source / ".github/dinext-ci.json").read_text())
    if config["app"] != APP or config["mode"] != "frappe-app":
        raise ValueError("Expected the Goals Frappe profile")
    support = Path("/inputs/legacy")
    catalog = integrated_catalog(support) if profile == "integrated" else json.loads((support / "public-apps.json").read_text())
    order = dependency_order(catalog, config)
    for name in set(order) | {"frappe"}:
        if name != APP and not re.fullmatch(r"[a-f0-9]{40}", catalog[name].get("ci_sha", "")):
            raise ValueError(f"Goals dependency {name} is unpinned")
    bench = Bench(BENCH, INPUTS)
    bench.prepare_sources(source, APP, catalog, order)
    bench.new_site()
    bench.install(order[:order.index(APP)])
    bench.run("bench", "build", "--apps", ",".join(name for name in ("frappe", *order) if name != APP))
    if profile == "integrated":
        tools = RUNTIME / "cypress"
        bench.run("npm", "install", "--prefix", tools, "cypress@13.17.0", "--no-audit", "--no-fund")
        bench.run(tools / "node_modules/.bin/cypress", "verify")
    bench.site("backup")
    backups = list((BENCH / "sites" / SITE / "private/backups").glob("*-database.sql.gz"))
    if len(backups) != 1:
        raise RuntimeError("Expected one Goals database snapshot")
    backups[0].replace(SNAPSHOT)
    RECIPE.write_text(json.dumps({"key": key(source), "profile": profile, "order": order}))
    shutil.rmtree(INPUTS)
    shutil.rmtree("/tmp/ci-package-downloads", ignore_errors=True)
    hrms = BENCH / "apps/hrms"
    for bundle in ("frontend", "roster"):
        modules = hrms / bundle / "node_modules"
        if (hrms / "hrms/public" / bundle / "index.html").is_file() and modules.is_dir():
            shutil.rmtree(modules)


def restore(source, profile):
    sys.path.insert(0, str(RUNTIME / "shared"))
    from bench_tests import Bench
    from common_bench import BENCH, INPUTS, SITE, candidate_sha

    recipe = json.loads(RECIPE.read_text())
    if recipe["key"] != key(source) or recipe["profile"] != profile:
        raise RuntimeError("The prepared Goals dependencies do not match the current inputs")
    bench = Bench(BENCH, INPUTS)
    checkout = BENCH / "apps" / APP
    revision = candidate_sha(source)
    bench.run("git", "-c", f"safe.directory={source}", "fetch", "--no-tags", "--depth=1", source, "HEAD", cwd=checkout)
    bench.run("git", "checkout", "--detach", revision, cwd=checkout)
    bench.site("restore", SNAPSHOT, "--db-root-password", "ci", "--force")
    bench.install(recipe["order"][recipe["order"].index(APP):])
    bench.finish_setup(app=APP)
    bench.run(BENCH / "env/bin/python", RUNTIME / "site_seed.py", SITE, cwd=BENCH / "sites")
    return bench


def run_tests(source, profile, reports):
    bench = restore(source, profile)
    from parallel_ci import junit_cases

    report = reports / f"{APP}-unit.xml"
    arguments = ["run-tests", "--app", APP, f"--junit-xml-output={report}"]
    if json.loads((source / ".github/dinext-ci.json").read_text()).get("skip_test_records"):
        arguments.append("--skip-test-records")
    bench.site(*arguments)
    junit_cases(report, reject_skipped=False)
    if profile == "integrated":
        bench.run("bash", source / ".github/ci/verify-integrated-goals.sh", bench.path,
                  RUNTIME / "cypress/node_modules/.bin/cypress", cwd=source)
        report.unlink()


def main():
    operation, root, *args = sys.argv[1:]
    source = Path(root).resolve()
    if operation == "key":
        print(key(source))
        return
    if operation == "pins":
        legacy = UNIT_SUPPORT if args[0] == "unit" else INTEGRATION_SUPPORT
        print(f"shared={SHARED}\nlegacy={legacy}")
        return
    if operation == "resolve":
        images = resolve(source)
        for profile in PROFILES:
            print(f"{profile}={images.get(profile, '')}")
        return
    if operation == "catalog":
        support = Path(args[0])
        (support / "public-apps.json").write_text(json.dumps(integrated_catalog(support)))
        return
    if os.environ.get("CI") != "true" or os.environ.get("DINEXT_DEPLOY_ENABLED") != "false":
        raise RuntimeError("Prepared Goals Bench operations require disposable CI")
    if operation == "prepare" and args[0] in PROFILES:
        prepare(source, args[0])
    elif operation == "restore" and args[0] in PROFILES:
        restore(source, args[0])
    elif operation == "run" and args[0] in PROFILES:
        run_tests(source, args[0], Path(args[1]))
    else:
        raise SystemExit("Unknown operation for the prepared Goals Bench")


if __name__ == "__main__":
    main()
