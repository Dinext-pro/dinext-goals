"""Keep the real goal access query on a bench that predates the portal extension."""

from unittest.mock import Mock

import frappe

from dinext_goals import cabinets, dashboard


def team_services():
	if dashboard.registry is not None:
		return cabinets._team_services()
	data = Mock()
	data.read.side_effect = lambda dt, fields, filters: frappe.get_list(
		dt, fields=fields, filters=filters, limit_page_length=0
	)
	data.item_limit.side_effect = lambda options, default: options.get("items", default)
	return data, Mock()
