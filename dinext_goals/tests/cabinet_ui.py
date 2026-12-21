"""Bench-only fixtures for the goal links in both cabinets."""

import re

import frappe
from dinext_common.tests import portal_cabinet_ui
from frappe.utils import add_days, add_months, getdate, nowdate

from dinext_goals.constants import GOAL, ROLE_MANAGER, ROLE_OWNER
from dinext_goals.progress import engine
from dinext_goals.tests.utils import activate, make_goal, make_group


def seed():
	fixture = portal_cabinet_ui.seed()
	key = fixture["key"]
	try:
		employee = fixture["employee"]
		manager = fixture["lead"]
		frappe.get_doc("User", employee).add_roles(ROLE_OWNER)
		frappe.get_doc("User", manager).add_roles(ROLE_OWNER, ROLE_MANAGER)
		company = frappe.db.get_value("Employee", {"user_id": employee}, "company")

		def add(label, *, owner=employee, due=9, amount=60, weight=1):
			doc = make_goal(
				f"Cabinet goals {key} {label}",
				owner=owner,
				company=company,
				exp_start_date=add_days(nowdate(), -3),
				exp_end_date=add_days(nowdate(), due),
				current_value=amount,
				target=60,
				unit="h",
				weight=weight,
			)
			activate(doc.name)
			engine.recalculate(doc.name)
			return doc.name

		# The overdue goal is older than the regular goals and outside the primary goal's date window.
		fixture["risk"] = add("Overdue", due=-1, amount=0)
		add("Manager", owner=manager, due=-1, amount=0)
		fixture["primary"] = add("Primary", amount=24, weight=10)
		for index in range(6):
			add(str(index))
		group = make_group(f"Cabinet goals {key} Group", owner=employee, company=company)
		middle = make_group(
			f"Cabinet goals {key} Subgroup", owner=employee, company=company, parents=[group.name]
		)
		day = getdate(add_months(nowdate(), -2))
		leaf = make_goal(
			f"Cabinet goals {key} Leaf",
			owner=employee,
			company=company,
			parents=[middle.name],
			exp_start_date=day,
			exp_end_date=day,
		)
		fixture.update(group=group.name, middle=middle.name, leaf=leaf.name, period=day.strftime("%Y-%m"))
		frappe.db.commit()
		return fixture
	except Exception:
		frappe.db.rollback()
		cleanup(key)
		raise


def cleanup(key):
	portal_cabinet_ui.guard()
	if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9]{9}", key):
		raise ValueError("Invalid goal fixture key")
	for name in frappe.get_all(GOAL, filters={"subject": ["like", f"Cabinet goals {key} %"]}, pluck="name"):
		frappe.delete_doc(GOAL, name, ignore_permissions=True, force=True, delete_permanently=True)
	return portal_cabinet_ui.cleanup(key)
