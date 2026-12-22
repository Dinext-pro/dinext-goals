"""Install optional HRMS links and adopt open employee goals without submitting reviews."""

import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

from dinext_goals.constants import GOAL


def after_app_install(app):
	if app == "hrms":
		setup()


def setup():
	if "hrms" not in frappe.get_installed_apps():
		return
	if frappe.db.get_value("DocType", "Goal", "module") != "HR":
		frappe.throw(_("Restore the HRMS Goal schema before enabling goal synchronization."))
	create_custom_fields(
		{
			"Goal": [
				{
					"fieldname": "custom_dinext_goal",
					"label": "Dinext Goal",
					"fieldtype": "Link",
					"options": GOAL,
					"insert_after": "goal_name",
					"read_only": 1,
					"no_copy": 1,
					"unique": 1,
				}
			]
		}
	)
	adopt_open_goals()


def adopt_open_goals():
	"""Keep the original HR nodes and scores. Only migrate targets with a real User."""
	rows = frappe.get_all(
		"Goal",
		filters={"custom_dinext_goal": ["is", "not set"], "status": ["not in", ["Closed", "Archived"]]},
		fields=[
			"name",
			"employee",
			"goal_name",
			"company",
			"is_group",
			"parent_goal",
			"start_date",
			"end_date",
			"appraisal_cycle",
			"kra",
			"progress",
			"description",
		],
		order_by="lft asc",
	)
	for row in rows:
		if row.appraisal_cycle and (
			frappe.db.get_value("Appraisal Cycle", row.appraisal_cycle, "status") == "Completed"
			or frappe.db.exists(
				"Appraisal",
				{"employee": row.employee, "appraisal_cycle": row.appraisal_cycle, "docstatus": 1},
			)
		):
			continue
		user = frappe.db.get_value("Employee", {"name": row.employee, "status": "Active"}, "user_id")
		parent = (
			frappe.db.get_value("Goal", row.parent_goal, "custom_dinext_goal") if row.parent_goal else None
		)
		if not user or not frappe.db.get_value("User", user, "enabled") or (row.parent_goal and not parent):
			frappe.log_error(
				title="Goal migration pending",
				message=_("Check the employee user and parent of HRMS goal {0}.").format(row.name),
			)
			continue
		# The migration must not start a new approval, send mail or recalculate past scores.
		doc = frappe.new_doc(GOAL)
		doc.update(
			{
				"subject": row.goal_name,
				"goal_owner": user,
				"goal_type": "Personal",
				"company": row.company,
				"exp_start_date": row.start_date,
				"exp_end_date": row.end_date
				or (
					frappe.db.get_value("Appraisal Cycle", row.appraisal_cycle, "end_date")
					if row.appraisal_cycle
					else None
				)
				or row.start_date,
				"description": row.description,
				"workflow_state": "Approved",
				"status": "Active",
				"weight": 1,
				"is_group": row.is_group,
				"progress_method": "Auto" if row.is_group else "Manual",
				"metric_type": "" if row.is_group else "Numeric",
				"target": 100,
				"baseline": 0,
				"current_value": row.progress,
				"progress": row.progress,
				"achievement_percent": row.progress,
				"include_in_appraisal": int(bool(row.appraisal_cycle and row.kra and not row.parent_goal)),
				"appraisal_employee": row.employee,
				"appraisal_cycle": row.appraisal_cycle,
				"appraisal_kra": row.kra,
				"appraisal_sync_status": "Synchronized",
				"legacy_hr_goal": row.name,
			}
		)
		doc.set_new_name()
		doc.db_insert()
		if parent:
			link = doc.append("parents", {"parent_goal": parent})
			link.db_insert()
		frappe.db.set_value("Goal", row.name, "custom_dinext_goal", doc.name, update_modified=False)


def before_uninstall():
	"""Return HRMS to independent operation without a Link to a removed DocType."""
	field = frappe.db.get_value(
		"Custom Field", {"dt": "Goal", "fieldname": "custom_dinext_goal", "options": GOAL}
	)
	if field:
		frappe.delete_doc("Custom Field", field, ignore_permissions=True)
