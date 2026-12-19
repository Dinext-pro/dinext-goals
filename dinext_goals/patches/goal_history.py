"""Retain restorable deleted documents and their historical review trail."""

import re

import frappe

from dinext_goals.constants import GOAL, WORKFLOW_NAME
from dinext_goals.patches.split_goal import OLD, _set


def execute():
	if not frappe.db.table_exists(GOAL):
		return
	# Deleted Document restores from the stored JSON, including the parenttype of child rows.
	for row in frappe.get_all("Deleted Document", filters={"deleted_doctype": OLD}, fields=["name", "data"]):
		data = frappe.parse_json(row.data)
		if not data or not data.get("goal_owner") or data.get("employee") or data.get("doctype") != OLD:
			continue
		data["doctype"] = GOAL
		for items in data.values():
			if isinstance(items, list):
				for item in items:
					if isinstance(item, dict) and item.get("parenttype") == OLD:
						item["parenttype"] = GOAL
		_set("Deleted Document", row.name, {"deleted_doctype": GOAL, "data": frappe.as_json(data)})
	# Cancellation preserves the original reference even after the source is deleted.
	for field in ("reference_doctype", "doc"):
		_set("Workflow Task", {field: OLD, "workflow": WORKFLOW_NAME}, {field: GOAL})
	# Frappe logs deletions without reference_name. Only the Dinext series appears at the end
	# of the localized subject. HRMS names start with HR-GOAL-.
	deleted = frappe.get_all(
		"Comment", filters={"reference_doctype": OLD, "comment_type": "Deleted"}, fields=["name", "subject"]
	)
	keys = [r.name for r in deleted if re.search(r"(?:^|\s)GOAL-\d{4}-\d{5,}$", r.subject or "")]
	if keys:
		_set("Comment", {"name": ["in", keys]}, {"reference_doctype": GOAL})
