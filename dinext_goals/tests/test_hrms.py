"""Integration boundaries shared with the stock HRMS app."""

from unittest.mock import patch

import frappe
from frappe.tests.utils import FrappeTestCase

from dinext_goals import campaigns
from dinext_goals.constants import GOAL
from dinext_goals.goals import lifecycle
from dinext_goals.integrations import hrms, hrms_setup
from dinext_goals.progress import engine
from dinext_goals.tests.test_campaigns import make_campaign, make_template
from dinext_goals.tests.test_workflow import act
from dinext_goals.tests.utils import (
	END,
	FINANCE,
	MANAGER,
	OUTSIDER,
	OWNER,
	OWNER_B,
	START,
	GoalTestCase,
	activate,
	as_user,
	insert_raw,
	make_goal,
	make_group,
	make_project,
)


class TestGoalIdentity(FrappeTestCase):
	def test_site_has_distinct_goal_models(self):
		self.assertEqual(GOAL, "Dinext Goal")
		self.assertEqual(frappe.get_meta(GOAL).module, "Dinext Goals")
		self.assertEqual(frappe.get_meta("Goal Parent").get_options("parent_goal"), GOAL)
		if "hrms" in frappe.get_installed_apps():
			self.assertEqual(frappe.get_meta("Goal").module, "HR")
			self.assertTrue(frappe.get_meta("Goal").is_tree)
			self.assertEqual(frappe.get_meta("Goal").get_options("custom_dinext_goal"), GOAL)


def appraisal_fixture(user, prefix):
	make_project(prefix)
	employee = insert_raw(
		"Employee",
		{"user_id": user, "employee_name": prefix, "status": "Active", "company": "Dinext"},
		name=prefix,
	).name
	kras = [insert_raw("KRA", {"title": prefix + k}, name=prefix + k).name for k in (" A", " B", " C")]
	goals = [{"kra": kra, "per_weightage": weight} for kra, weight in zip(kras, [50, 30, 20], strict=False)]
	template = insert_raw(
		"Appraisal Template",
		{"template_title": prefix},
		name=prefix,
		children={"goals": [dict(key_result_area=g["kra"], per_weightage=g["per_weightage"]) for g in goals]},
	)
	cycle = insert_raw(
		"Appraisal Cycle",
		{
			"cycle_name": prefix,
			"company": "Dinext",
			"status": "In Progress",
			"start_date": START,
			"end_date": END,
			"kra_evaluation_method": "Automated Based on Goal Progress",
		},
		name=prefix,
		children={"appraisees": [{"employee": employee, "appraisal_template": template.name}]},
	)
	insert_raw(
		"Appraisal",
		{
			"employee": employee,
			"company": "Dinext",
			"appraisal_template": template.name,
			"appraisal_cycle": cycle.name,
			"rate_goals_manually": 0,
			"self_score": 4,
			"avg_feedback_score": 3,
		},
		name=prefix,
		children={"appraisal_kra": goals},
	)
	return kras


