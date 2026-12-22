"""Optional, one-way publication of an approved target to a standard HRMS Goal."""

from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate

from dinext_goals.constants import GOAL, STATE_APPROVED
from dinext_goals.goals import hierarchy
from dinext_goals.progress.metrics import clamp_progress

# An object identity cannot be supplied in a REST payload, unlike a boolean flag.
_PUBLISH = object()
_HR_STOPS = {"Closed", "Archived"}
_BINDING = ("appraisal_cycle", "appraisal_kra", "appraisal_employee", "goal_owner", "company")


def fingerprint_exclusions(doc):
	"""Keep the original approval signature for goals with no appraisal settings."""
	if cint(doc.get("include_in_appraisal")):
		return {"legacy_hr_goal"}
	return {
		"legacy_hr_goal",
		"include_in_appraisal",
		"appraisal_employee",
		"appraisal_cycle",
		"appraisal_kra",
	}


def installed():
	return "hrms" in frappe.get_installed_apps()


def boot(bootinfo):
	bootinfo.dinext_goals_hrms = installed()


def _employee(doc):
	if not doc.company:
		frappe.throw(_("Select a company for the employee appraisal."))
	matches = frappe.get_all(
		"Employee",
		filters={"user_id": doc.goal_owner, "company": doc.company, "status": "Active"},
		pluck="name",
		limit=2,
	)
	if len(matches) != 1:
		frappe.throw(_("The goal owner must have one active Employee in this company."))
	return matches[0]


def _eligible(doc):
	if not doc.appraisal_cycle or not doc.appraisal_kra:
		frappe.throw(_("Select an appraisal cycle and a KRA."))
	cycle = frappe.db.get_value(
		"Appraisal Cycle",
		doc.appraisal_cycle,
		["status", "company", "start_date", "end_date"],
		as_dict=True,
		for_update=True,
	)
	if not cycle or cycle.company != doc.company or cycle.status == "Completed":
		frappe.throw(_("Select an open appraisal cycle for this company."))
	if (
		not doc.exp_start_date
		or not doc.exp_end_date
		or getdate(doc.exp_start_date) < cycle.start_date
		or getdate(doc.exp_end_date) > cycle.end_date
	):
		frappe.throw(_("The goal dates must be within the appraisal cycle."))
	participant = {
		"parent": doc.appraisal_cycle,
		"employee": doc.appraisal_employee,
		"parenttype": "Appraisal Cycle",
	}
	template = frappe.db.get_value("Appraisee", participant, "appraisal_template")
	if not template:
		frappe.throw(_("The employee needs an appraisal template in this cycle."))
	review = frappe.db.get_value(
		"Appraisal",
		{
			"employee": doc.appraisal_employee,
			"appraisal_cycle": doc.appraisal_cycle,
			"docstatus": ["!=", 2],
		},
		["name", "rate_goals_manually", "appraisal_template"],
		as_dict=True,
	)
	if review:
		table = "Appraisal Goal" if review.rate_goals_manually else "Appraisal KRA"
		valid = frappe.db.exists(
			table, {"parent": review.name, "parenttype": "Appraisal", "kra": doc.appraisal_kra}
		)
	else:
		valid = frappe.db.exists(
			"Appraisal Template Goal", {"parent": template, "key_result_area": doc.appraisal_kra}
		)
	if not valid:
		frappe.throw(_("This KRA is not assigned to the employee in this cycle."))


def _check_overlap(doc):
	"""Compare the contribution sets, also for a node joining two selected groups."""
	if doc.status in ("Cancelled", "Rejected"):
		return
	ancestors = set(hierarchy.doc_ancestors(doc))
	subtree = {doc.name, *hierarchy.get_descendants(doc.name)} if not doc.is_new() else set()
	if not ancestors and not doc.include_in_appraisal:
		return
	# Lock eligible rows for concurrent approvals. Never disclose other people's goal IDs.
	g = frappe.qb.DocType(GOAL)
	query = (
		frappe.qb.from_(g)
		.select(g.name, g.appraisal_employee, g.appraisal_cycle)
		.where(
			(g.include_in_appraisal == 1)
			& (g.name != (doc.name or ""))
			& g.status.notin(["Cancelled", "Rejected"])
		)
	)
	connected = ancestors | subtree
	related = g.name.isin(list(connected)) if connected else None
	if doc.include_in_appraisal:
		same = (g.appraisal_employee == doc.appraisal_employee) & (g.appraisal_cycle == doc.appraisal_cycle)
		related = (related | same) if connected else same
	rows = query.where(related).for_update().run(as_dict=True)
	# Moving an unselected intermediate group can bring a selected descendant
	# under an already participating ancestor.
	seen = {(r.appraisal_employee, r.appraisal_cycle) for r in rows if r.name in subtree}
	for row in rows:
		key = row.appraisal_employee, row.appraisal_cycle
		conflict = row.name in ancestors and key in seen
		if row.name in ancestors:
			seen.add(key)
		if doc.include_in_appraisal and key == (doc.appraisal_employee, doc.appraisal_cycle):
			conflict |= (
				row.name in ancestors
				or row.name in subtree
				or bool(subtree.intersection(hierarchy.get_descendants(row.name)))
			)
		if conflict:
			frappe.throw(_("A goal and its contributions can only be counted once per employee and cycle."))


