"""Read-only goal summaries for the current user and their visible reports."""

from collections import Counter
from datetime import date

import frappe
from frappe.utils import cint, flt, getdate, nowdate

from dinext_goals.constants import GOAL, RAG_GREEN, RAG_RED, RAG_YELLOW
from dinext_goals.goals import selection
from dinext_goals.progress import planning

RISK_ORDER = (RAG_RED, RAG_YELLOW, RAG_GREEN, None)


def _map_route():
	from dinext_common.dinext_dashboard.providers.access import HubAccess

	return HubAccess().card_route("Page", "goal-map")


def _team_services():
	from dinext_common.portal.cabinets import data, widgets

	return data, widgets


def _display(workspace, options):
	return {
		"workspace": workspace,
		"show_chart": bool(cint(options.get("show_chart", 1))),
		"show_details": bool(cint(options.get("show_details", 1))),
		"show_list": bool(cint(options.get("show_list", 1))),
		"show_map": bool(cint(options.get("show_map", 1)) and _map_route()),
	}


def _risk(row):
	return row.rag_status if row.rag_status in RISK_ORDER else None


def _progress(row, today):
	return {
		"name": row.name,
		"subject": row.subject,
		"progress": flt(row.progress),
		"planned": planning.planned_progress(row.exp_start_date, row.exp_end_date, today),
		"due": row.exp_end_date,
		"rag_status": _risk(row),
	}


def primary_goal(workspace, options):
	if not frappe.has_permission(GOAL, "read"):
		return None
	today = getdate(nowdate())
	row, count, filters = selection.personal_goals(today, options.get("goal_type"))
	result = {
		**_display(workspace, options),
		"goal_owner": frappe.session.user,
		"other_count": count,
		"filters": filters,
		"goal": None,
	}
	if row:
		goal = _progress(row, today)
		goal["days_left"] = (getdate(row.exp_end_date) - today).days if row.exp_end_date else None
		if not row.is_group and row.metric_type and row.metric_type != "Boolean":
			goal.update(
				actual=row.current_value,
				target=row.target,
				unit=row.unit or {"Currency": row.currency, "Percent": "%"}.get(row.metric_type),
			)
		result["goal"] = goal
	return result


def _deadlines(options):
	start, end = options.get("deadline_from"), options.get("deadline_to")
	if not isinstance(start or "", str) or not isinstance(end or "", str):
		raise ValueError
	if start and end:
		return ["between", sorted(date.fromisoformat(value).isoformat() for value in (start, end))]
	if start or end:
		return [">=" if start else "<=", date.fromisoformat(start or end).isoformat()]


def _rank(row):
	return (
		not row.is_overdue,
		RISK_ORDER.index(_risk(row)),
		flt(row.deviation),
		str(row.exp_end_date or "9999-12-31"),
		row.name,
	)


def team_goals(workspace, options):
	if not frappe.has_permission(GOAL, "read"):
		return None
	data, widgets = _team_services()
	members = widgets.team(widgets.actor())
	owners = {employee.user_id: employee for employee in members.values() if employee.user_id}
	if not owners:
		return None
	filters = selection.active_filters(["in", sorted(owners)], options.get("goal_type"))
	if deadlines := _deadlines(options):
		filters["exp_end_date"] = deadlines
	rows = data.read(
		GOAL,
		[
			"name",
			"subject",
			"goal_owner",
			"progress",
			"rag_status",
			"is_overdue",
			"deviation",
			"exp_start_date",
			"exp_end_date",
		],
		filters,
	)
	# Count all readable Active goals. The detail limit never affects the distribution.
	rows = [row for row in rows if row.goal_owner in owners]
	counts = Counter(_risk(row) for row in rows)
	display = _display(workspace, options)
	result = {
		**display,
		"total": len(rows),
		"filters": filters,
		"summary": [{"status": key, "count": counts[key]} for key in RISK_ORDER if key or counts[key]],
		"items": [],
	}
	if display["show_list"]:
		result["appraisals"] = widgets.list_link(
			"Appraisals", "Appraisal", {"employee": ["in", list(members)]}
		)
	if not display["show_details"]:
		return result
	if cint(options.get("risks_only", 1)):
		rows = [row for row in rows if row.rag_status in (RAG_RED, RAG_YELLOW) or row.is_overdue]
	details = sorted(rows, key=_rank)[: data.item_limit(options, 3)]
	photos = data.employee_photos(tuple(sorted({owners[row.goal_owner].name for row in details})))
	today = getdate(nowdate())
	for row in details:
		employee = owners[row.goal_owner]
		result["items"].append(
			{
				**_progress(row, today),
				"goal_owner": row.goal_owner,
				"employee": employee.employee_name or employee.name,
				"photo": photos.get(employee.name),
				"overdue": bool(row.is_overdue),
			}
		)
	return result
