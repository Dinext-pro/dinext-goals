"""Reserve Goal for HRMS before model sync. Never globally replace HRMS links."""

import json

import frappe
from frappe import _
from frappe.model.dynamic_links import get_dynamic_links
from frappe.model.rename_doc import rename_parent_and_child

from dinext_goals.constants import GOAL, MODULE, WORKFLOW_NAME

OLD = "Goal"


def _set(dt, filters, changes):
	if not frappe.db.table_exists(dt):
		return
	required = set(changes) | (set(filters) if isinstance(filters, dict) else set())
	if required.issubset(frappe.db.get_table_columns(dt)):
		frappe.db.set_value(dt, filters, changes, update_modified=False)


def _document_references(names):
	# A document link must be selected by ID too: the previous table could hold both kinds.
	pairs = {(d.parent, d.options, d.fieldname) for d in get_dynamic_links()}
	pairs.update(
		{
			("Version", "ref_doctype", "docname"),
			("Error Log", "reference_doctype", "reference_name"),
			("Email Queue", "reference_doctype", "reference_name"),
			("Workflow Action", "reference_doctype", "reference_name"),
			("Workflow Document Context", "reference_doctype", "reference_name"),
			("Workflow Process", "reference_doctype", "reference_name"),
			("Workflow Task", "reference_doctype", "reference_name"),
			("Workflow Task", "doc", "wt_docname"),
		}
	)
	for dt, field, key in sorted(pairs):
		if not frappe.db.table_exists(dt) or not {key, field}.issubset(frappe.db.get_table_columns(dt)):
			continue
		for idx in range(0, len(names), 500):
			_set(dt, {field: OLD, key: ["in", names[idx : idx + 500]]}, {field: GOAL})
	if frappe.db.table_exists("Workflow Document Context"):
		from dinext_common.workflow_approval.scenarios.service import rekey_source

		for row in frappe.get_all(GOAL, fields=["name", "creation"]):
			row.doctype = GOAL
			rekey_source(row, OLD, row.name)


def _settings():
	_set("Workflow", {"name": WORKFLOW_NAME, "document_type": OLD}, {"document_type": GOAL})
	for dt in ("Goal Parent", "Goal Parameter", "Goal Project", "Goal Scale"):
		_set(dt, {"parenttype": OLD}, {"parenttype": GOAL})
	for dt in ("Goal Parameter", "Goal Template Parameter"):
		_set(dt, {"link_doctype": OLD}, {"link_doctype": GOAL})
	for dt in (GOAL, "Goal Template Item"):
		_set(dt, {"linked_document_type": OLD}, {"linked_document_type": GOAL})
	_set("Workspace Shortcut", {"link_to": OLD, "parent": ["in", ["Goals", "My Team"]]}, {"link_to": GOAL})
	for dt in ("Number Card", "Dashboard Chart", "Report"):
		key = "ref_doctype" if dt == "Report" else "document_type"
		fields = [f for f in ("filters_json", "dynamic_filters_json", "json") if frappe.db.has_column(dt, f)]
		for row in frappe.get_all(dt, filters={key: OLD}, fields=["name", "module", *fields]):
			if row.module == "HR":
				continue
			changes = {key: GOAL}
			for field in fields:
				if row.get(field):
					changes[field] = row[field].replace(json.dumps(OLD), json.dumps(GOAL))
			_set(dt, row.name, changes)
			if dt == "Report":
				_set(
					"Workspace Shortcut",
					{"report_ref_doctype": OLD, "link_to": row.name},
					{"report_ref_doctype": GOAL},
				)


def _move_rows(source, target, names):
	"""Preserve original IDs, timestamps, audit fields and HR tree bounds."""
	if not names:
		return
	cols = sorted(set(frappe.db.get_table_columns(source)) & set(frappe.db.get_table_columns(target)))
	src, dst = frappe.qb.DocType(source), frappe.qb.DocType(target)
	for idx in range(0, len(names), 500):
		batch = names[idx : idx + 500]
		(
			frappe.qb.into(dst)
			.columns(*cols)
			.from_(src)
			.select(*(src[col] for col in cols))
			.where(src.name.isin(batch))
		).run()
		if frappe.db.count(target, {"name": ["in", batch]}) != len(batch):
			frappe.throw(_("Goal migration did not preserve every document."))
		frappe.db.delete(source, {"name": ["in", batch]})


def _refresh_schema():
	frappe.db.get_tables(cached=False)
	for name in (OLD, GOAL):
		frappe.cache.hdel("table_columns", "tab" + name)
		frappe.clear_cache(doctype=name)


def execute():
	_refresh_schema()
	owner = frappe.db.get_value("DocType", OLD, "module")
	if frappe.db.table_exists(GOAL) and frappe.db.get_value("DocType", GOAL, "module") == MODULE:
		# DDL commits implicitly. Resume safely after an interrupted table rename.
		if not frappe.db.table_exists(OLD) and "hrms" in frappe.get_installed_apps():
			frappe.reload_doc("hr", "doctype", "goal", force=True, reset_permissions=True)
		if frappe.db.has_column(GOAL, "employee") and frappe.db.table_exists(OLD):
			_move_rows(GOAL, OLD, frappe.get_all(GOAL, filters={"employee": ["is", "set"]}, pluck="name"))
		if not frappe.db.table_exists(OLD) or not frappe.db.has_column(OLD, "goal_owner"):
			_document_references(frappe.get_all(GOAL, pluck="name"))
			_settings()
			frappe.clear_cache()
			return
	if not owner or not frappe.db.table_exists(OLD) or not frappe.db.has_column(OLD, "goal_owner"):
		return
	fields = ["name", "goal_owner"]
	if frappe.db.has_column(OLD, "employee"):
		fields.append("employee")
	rows = frappe.get_all(OLD, fields=fields)
	if any(bool(row.goal_owner) == bool(row.get("employee")) for row in rows):
		frappe.throw(_("Ambiguous Goal records. Check the employee and goal owner before migrating."))
	dinext = [row.name for row in rows if row.goal_owner]
	native = [row.name for row in rows if row.get("employee")]
	if owner == MODULE and not frappe.db.table_exists(GOAL):
		if native and "hrms" not in frappe.get_installed_apps():
			frappe.throw(_("Install HRMS before migrating employee goals."))
		# The global rename API would also retarget HRMS links and its Performance workspace.
		rename_parent_and_child("DocType", OLD, GOAL, frappe.get_meta("DocType"))
		for dt, field in (
			("Custom DocPerm", "parent"),
			("Property Setter", "doc_type"),
			("Custom Field", "dt"),
		):
			_set(dt, {field: OLD}, {field: GOAL})
		frappe.db.rename_table(OLD, GOAL)
		_refresh_schema()
		if "hrms" in frappe.get_installed_apps():
			frappe.reload_doc("hr", "doctype", "goal", force=True, reset_permissions=True)
			_move_rows(GOAL, OLD, native)
	elif owner == "HR" and dinext:
		# HRMS was synchronized last. Leave its schema and native records in place.
		frappe.reload_doc("dinext_goals", "doctype", "dinext_goal", force=True)
		_move_rows(OLD, GOAL, dinext)
	elif owner == "HR" and not dinext:
		return
	else:
		frappe.throw(_("Check the existing Dinext Goal table before migrating."))
	_document_references(dinext)
	_settings()
	frappe.clear_cache()
