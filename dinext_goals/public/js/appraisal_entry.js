// Keep HR entry points while creating the only editable goal in Dinext.
frappe.provide("dinext_goals");

dinext_goals.new_from_hr = async function (context = {}) {
	if (!frappe.model.can_create("Dinext Goal")) {
		frappe.throw(__("You need permission to create a Dinext Goal."));
	}
	const { employee, company, appraisal_cycle, parent_goal, kra } = context;
	const values = {};
	if (company) values.company = company;
	if (employee) {
		const { message } = await frappe.db.get_value("Employee", employee, ["user_id", "company"]);
		if (message?.user_id) values.goal_owner = message.user_id;
		if (message?.company) values.company = message.company;
	}
	if (appraisal_cycle && !parent_goal) {
		values.include_in_appraisal = 1;
		values.appraisal_cycle = appraisal_cycle;
		if (kra) values.appraisal_kra = kra;
	}
	let parent;
	if (parent_goal) {
		const { message } = await frappe.db.get_value("Goal", parent_goal, "custom_dinext_goal");
		parent = message?.custom_dinext_goal;
		if (!parent) frappe.throw(__("This HRMS goal has no Dinext group."));
		const source = await frappe.db.get_value("Dinext Goal", parent, ["is_group", "goal_owner", "company"]);
		if (!source.message?.is_group) frappe.throw(__("Only a group may have child goals."));
		values.goal_owner = source.message.goal_owner;
		values.company = source.message.company;
	}
	return frappe.new_doc("Dinext Goal", {}, (doc) => {
		Object.assign(doc, values);
		if (parent) frappe.model.add_child(doc, "parents").parent_goal = parent;
	});
};

dinext_goals.add_appraisal_links = function (frm) {
	if (frm.is_new()) return;
	const filters = { appraisal_cycle: frm.doc.appraisal_cycle || frm.doc.name };
	if (frm.doc.employee) filters.appraisal_employee = frm.doc.employee;
	const context = { company: frm.doc.company, appraisal_cycle: filters.appraisal_cycle };
	if (frm.doc.employee) context.employee = frm.doc.employee;
	if (frappe.model.can_read("Dinext Goal")) {
		frm.remove_custom_button(__("View Goals"));
		frm.add_custom_button(__("View Goals"), () => frappe.set_route("List", "Dinext Goal", filters));
		frm.add_custom_button(__("HRMS Goal Tree"), () => {
			frappe.route_options = context;
			frappe.set_route("Tree", "Goal");
		});
	}
	if (frappe.model.can_create("Dinext Goal") && frm.doc.status !== "Completed" && !frm.doc.docstatus) {
		frm.add_custom_button(__("New Dinext Goal"), () => dinext_goals.new_from_hr(context));
	}
};
