// Run with --env goalHrms=true on a site with both apps.
const suite = Cypress.env("goalHrms") ? describe : describe.skip;
suite("Dinext Goals and Frappe HR", () => {
	const key = Cypress.env("hrmsKey");
	const user = "goals.cy.manager@example.com";
	const button = (label) => cy.window()
		.should((win) => expect(win.cur_frm.custom_buttons[win.__(label)], label).to.have.length(1))
		.then((win) => win.cur_frm.custom_buttons[win.__(label)][0].click());
	const form = (type, name) => {
		cy.openDesk("/app/" + type + "/" + encodeURIComponent(name));
		cy.window().its("cur_frm.doc.name").should("eq", name);
	};
	before(() => cy.login(user));

	it("links the Dinext source to an authorized appraisal and filters its goals", () => {
		form("dinext-goal", key);
		cy.window().its("frappe.boot.dinext_goals_hrms").should("be.true");
		cy.window().its("cur_frm.doc.appraisal_sync_status").should("eq", "Synchronized");
		cy.get('[data-fieldname="appraisal_links"] a').should("have.attr", "href").and("include", key);
		form("appraisal-cycle", key);
		button("View Goals");
		cy.location("pathname").should("eq", "/app/goal/view/tree");
		form("appraisal-cycle", key);
		button("View Dinext Goals");
		cy.location("pathname").should("include", "/app/dinext-goal");
		cy.window().should((win) => {
			expect(win.cur_list.doctype).to.eq("Dinext Goal");
			const fields = win.cur_list.filter_area.get().filter((f) => f[3] === key).map((f) => f[1]);
			expect(fields).to.include("appraisal_cycle");
		});
		cy.window().then((win) => win.frappe.set_route("Form", "Appraisal", key));
		cy.window().its("cur_frm.doc.doctype").should("eq", "Appraisal");
		cy.window().its("cur_frm.doc.name").should("eq", key);
		button("View Dinext Goals");
		cy.location("pathname").should("include", "/app/dinext-goal");
		cy.window().should((win) => {
			expect(win.cur_list.doctype).to.eq("Dinext Goal");
			expect(win.cur_list.data.map((row) => row.name)).to.deep.eq([key]);
			const fields = win.cur_list.filter_area.get().filter((f) => f[3] === key).map((f) => f[1]);
			expect(fields).to.include.members(["appraisal_employee", "appraisal_cycle"]);
		});
	});

	it("keeps HR status controls and redirects a child to the selected Dinext group", () => {
		cy.call("frappe.client.get_list", {
			doctype: "Goal", filters: {custom_dinext_goal: key}, fields: ["name", "progress"],
		}).then(({body}) => {
			expect(body.message).to.have.length(1);
			const goal = body.message[0];
			expect(goal.progress).to.eq(84);
			form("goal", goal.name);
			cy.window().should((win) => expect(win.cur_frm.fields_dict.progress.get_status()).to.eq("Read"));
			button("Close");
			cy.window().should((win) => {
				expect(win.cur_frm.doc.status).to.eq("Closed");
				expect(win.cur_frm.is_dirty()).to.eq(false);
			});
			button("Reopen");
			cy.window().its("cur_frm.doc.status").should("eq", "In Progress");
			button("Add Child");
			cy.window().should((win) => {
				expect(win.cur_frm.doc.doctype).to.eq("Dinext Goal");
				expect(win.cur_frm.doc.parents[0].parent_goal).to.eq(key);
				expect(win.cur_frm.doc.goal_owner).to.eq(user);
				expect(win.cur_frm.doc.include_in_appraisal).not.to.eq(1);
			});
		});
	});

	it("opens Dinext with employee and cycle context from an appraisal", () => {
		form("appraisal", key);
		button("New Dinext Goal");
		cy.window().should((win) => {
			expect(win.cur_frm.doc.doctype).to.eq("Dinext Goal");
			expect(win.cur_frm.doc.goal_owner).to.eq(user);
			expect(win.cur_frm.doc.appraisal_cycle).to.eq(key);
			expect(win.cur_frm.doc.include_in_appraisal).to.eq(1);
		});
	});
});