def validate_target(doc, before):
	for field in ("legacy_hr_goal", "appraisal_sync_status", "appraisal_sync_error", "appraisal_employee"):
		doc.set(field, before.get(field) if before else None)
	if before and before.status != "Draft":
		if cint(before.include_in_appraisal) != cint(doc.include_in_appraisal) or (
			(before.include_in_appraisal or before.legacy_hr_goal)
			and any((doc.get(k) or "") != (before.get(k) or "") for k in _BINDING)
		):
			frappe.throw(_("Appraisal settings can only change in Draft."))
		if before.workflow_state == STATE_APPROVED:
			return
	if not installed():
		if doc.include_in_appraisal:
			frappe.throw(_("Install HRMS to use employee appraisals."))
		return
	if doc.include_in_appraisal:
		doc.appraisal_employee = _employee(doc)
		_eligible(doc)
		doc.appraisal_sync_status = "Pending approval"
	else:
		doc.appraisal_employee = doc.appraisal_cycle = doc.appraisal_kra = None
		doc.appraisal_sync_status = doc.appraisal_sync_error = None
	if doc.include_in_appraisal or (
		hierarchy.doc_parent_names(doc)
		and (not before or hierarchy.doc_parent_names(before) != hierarchy.doc_parent_names(doc))
	):
		_check_overlap(doc)


def _record(doc, status, error=None):
	if (doc.appraisal_sync_status, doc.appraisal_sync_error or None) == (status, error):
		return
	doc.appraisal_sync_status, doc.appraisal_sync_error = status, error
	frappe.db.set_value(
		GOAL,
		doc.name,
		{
			"appraisal_sync_status": status,
			"appraisal_sync_error": error,
		},
		update_modified=False,
	)


def _frozen(doc):
	if not doc.appraisal_cycle:
		return False
	if frappe.db.get_value("Appraisal Cycle", doc.appraisal_cycle, "status", for_update=True) == "Completed":
		return True
	# Serialize with submission or cancellation of the appraisal.
	return (
		frappe.db.get_value(
			"Appraisal",
			{
				"employee": doc.appraisal_employee,
				"appraisal_cycle": doc.appraisal_cycle,
				"docstatus": ["!=", 2],
			},
			"docstatus",
			for_update=True,
		)
		== 1
	)


def _publish(doc):
	# Only an approved, validated source can generate a write here. Never accept a target ID from a client.
	if _frozen(doc):
		return "Finalized"
	if doc.status == "On Hold":
		return "Paused"
	name = frappe.db.get_value("Goal", {"custom_dinext_goal": doc.name}, "name", for_update=True)
	if not name and doc.status == "Cancelled":
		return "Archived"
	target = frappe.get_doc("Goal", name, for_update=True) if name else frappe.new_doc("Goal")
	if name and target.status in _HR_STOPS and doc.status != "Cancelled":
		return target.status
	if _employee(doc) != doc.appraisal_employee:
		frappe.throw(_("The employee linked to this goal has changed."))
	if doc.include_in_appraisal:
		_eligible(doc)
	if not name and doc.legacy_hr_goal:
		frappe.throw(_("The HRMS goal no longer matches its source."))
	if name and (
		target.employee != doc.appraisal_employee
		or target.appraisal_cycle != doc.appraisal_cycle
		or target.kra != doc.appraisal_kra
	):
		frappe.throw(_("The HRMS goal no longer matches its source."))
	if not name:
		target.update(
			{
				"custom_dinext_goal": doc.name,
				"employee": doc.appraisal_employee,
				"company": doc.company,
				"appraisal_cycle": doc.appraisal_cycle,
				"kra": doc.appraisal_kra,
				"start_date": doc.exp_start_date,
				"end_date": doc.exp_end_date,
				"is_group": 0,
			}
		)
	status = {"Closed": "Closed", "Cancelled": "Archived"}.get(doc.status)
	progress = clamp_progress(doc.progress)
	if (
		not name
		or target.goal_name != doc.subject
		or flt(target.progress) != progress
		or (status and status != target.status)
	):
		target.goal_name = doc.subject
		target.progress = progress
		if status:
			target.status = status
		target.flags.dinext_publication = _PUBLISH
		target.save(ignore_permissions=True)
	return status or "Synchronized"


