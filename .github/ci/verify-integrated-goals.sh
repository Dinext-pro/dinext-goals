#!/usr/bin/env bash
set -euo pipefail

bench_dir=$1
cypress=$2
source_root=$(cd -- "$(dirname -- "$0")/../.." && pwd -P)
output="$RUNNER_TEMP/goals-navigation"

python - "$RUNNER_TEMP/dinext_goals-unit.xml" <<'PYTHON'
import sys
import xml.etree.ElementTree as ET
cases = [
    case for case in ET.parse(sys.argv[1]).iter("testcase")
    if "test_hrms" in case.get("classname", "")
]
expected = {
    "test_rollup_weighted_score_and_standard_average",
    "test_protected_hr_content_and_status",
    "test_migrate_legacy_once",
}
assert expected.issubset(case.get("name") for case in cases), "HRMS tests are missing"
assert all(case.find(tag) is None for case in cases for tag in ("error", "failure", "skipped"))
PYTHON
mkdir -p "$output"
cp "$RUNNER_TEMP/dinext_goals-unit.xml" "$output/hrms-server.xml"
cd "$bench_dir"
bench --site ci.test run-tests --app dinext_goals --module dinext_goals.tests.hrms_common \
  --skip-test-records --junit-xml-output="$output/appraisal-fingerprint.xml"
python - "$output/appraisal-fingerprint.xml" <<'PYTHON'
import sys
import xml.etree.ElementTree as ET
cases = list(ET.parse(sys.argv[1]).iter("testcase"))
assert len(cases) == 1
assert all(cases[0].find(tag) is None for tag in ("error", "failure", "skipped"))
PYTHON

export DEV_SERVER=1 CYPRESS_adminPassword=ci-admin
test "$(git -C "$bench_dir/apps/dinext_goals" rev-parse HEAD)" = "$(git -C "$source_root" rev-parse HEAD)"
bench --site ci.test execute frappe.db.set_single_value --args '["System Settings","setup_complete",1]'
bench --site ci.test execute frappe.db.set_value --args '["Installed Application",{"is_setup_complete":0},"is_setup_complete",1]'
bench --site ci.test clear-cache
bench --site ci.test serve --port 8000 --noreload > "$output/server.log" 2>&1 &
server_pid=$!
trap 'kill "$server_pid" 2>/dev/null || true' EXIT
curl -fsS --retry 30 --retry-all-errors --retry-delay 1 http://127.0.0.1:8000/api/method/ping
"$cypress" run \
  --project "$bench_dir/apps/dinext_goals" --browser electron --headless \
  --config-file cypress.navigation-icons.config.cjs \
  --reporter junit --reporter-options "mochaFile=$output/cypress.xml"
DINEXT_BENCH_PATH="$bench_dir" "$cypress" run \
  --project "$bench_dir/apps/dinext_goals" --browser electron --headless \
  --config baseUrl=http://127.0.0.1:8000 --env site=ci.test,goalHrms=true \
  --spec "$bench_dir/apps/dinext_goals/cypress/integration/appraisal.js" \
  --reporter junit --reporter-options "mochaFile=$output/cypress-hrms.xml"
python - "$output/cypress.xml" <<'PYTHON'
import sys
import xml.etree.ElementTree as ET
cases = list(ET.parse(sys.argv[1]).iter("testcase"))
assert len(cases) == 1
assert all(cases[0].find(tag) is None for tag in ("error", "failure", "skipped"))
from pathlib import Path
hrms = Path(sys.argv[1]).with_name("cypress-hrms.xml")
hrms_cases = list(ET.parse(hrms).iter("testcase"))
assert len(hrms_cases) == 3
assert all(case.find(tag) is None for case in hrms_cases for tag in ("error", "failure", "skipped"))
PYTHON
