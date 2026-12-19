(() => {
	function links(frm) {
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
	}
	if (dinext_goals.appraisal_links_registered) return;
	dinext_goals.appraisal_links_registered = true;
	frappe.ui.form.on("Appraisal", {add_custom_buttons: links});
	frappe.ui.form.on("Appraisal Cycle", {show_custom_buttons: links});
})();
