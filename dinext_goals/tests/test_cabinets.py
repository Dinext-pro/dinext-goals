"""Exercise both dashboard loaders without a site or an HTTP session."""

from contextlib import ExitStack
from datetime import date
from json import loads
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

import frappe

from dinext_goals import api, cabinets, dashboard
from dinext_goals.constants import GOAL
from dinext_goals.goals import selection
from dinext_goals.tests.cabinet_support import team_services

TODAY = "2026-06-11"


def goal(name, **values):
	row = frappe._dict(
		name=name,
		subject=name,
		goal_owner="report",
		is_group=0,
		weight=1,
		metric_type="Numeric",
		current_value=24,
		target=60,
		unit="h",
		progress=40,
		exp_start_date=date(2026, 6, 1),
		exp_end_date=date(2026, 6, 21),
		rag_status="Green",
		is_overdue=0,
		deviation=-10,
	)
	row.update(values)
	return row


class TestGoalCabinets(TestCase):
	def setUp(self):
		stack = ExitStack()
		self.addCleanup(stack.close)
		mock = stack.enter_context
		if not hasattr(frappe.local, "flags"):
			mock(patch.object(frappe.local, "flags", SimpleNamespace(in_test=True), create=True))
		mock(patch.object(frappe, "session", SimpleNamespace(user="viewer")))
		self.permission = mock(patch.object(frappe, "has_permission", return_value=True))
		self.db = mock(patch.object(frappe, "db", Mock()))
		self.db.exists.return_value = True
		self.records = mock(patch.object(frappe, "get_list", return_value=[]))
		mock(patch.object(cabinets, "nowdate", return_value=TODAY))
		mock(patch.object(api, "nowdate", return_value=TODAY))
		data, widgets = team_services()
		mock(patch.object(cabinets, "_team_services", return_value=(data, widgets)))
		mock(patch.object(widgets, "actor", return_value=frappe._dict(name="manager")))
		self.team = mock(patch.object(widgets, "team"))
		self.team.return_value = {
			"A": frappe._dict(name="A", user_id="report", employee_name="Alex"),
			"B": frappe._dict(name="B", user_id="indirect", employee_name="Bea"),
			"C": frappe._dict(name="C", user_id=None),
		}
		self.photos = mock(
			patch.object(data, "employee_photos", create=True, return_value={"B": "/files/b.png"})
		)
		mock(patch.object(widgets, "list_link", return_value=None))
		self.route = mock(patch.object(cabinets, "_map_route", return_value="/app/goal-map"))
		mock(
			patch.object(
				selection.hierarchy,
				"get_parents_of",
				side_effect=lambda names: {key: ["root"] if key == "nested" else [] for key in names},
			)
		)

	def test_dashboard_extends_current_cabinets_and_keeps_legacy_navigation(self):
		if dashboard.registry is None:
			self.assertEqual(dashboard.provide()["sources"]["Dinext"]["items"], dashboard.CARDS)
			self.assertNotIn("patches", dashboard.provide())
			registry = Mock(CABINET="My Cabinet", TEAM="My Team")
			registry.field.side_effect = lambda name, *a, **kw: {"fieldname": name}
			self.enterContext(patch.object(dashboard, "registry", registry))
		with patch.object(dashboard.registry, "INSIGHTS_VERSION", 0, create=True):
			old = dashboard.provide()
		self.assertNotIn("patches", old)
		with (
			patch.object(dashboard.registry, "INSIGHTS_VERSION", 1, create=True),
			patch.object(dashboard.registry, "_", str),
			patch.object(dashboard, "_", str),
		):
			provider = dashboard.provide()
		self.assertEqual(old["sources"], provider["sources"])
		self.assertEqual(set(provider["types"]), {"primary_goal", "team_goal_risks"})
		self.assertEqual(
			[(op["page"], op["action"], op["id"]) for op in provider["patches"]],
			[("My Cabinet", "add", "cabinet-goal"), ("My Team", "update", "team-goals")],
		)
		primary, team = (op["values"] for op in provider["patches"])
		self.assertNotIn("options", primary)
		self.assertEqual(
			loads(team["options"]),
			{"items": 5, "risks_only": 0, "show_chart": 1, "show_details": 1, "show_map": 1, "show_list": 1},
		)
		for spec in provider["types"].values():
			self.assertIn("show_chart", [field["fieldname"] for field in spec["fields"]])

	def test_no_permission_or_no_reports(self):
		self.permission.return_value = False
		self.assertIsNone(cabinets.primary_goal("My Cabinet", {}))
		self.assertIsNone(cabinets.team_goals("My Team", {}))
		self.team.assert_not_called()
		self.permission.return_value = True
		self.team.return_value = {}
		self.assertIsNone(cabinets.team_goals("My Team", {"goal_owner": "outsider"}))
		self.records.assert_not_called()

	def test_primary_ignores_the_toolbar_setting_and_counts_other_active_goals(self):
		self.records.return_value = [
			goal("nested", weight=10),
			goal("root", metric_type="Currency", currency="EUR", unit=""),
			goal("earlier", exp_end_date="2026-06-10"),
			goal("later", exp_start_date="2026-06-12"),
		]
		self.db.get_single_value.return_value = 0
		result = cabinets.primary_goal("My Cabinet", {"goal_owner": "other", "goal_type": "KPI"})
		self.db.get_single_value.assert_not_called()
		self.assertIsNone(api.get_navbar_goal())
		top = result["goal"]
		self.assertEqual(top["name"], "root")
		self.assertEqual((top["actual"], top["target"], top["unit"]), (24, 60, "EUR"))
		self.assertEqual((top["progress"], top["planned"], top["days_left"]), (40, 50, 10))
		self.assertEqual(result["other_count"], 3)
		self.assertEqual(
			result["filters"],
			{"goal_owner": "viewer", "goal_type": "KPI", "status": "Active", "name": ["!=", "root"]},
		)
		self.db.get_single_value.return_value = 1
		navbar = api.get_navbar_goal()
		self.assertEqual(navbar["name"], top["name"])
		self.assertNotIn("weight", navbar)
		self.assertNotIn("exp_end_date", navbar)

	def test_group_and_boolean_progress_and_empty_state(self):
		self.route.return_value = None
		for row in (goal("group", is_group=1), goal("bool", metric_type="Boolean")):
			self.records.return_value = [row]
			result = cabinets.primary_goal("My Cabinet", {})
			self.assertNotIn("target", result["goal"])
			self.assertEqual(result["goal"]["progress"], 40)
			self.assertFalse(result["show_map"])
		self.records.return_value = [goal("later", exp_start_date="2026-06-12")]
		result = cabinets.primary_goal("My Cabinet", {})
		self.assertIsNone(result["goal"])
		self.assertEqual(result["other_count"], 1)
		self.assertNotIn("name", result["filters"])

	def test_team_counts_every_status_before_prioritizing_and_limiting(self):
		self.records.return_value = [
			*(goal(f"regular{i}") for i in range(25)),
			goal("warning", rag_status="Yellow", deviation=-12),
			goal("unknown", rag_status=""),
			goal("late", rag_status="Red", deviation=-40),
			goal("worse", rag_status="Red", deviation=-65),
			goal("overdue", goal_owner="indirect", rag_status="Red", is_overdue=1),
		]
		result = cabinets.team_goals("My Team", {"goal_owner": "outsider", "items": 1})
		self.assertEqual(self.records.call_args.args, (GOAL,))
		self.assertEqual(self.records.call_args.kwargs["limit_page_length"], 0)
		self.assertEqual(
			self.records.call_args.kwargs["filters"],
			{"status": "Active", "goal_owner": ["in", ["indirect", "report"]]},
		)
		self.assertEqual(result["total"], 30)
		self.assertEqual(
			{entry["status"]: entry["count"] for entry in result["summary"]},
			{"Red": 3, "Yellow": 1, "Green": 25, None: 1},
		)
		self.assertEqual([row["name"] for row in result["items"]], ["overdue"])
		self.assertEqual(result["items"][0]["employee"], "Bea")
		self.assertEqual(result["items"][0]["photo"], "/files/b.png")
		self.photos.assert_called_once_with(("B",))
		result = cabinets.team_goals("My Team", {"items": 5})
		self.assertEqual([row["name"] for row in result["items"]], ["overdue", "worse", "late", "warning"])

	def test_team_filters_and_independent_view_options(self):
		self.records.return_value = [goal("ok")]
		result = cabinets.team_goals(
			"My Team",
			{
				"deadline_from": "2026-06-30",
				"deadline_to": "2026-06-01",
				"goal_type": "OKR",
				"show_chart": 0,
				"show_list": 0,
				"show_map": 0,
				"risks_only": 0,
			},
		)
		self.assertEqual(result["filters"]["goal_type"], "OKR")
		self.assertEqual(result["filters"]["exp_end_date"], ["between", ["2026-06-01", "2026-06-30"]])
		self.assertFalse(result["show_chart"] or result["show_map"] or result["show_list"])
		self.assertEqual([row["name"] for row in result["items"]], ["ok"])
		self.route.assert_not_called()
		result = cabinets.team_goals("My Team", {"show_details": 0})
		self.assertEqual(result["items"], [])
		self.assertEqual(result["total"], 1)