class TestGoalPublication(GoalTestCase):
	def setUp(self):
		super().setUp()
		if not hrms.installed():
			self.skipTest("Requires HRMS")
		self.key = "_GT Appraisal " + frappe.generate_hash(length=8)
		self.kras = appraisal_fixture(OWNER, self.key)
		self.fields = {
			"company": "Dinext",
			"include_in_appraisal": 1,
			"appraisal_cycle": self.key,
			"appraisal_kra": self.kras[0],
		}

	def approved(self, progress, kra=0, **options):
		doc = make_goal(
			self.key, **{**self.fields, "appraisal_kra": self.kras[kra], "current_value": progress, **options}
		)
		activate(doc.name)
		engine.recalculate(doc.name)
		return self.reload(doc.name)

	def target(self, doc):
		name = frappe.db.get_value("Goal", {"custom_dinext_goal": doc.name}, "name")
		self.assertTrue(name, self.reload(doc.name).appraisal_sync_error)
		return frappe.get_doc("Goal", name)

	def test_signature_keeps_unselected_goals_and_covers_selected_kra(self):
		from dinext_common.workflow_approval.engine import get_content_fingerprint

		doc = make_goal(self.key)
		workflow = frappe.get_doc("Workflow", "Goal Approval")
		plain = get_content_fingerprint(doc, workflow).canonical_json
		self.assertNotIn("appraisal_kra", plain)
		self.assertNotIn("include_in_appraisal", plain)
		doc.update(self.fields)
		doc.save()
		selected = get_content_fingerprint(doc, workflow).digest
		doc.appraisal_kra = self.kras[1]
		self.assertNotEqual(get_content_fingerprint(doc, workflow).digest, selected)

	def test_real_workflow_publishes_only_on_approval(self):
		parent = make_group(self.key, owner=MANAGER)
		doc = make_goal(self.key, parents=[parent.name], current_value=45, **self.fields)
		with patch.dict(frappe.local.conf, enable_parallel_workflow_approval=True):
			act(OWNER, doc.name, "Submit for Approval")
			act(MANAGER, doc.name, "Approve")
			self.assertFalse(frappe.db.exists("Goal", {"custom_dinext_goal": doc.name}))
			act(FINANCE, doc.name, "Approve")
		self.assertEqual(self.target(doc).progress, 45)
		self.assertEqual(hrms.review_link(doc.name), self.key)
		with as_user(OUTSIDER), self.assertRaises(frappe.PermissionError):
			hrms.retry(doc.name)

	def test_rollup_weighted_score_and_standard_average(self):
		group = make_group(self.key, **self.fields)
		first = make_goal("A", parents=[group.name], weight=60, current_value=90)
		second = make_goal("B", parents=[group.name], weight=40, current_value=75)
		for name in [first.name, second.name, group.name]:
			activate(name)
		engine.recalculate(group.name)
		target = self.target(group)
		self.assertEqual(target.progress, 84)
		self.assertFalse(target.is_group or target.parent_goal)
		nodes = hrms.tree_children("Goal", "All Goals", True, employee=self.key, appraisal_cycle=self.key)
		self.assertEqual([(node.dinext_goal, node.dinext_group) for node in nodes], [(group.name, 1)])
		self.assertEqual(frappe.db.count("Goal", {"appraisal_cycle": self.key}), 1)
		self.approved(90, 1)
		full = self.approved(130, 2)
		self.assertEqual(self.target(full).progress, 100)
		review = frappe.get_doc("Appraisal", self.key)
		self.assertEqual((review.goal_score_percentage, review.total_score), (89, 4.45))
		self.assertEqual((review.self_score, review.avg_feedback_score), (4, 3))
		self.approved(76)
		review.reload()
		self.assertEqual(review.appraisal_kra[0].goal_completion, 80)
		with as_user(OWNER):
			first = self.reload(first.name)
			first.current_value = 60
			first.save()
		self.assertEqual(self.target(group).progress, 66)
		frappe.db.set_value(GOAL, second.name, "current_value", 100)
		engine.recalculate(second.name)
		self.assertEqual(self.target(group).progress, 76)

	def test_eligibility_and_overlap(self):
		for values in ({"owner": OWNER_B}, {"appraisal_kra": None}, {"exp_end_date": "2027-01-01"}):
			with self.assertRaises(frappe.ValidationError):
				make_goal(self.key, **{**self.fields, **values})
		group = make_group(self.key, **self.fields)
		with self.assertRaises(frappe.ValidationError):
			make_goal(self.key, parents=[group.name], **self.fields)
		other = make_group(self.key, **self.fields)
		with self.assertRaises(frappe.ValidationError):
			make_goal(self.key, parents=[group.name, other.name])
		middle = make_group(self.key)
		make_goal(self.key, parents=[middle.name], **self.fields)
		middle.append("parents", {"parent_goal": group.name})
		with self.assertRaises(frappe.ValidationError):
			middle.save()
		make_goal(self.key, owner=OWNER_B)
		self.assertFalse(frappe.db.exists("Goal", {"appraisal_cycle": self.key}))

	def test_protected_hr_content_and_status(self):
		from hrms.hr.doctype.goal.goal import update_progress, update_status

		doc = self.approved(35)
		target = self.target(doc)
		with self.assertRaises(frappe.PermissionError):
			frappe.copy_doc(target).insert(ignore_permissions=True)
		with self.assertRaises(frappe.PermissionError):
			update_progress(99, target.name)
		with self.assertRaises(frappe.PermissionError):
			target.goal_name = "Not allowed"
			target.save()
		for status, counted in (("Closed", 35), ("Archived", 0)):
			update_status(status, [target.name])
			self.assertEqual(frappe.get_doc("Appraisal", self.key).appraisal_kra[0].goal_completion, counted)
			frappe.db.set_value(GOAL, doc.name, "current_value", 65)
			engine.recalculate(doc.name)
			self.assertEqual(self.target(doc).progress, 35)
		update_status("", [target.name])
		self.assertEqual(self.target(doc).progress, 65)
		self.assertEqual(self.reload(doc.name).appraisal_sync_status, "Synchronized")

	def test_failed_refresh_retry_hold_and_cancel(self):
		doc = self.approved(27)
		name = self.target(doc).name
		frappe.db.set_value(GOAL, doc.name, "current_value", 41)
		with patch.object(engine.Calculator, "_calculate", side_effect=frappe.ValidationError("failed")):
			engine.recalculate(doc.name)
		self.assertEqual(self.target(doc).progress, 27)
		self.assertEqual(self.reload(doc.name).appraisal_sync_status, "Error")
		with (
			patch.object(hrms, "_eligible", side_effect=frappe.ValidationError("retry")),
			patch.object(frappe, "log_error"),
		):
			self.assertEqual(hrms.retry(doc.name), "Error")
		self.assertEqual(self.target(doc).progress, 27)
		self.assertEqual(hrms.retry(doc.name), "Synchronized")
		self.assertEqual(self.target(doc).name, name)
		lifecycle.apply_lifecycle_action(self.reload(doc.name), "hold")
		frappe.db.set_value(GOAL, doc.name, "current_value", 77)
		engine.recalculate(doc.name)
		self.assertEqual(self.target(doc).progress, 41)
		lifecycle.apply_lifecycle_action(self.reload(doc.name), "resume")
		self.assertEqual(self.target(doc).progress, 77)
		lifecycle.apply_lifecycle_action(self.reload(doc.name), "cancel")
		self.assertEqual(self.target(doc).status, "Archived")

	def test_cancelled_appraisal_is_preserved(self):
		archive = self.key + " Cancelled"
		insert_raw(
			"Appraisal",
			{
				"employee": self.key,
				"company": "Dinext",
				"appraisal_cycle": self.key,
				"docstatus": 2,
				"total_score": 4,
			},
			name=archive,
			children={
				"appraisal_kra": [
					{"kra": self.kras[0], "per_weightage": 100, "goal_completion": 80, "goal_score": 80},
				]
			},
		)
		doc = self.approved(50)
		self.assertEqual(self.target(doc).progress, 50)
		self.assertEqual(frappe.get_doc("Appraisal", archive).total_score, 4)
		self.assertEqual(frappe.get_doc("Appraisal", self.key).appraisal_kra[0].goal_completion, 50)

	def test_closed_and_submitted_results_stay_fixed(self):
		doc = self.approved(44)
		lifecycle.apply_lifecycle_action(doc, "close")
		self.assertEqual(self.target(doc).status, "Closed")
		second = self.approved(72)
		frappe.db.set_value("Appraisal", self.key, "docstatus", 1)
		frappe.db.set_value(GOAL, second.name, "current_value", 81)
		engine.recalculate(second.name)
		self.assertEqual(self.target(second).progress, 72)
		self.assertEqual(self.reload(second.name).appraisal_sync_status, "Finalized")
		self.assertEqual(frappe.get_doc("Appraisal", self.key).appraisal_kra[0].goal_completion, 58)

	def test_manual_scoring_and_completed_cycle(self):
		review = frappe.get_doc("Appraisal", self.key)
		review.rate_goals_manually = 1
		review.db_update()
		frappe.db.delete("Appraisal KRA", {"parent": self.key})
		row = review.append("goals", {"kra": self.kras[0], "per_weightage": 100, "score": 3})
		row.db_insert()
		doc = self.approved(80)
		self.assertEqual(self.target(doc).progress, 80)
		review.reload()
		self.assertEqual((review.goals[0].score, review.total_score), (3, 3))
		frappe.db.set_value("Appraisal Cycle", self.key, "status", "Completed")
		frappe.db.set_value(GOAL, doc.name, "current_value", 90)
		engine.recalculate(doc.name)
		self.assertEqual(self.target(doc).progress, 80)
		self.assertEqual(self.reload(doc.name).appraisal_sync_status, "Finalized")

	def test_campaign_propagates_cycle_and_template_selection(self):
		template = make_template(name=self.key)
		template.items[0].include_in_appraisal = 1
		template.items[0].appraisal_kra = self.kras[1]
		template.save()
		campaign = make_campaign(
			[{"goal_owner": OWNER, "template": template.name}], appraisal_cycle=self.key, period_start=START
		)
		campaigns.run_campaign(campaign.name)
		root = frappe.get_doc(GOAL, {"goal_template": self.key, "is_group": 1})
		self.assertEqual((root.appraisal_cycle, root.appraisal_kra), (self.key, self.kras[1]))
		self.assertEqual(frappe.db.count(GOAL, {"goal_template": self.key, "include_in_appraisal": 1}), 1)

	def test_migrated_child_keeps_tree_and_updates_parent(self):
		common = {
			"employee": self.key,
			"goal_name": self.key,
			"company": "Dinext",
			"start_date": START,
			"end_date": END,
			"status": "In Progress",
			"progress": 25,
			"appraisal_cycle": self.key,
			"kra": self.kras[0],
		}
		parent = insert_raw("Goal", {**common, "is_group": 1, "lft": 1, "rgt": 4}, name=self.key)
		child = insert_raw(
			"Goal",
			{**common, "parent_goal": parent.name, "old_parent": parent.name, "lft": 2, "rgt": 3},
			name=self.key + " leaf",
		)
		hrms_setup.adopt_open_goals()
		child.reload()
		frappe.db.set_value(GOAL, child.custom_dinext_goal, "current_value", 75)
		engine.recalculate(child.custom_dinext_goal)
		child.reload()
		parent.reload()
		self.assertEqual((child.progress, parent.progress), (75, 75))
		self.assertEqual(child.parent_goal, parent.name)
		self.assertEqual(
			self.reload(child.custom_dinext_goal).parents[0].parent_goal, parent.custom_dinext_goal
		)
		self.assertEqual(frappe.get_doc("Appraisal", self.key).appraisal_kra[0].goal_completion, 75)

	def test_migrate_legacy_once(self):
		before = insert_raw(
			"Goal",
			{
				"employee": self.key,
				"goal_name": self.key,
				"company": "Dinext",
				"start_date": START,
				"end_date": END,
				"status": "In Progress",
				"progress": 42,
				"appraisal_cycle": self.key,
				"kra": self.kras[0],
			},
			name=self.key,
		)
		hrms_setup.adopt_open_goals()
		hrms_setup.adopt_open_goals()
		before.reload()
		doc = self.reload(before.custom_dinext_goal)
		self.assertEqual((doc.goal_owner, doc.current_value), (OWNER, 42))
		self.assertEqual(frappe.db.count(GOAL, {"legacy_hr_goal": before.name}), 1)


class TestGoalsWithoutHR(GoalTestCase):
	def test_unselected_goal_runs_without_hrms(self):
		with patch.object(hrms, "installed", return_value=False), patch.object(hrms, "_publish") as publish:
			doc = make_goal("_GT Standalone goal", current_value=37, owner=OWNER_B)
			activate(doc.name)
			engine.recalculate(doc.name)
			self.assertEqual(self.reload(doc.name).progress, 37)
			publish.assert_not_called()
			with self.assertRaises(frappe.ValidationError):
				make_goal("_GT Requires HRMS", include_in_appraisal=1)
