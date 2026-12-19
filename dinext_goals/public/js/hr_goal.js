frappe.ui.form.on("Goal", {
	refresh(frm) {
		if (frm.is_new()) return dinext_goals.new_from_hr(frm.doc);
		for (const field of frm.fields) {
			if (field.df.read_only_depends_on) {
				frm.set_df_property(field.df.fieldname, "read_only_depends_on", "eval:true");
			}
		}
		frm.toggle_enable("*", false);
		frm.disable_save();
		const source = frm.doc.custom_dinext_goal;
		if (source && frm.doc.status === "Completed" && frm.perm[0]?.write) {
			for (const [label, status] of [[__("Close"), "Closed"], [__("Archive"), "Archived"]]) {
				frm.add_custom_button(label, () => frm.set_value("status", status).then(() => frm.save()), __("Status"));
			}
		}
		if (!source || !frappe.model.can_read("Dinext Goal")) return;
		frm.add_custom_button(__("Open in Dinext"), () => frappe.set_route("Form", "Dinext Goal", source));
		if (frappe.model.can_create("Dinext Goal")) {
			frappe.db.get_list("Dinext Goal", { filters: {name: source, is_group: 1}, limit: 1 }).then((rows) => {
				if (rows.length && frm.doc.custom_dinext_goal === source) {
					frm.add_custom_button(__("Add Child"), () =>
						dinext_goals.new_from_hr({parent_goal: frm.doc.name}));
				}
			});
		}
	},
});
