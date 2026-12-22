"""Local Cypress setup. Invoked by bench only, never exposed as RPC methods."""

import os
import re

import frappe

from dinext_goals.constants import GOAL
from dinext_goals.progress import engine
from dinext_goals.tests.test_hrms import appraisal_fixture
from dinext_goals.tests.ui_test_helpers import MANAGER
from dinext_goals.tests.utils import END, START, insert_raw


def _key():
	key = os.environ["DINEXT_GOALS_HRMS_TEST"]
	if not re.fullmatch(r"CY-HRMS-[a-f0-9]{12}", key) or not frappe.conf.allow_tests:
		raise ValueError("This command is for the goals Cypress suite only")
	return key


def seed():
	key = _key()
	if "hrms" not in frappe.get_installed_apps():
		raise RuntimeError("The HRMS Cypress spec requires HRMS")
	kras = appraisal_fixture(MANAGER, key)
	doc = insert_raw(
		GOAL,
		{
			"subject": key,
			"goal_owner": MANAGER,
			"company": "Dinext",
			"is_group": 1,
			"goal_type": "KPI",
			"status": "Active",
			"workflow_state": "Approved",
			"progress": 84,
			"progress_method": "Manual",
			"exp_start_date": START,
			"exp_end_date": END,
			"include_in_appraisal": 1,
			"appraisal_employee": key,
			"appraisal_cycle": key,
			"appraisal_kra": kras[0],
		},
		name=key,
	)
	engine.recalculate(doc.name)
	if not frappe.db.exists("Goal", {"custom_dinext_goal": key}):
		raise RuntimeError("Missing HRMS result for synthetic goal")
	frappe.clear_cache(user=MANAGER)
	frappe.db.commit()


def cleanup():
	key = _key()
	# This synthetic root has no HR children. Delete only records from this unique test run.
	for name in frappe.get_all("Goal", filters={"custom_dinext_goal": key, "employee": key}, pluck="name"):
		frappe.db.delete("Version", {"ref_doctype": "Goal", "docname": name})
		frappe.db.delete("Comment", {"reference_doctype": "Goal", "reference_name": name})
		frappe.db.delete("Goal", {"name": name})
	frappe.db.delete("Goal Log", {"goal": key})
	for dt in ("Appraisal KRA", "Appraisee", "Appraisal Template Goal"):
		frappe.db.delete(dt, {"parent": key})
	for dt in (GOAL, "Appraisal", "Appraisal Cycle", "Appraisal Template", "Employee", "Project"):
		frappe.db.delete(dt, {"name": key})
		frappe.clear_document_cache(dt, key)
	frappe.db.delete("KRA", {"name": ["in", [key + k for k in (" A", " B", " C")]]})
	frappe.db.commit()
