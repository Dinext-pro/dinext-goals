"""Keep the standard HR tree, statuses and appraisal calculation."""

import frappe
from hrms.hr.doctype.goal.goal import Goal


class ManagedGoal(Goal):
	def update_parent_progress(self, old_parent=None):
		# A migrated HR child still has its original parent in the HR tree. The
		# Dinext engine publishes that parent's weighted result in the same transaction.
		if self.parent_goal and self.get("custom_dinext_goal"):
			return
		return super().update_parent_progress(old_parent)

	def update_goal_progress_in_appraisal(self):
		if not self.get("custom_dinext_goal"):
			return super().update_goal_progress_in_appraisal()
		if not self.appraisal_cycle:
			return
		review = frappe.db.get_value(
			"Appraisal",
			{"employee": self.employee, "appraisal_cycle": self.appraisal_cycle, "docstatus": 0},
			"name",
			for_update=True,
		)
		if review:
			frappe.get_doc("Appraisal", review, for_update=True).set_goal_score(update=True)
