"""Navigation and cabinet widgets contributed to Dinext Dashboard."""

import json

from frappe import _

try:
	from dinext_common.portal.cabinets import registry
except ModuleNotFoundError as error:
	if error.name not in {"dinext_common.portal", "dinext_common.portal.cabinets"}:
		raise
	registry = None

CARDS = (
	{
		"section": "My Work",
		"element_type": "Workspace",
		"target": "Goals",
		"label": "Goals",
		"description": "Goal dashboard: counts, my progress and goals at risk.",
		"icon": "arrow-up-right",
	},
)


def _widget(label, loader, *extra):
	field = registry.field
	return {
		"label": label,
		"category": _("Goals"),
		"app": "dinext_goals",
		"load": f"dinext_goals.cabinets.{loader}",
		"asset": "dinext-goal-cabinets.bundle.js",
		"fields": [
			field("goal_type", "Goal Type", "Link", options="Goal Type"),
			*extra,
			field("show_chart", "Show progress bars", "Check", default=1),
			field("show_details", "Show goal details", "Check", default=1),
			field("show_map", "Show goal map links", "Check", default=1),
			field("show_list", "Show list links", "Check", default=1),
		],
	}


def provide():
	provider = {
		"priority": 80,
		"sources": {"Dinext": {"items": CARDS}},
	}
	# Keep the standard team widget on sites running an older portal.
	if getattr(registry, "INSIGHTS_VERSION", 0) < 1:
		return provider
	primary = _("Primary Goal")
	team = _("Team Goals")
	provider["types"] = {
		"primary_goal": _widget(primary, "primary_goal"),
		"team_goal_risks": _widget(
			team,
			"team_goals",
			registry.field("deadline_from", "Due from", "Date"),
			registry.field("deadline_to", "Due through", "Date"),
			registry.field("items", "Number of Records", "Int", default=3),
			registry.field("risks_only", "Only show deviations in the detail list", "Check", default=1),
		),
	}
	provider["patches"] = [
		{
			"action": "add",
			"page": registry.CABINET,
			"id": "cabinet-goal",
			"values": {"kind": "primary_goal", "title": primary, "x": 0, "y": 4, "w": 5, "h": 8},
		},
		{
			"action": "update",
			"page": registry.TEAM,
			"id": "team-goals",
			"values": {
				"kind": "team_goal_risks",
				"title": team,
				"x": 6,
				"y": 4,
				"w": 6,
				"h": 10,
				"options": json.dumps(
					{
						"items": 5,
						"risks_only": 0,
						"show_chart": 1,
						"show_details": 1,
						"show_map": 1,
						"show_list": 1,
					}
				),
			},
		},
	]
	return provider