def publish(doc, *, failed=False):
	if (
		not (doc.include_in_appraisal or doc.legacy_hr_goal)
		or doc.workflow_state != STATE_APPROVED
		or not installed()
	):
		return
	if failed and doc.status == "Active":
		_record(doc, "Error", _("Recalculate the goal successfully before synchronization."))
		return
	point = "goal_sync_" + frappe.generate_hash(length=10)
	frappe.db.savepoint(point)
	messages = len(frappe.local.message_log or [])
	try:
		_record(doc, _publish(doc))
	except Exception:
		frappe.db.rollback(save_point=point)
		frappe.local.message_log = (frappe.local.message_log or [])[:messages]
		frappe.log_error(title="Dinext Goal synchronization", reference_doctype=GOAL, reference_name=doc.name)
		_record(doc, "Error", _("Check the employee, cycle and KRA, then retry synchronization."))


def guard_insert(doc, method=None, *args, **kwargs):
	if doc.flags.dinext_publication is not _PUBLISH:
		frappe.throw(_("Manage goals in Dinext Goals."), frappe.PermissionError)


def guard_update(doc, method=None):
	if doc.flags.dinext_publication is _PUBLISH:
		return
	before = doc.get_doc_before_save()
	if not before or not before.custom_dinext_goal:
		guard_insert(doc)
	# HRMS accepts a blank status to reopen. All content, including progress and source, is protected.
	for df in doc.meta.fields:
		if (
			df.fieldname != "status"
			and df.fieldtype not in frappe.model.no_value_fields
			and doc.has_value_changed(df.fieldname)
		):
			guard_insert(doc)
	if doc.status not in ("Closed", "Archived") and not (before.status in _HR_STOPS and not doc.status):
		guard_insert(doc)
	source = frappe.get_doc(GOAL, before.custom_dinext_goal)
	if _frozen(source) or source.status == "Cancelled" or (not doc.status and source.status != "Active"):
		frappe.throw(_("This goal cannot be reopened or changed."))
	if not doc.status:
		if source.appraisal_sync_error or _employee(source) != source.appraisal_employee:
			frappe.throw(_("Check the employee, cycle and KRA, then retry synchronization."))
		if source.include_in_appraisal:
			_eligible(source)
		doc.progress = clamp_progress(source.progress)


def on_hr_update(doc, method=None):
	if doc.flags.dinext_publication is not _PUBLISH and doc.custom_dinext_goal:
		source = frappe.get_doc(GOAL, doc.custom_dinext_goal)
		_record(source, doc.status if doc.status in _HR_STOPS else "Synchronized")


@frappe.whitelist(methods=["POST"])
def retry(goal: str) -> str:
	doc = frappe.get_doc(GOAL, goal, for_update=True)
	doc.check_permission("write")
	if doc.workflow_state != STATE_APPROVED or not (doc.include_in_appraisal or doc.legacy_hr_goal):
		frappe.throw(_("Only approved appraisal goals can be synchronized."))
	from dinext_goals.progress import engine

	if doc.status == "Active":
		engine.recalculate(doc.name)
	else:
		publish(doc)
	return frappe.db.get_value(GOAL, goal, "appraisal_sync_status")


@frappe.whitelist()
def review_link(goal: str) -> str | None:
	doc = frappe.get_doc(GOAL, goal)
	doc.check_permission("read")
	if (
		not installed()
		or not doc.appraisal_employee
		or not doc.appraisal_cycle
		or not frappe.has_permission("Appraisal", "read")
	):
		return None
	reviews = frappe.get_list(
		"Appraisal",
		filters={
			"employee": doc.appraisal_employee,
			"appraisal_cycle": doc.appraisal_cycle,
			"docstatus": ["!=", 2],
		},
		pluck="name",
		limit=1,
	)
	return reviews[0] if reviews else None


@frappe.whitelist()
def tree_children(doctype: str, parent: str, is_root: bool = False, **filters):
	"""Use the native HR tree and annotate only sources visible to the current user."""
	if doctype != "Goal" or not installed():
		frappe.throw(_("Not permitted"), frappe.PermissionError)
	from hrms.hr.doctype.goal.goal import get_children

	rows = get_children(doctype, parent, is_root, **filters)
	if not rows or not frappe.has_permission(GOAL, "read"):
		return rows
	links = dict(
		frappe.get_list(
			"Goal",
			filters={"name": ["in", [r.value for r in rows]]},
			fields=["name", "custom_dinext_goal"],
			as_list=True,
			limit_page_length=0,
		)
	)
	names = [name for name in links.values() if name]
	if names:
		visible = dict(
			frappe.get_list(
				GOAL,
				filters={"name": ["in", names]},
				fields=["name", "is_group"],
				as_list=True,
				limit_page_length=0,
			)
		)
		for row in rows:
			name = links.get(row.value)
			if name in visible:
				row.dinext_goal = name
				row.dinext_group = visible[name]
	return rows
