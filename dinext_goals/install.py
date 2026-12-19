"""Install / migrate hooks for Dinext Goals."""

import frappe

from dinext_goals.constants import SETTINGS

PREVIOUS_WORKSPACE = "Цели"


SETTINGS_DEFAULTS = {"yellow_threshold": 10, "red_threshold": 25, "enable_daily_recalculation": 1}


def ensure_settings_defaults() -> None:
	"""Single DocType defaults are not stored until the first save; seed them once."""
	if frappe.db.get_single_value(SETTINGS, "red_threshold"):
		return
	for field, value in SETTINGS_DEFAULTS.items():
		frappe.db.set_single_value(SETTINGS, field, value)


def after_install() -> None:
	from dinext_goals.integrations.hrms_setup import setup

	ensure_settings_defaults()
	setup()


def drop_previous_workspace() -> None:
	"""The workspace document is Goals. Drop the earlier Russian-named copy so the sidebar shows one page."""
	if frappe.db.exists("Workspace", PREVIOUS_WORKSPACE):
		frappe.delete_doc("Workspace", PREVIOUS_WORKSPACE, force=True, ignore_permissions=True)


def after_migrate() -> None:
	ensure_settings_defaults()
	drop_previous_workspace()
	from dinext_goals.integrations.hrms_setup import setup

	setup()
