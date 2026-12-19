(() => {
	const settings = frappe.treeview_settings.Goal;
	settings.get_tree_nodes = "dinext_goals.integrations.hrms.tree_children";
	const onload = settings.onload;
	settings.onload = function (view) {
		view.new_node = () => {
			const node = view.tree?.get_selected_node();
			const value = (key) => view.page.fields_dict[key]?.get_value();
			return dinext_goals.new_from_hr({
				employee: value("employee"), company: value("company"), appraisal_cycle: value("appraisal_cycle"),
				parent_goal: node && !node.is_root && node.data.dinext_group ? node.data.value : null,
			});
		};
		return onload.call(this, view);
	};
	// Keep tree filters and HR details. Progress always comes from the source.
	settings.extend_toolbar = false;
	settings.toolbar = [
		{
			label: __("Details"),
			condition: (node) => !node.is_root,
			click: (node) => frappe.set_route("Form", "Goal", node.data.value),
		},
		{
			label: __("Open in Dinext"),
			condition: (node) => !node.is_root && node.data.dinext_goal,
			click: (node) => frappe.set_route("Form", "Dinext Goal", node.data.dinext_goal),
		},
		{
			label: __("Add Child"),
			condition: (node) => !node.is_root && node.data.dinext_group && frappe.model.can_create("Dinext Goal"),
			click: (node) => dinext_goals.new_from_hr({parent_goal: node.data.value}),
		},
	];
})();
