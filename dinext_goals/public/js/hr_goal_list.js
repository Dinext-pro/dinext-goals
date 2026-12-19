(() => {
	const settings = frappe.listview_settings.Goal;
	settings.primary_action = () => dinext_goals.new_from_hr();
	settings.onload = function (list) {
		this.primary_action = () => {
			const context = {};
			for (const [, field, op, value] of list.filter_area.get()) {
				if (op === "=" && ["employee", "company", "appraisal_cycle", "kra"].includes(field)) context[field] = value;
			}
			return dinext_goals.new_from_hr(context);
		};
		const group = list.page.add_custom_button_group(__("Update Status"));
		for (const [label, status] of [
			[__("Archive"), "Archived"], [__("Close"), "Closed"],
			[__("Unarchive"), "Unarchived"], [__("Reopen"), "Reopened"],
		]) {
			list.page.add_custom_menu_item(group, label, () => this.trigger_update_status_dialog(status, list));
		}
	};
})();
