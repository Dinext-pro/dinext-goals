"""Acceptance against the paired versions of Dinext Common and HRMS."""

import frappe

from dinext_common.workflow_approval.engine import get_content_fingerprint
from dinext_goals.tests.test_hrms import appraisal_fixture
from dinext_goals.tests.utils import OWNER, GoalTestCase, make_goal


class TestAppraisalFingerprint(GoalTestCase):
	def test_signature_keeps_unselected_goals_and_covers_selected_kra(self):
		key = "_GT Appraisal " + frappe.generate_hash(length=8)
		kras = appraisal_fixture(OWNER, key)
		doc = make_goal(key)
		workflow = frappe.get_doc("Workflow", "Goal Approval")
		plain = get_content_fingerprint(doc, workflow).canonical_json
		self.assertNotIn("appraisal_kra", plain)
		self.assertNotIn("include_in_appraisal", plain)

		doc.update({
			"company": "Dinext",
			"include_in_appraisal": 1,
			"appraisal_cycle": key,
			"appraisal_kra": kras[0],
		})
		doc.save()
		selected = get_content_fingerprint(doc, workflow).digest
		doc.appraisal_kra = kras[1]
		self.assertNotEqual(get_content_fingerprint(doc, workflow).digest, selected)
