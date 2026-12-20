"""Select the current user's primary goal for both Desk and the portal."""

from __future__ import annotations

import frappe
from frappe.utils import cint, flt, getdate

from dinext_goals.constants import GOAL, STATUS_ACTIVE
from dinext_goals.goals import hierarchy

METRIC_FIELDS = (
	"name",
	"subject",
	"is_group",
	"metric_type",
	"current_value",
	"target",
	"unit",
	"currency",
	"progress",
	"achievement_percent",
	"rag_status",
)


def active_filters(owner, goal_type=None):
	filters = {"goal_owner": owner, "status": STATUS_ACTIVE}
	if isinstance(goal_type, str) and goal_type.strip():
		filters["goal_type"] = goal_type.strip()
	return filters


def personal_goals(today, goal_type=None):
	"""Rank only goals covering today, but count all other readable Active goals."""
	filters = active_filters(frappe.session.user, goal_type)
	rows = frappe.get_list(
		GOAL,
		filters=filters,
		fields=[*METRIC_FIELDS, "weight", "exp_start_date", "exp_end_date"],
		limit_page_length=0,
	)
	candidates = [
		row
		for row in rows
		if row.exp_start_date
		and getdate(row.exp_start_date) <= today
		and (not row.exp_end_date or getdate(row.exp_end_date) >= today)
	]
	if not candidates:
		return None, len(rows), filters
	parents = hierarchy.get_parents_of(row.name for row in candidates)

	def rank(row):
		depth = len(hierarchy.ancestor_levels(row.name, parents[row.name]))
		return (depth, -cint(row.is_group), -flt(row.weight), getdate(row.exp_start_date), row.name)

	top = min(candidates, key=rank)
	return top, len(rows) - 1, {**filters, "name": ["!=", top.name]}
