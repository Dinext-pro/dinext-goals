// Use --env goalCabinets=true for a standalone run of this spec.
describe("Goal summaries in the portal", () => {
	let fixture;
	const personal = '[data-portal-widget="cabinet-goal"]';
	const team = '[data-portal-widget="team-goals"]';
	const dashboard = (workspace, id) =>
		cy.call("dinext_common.dinext_dashboard.api.get_dashboard", { workspace })
			.then(({ body }) => body.message.widgets.find((widget) => widget.id === id).data);

	before(() => {
		cy.task("goalCabinetSeed", null, { log: false, timeout: 180000 }).then((data) => {
			fixture = data;
		});
	});
	after(() => {
		if (fixture) cy.task("goalCabinetCleanup", fixture.key, { timeout: 180000 });
	});

	it("opens the active goal tree and prioritizes an older overdue goal in the manager's team", () => {
		cy.login(fixture.employee, fixture.password);
		cy.openDesk("/app/my-cabinet");
		dashboard("My Cabinet", "cabinet-goal").then((data) => {
			expect(data.goal.name).to.equal(fixture.primary);
			expect(data.goal.progress).to.equal(40);
			expect(data.goal.planned).to.equal(25);
			expect(data.other_count).to.equal(7);
		});
		cy.get(personal).should("contain.text", "24 / 60 h").and("contain.text", "Primary");
		cy.get(personal + " .dx-track i").should("be.visible");
		// Reproduce an uncached Link title arriving after the initial map request.
		cy.window().then((win) => {
			const utils = win.frappe.utils;
			const lookup = utils.get_link_title.bind(utils);
			const fetchTitle = utils.fetch_link_title.bind(utils);
			const primary = (type, name) => type === "Dinext Goal" && name === fixture.primary;
			cy.stub(utils, "get_link_title").callsFake((...args) => primary(...args) ? null : lookup(...args));
			cy.stub(utils, "fetch_link_title").callsFake(async (...args) => {
				if (primary(...args)) await Cypress.Promise.delay(1500);
				return fetchTitle(...args);
			});
		});
		cy.intercept("**/api/method/dinext_goals.api.get_goal_map*").as("goalMap");
		cy.get(personal + " .dx-goal-map").click();
		cy.location("pathname").should("eq", "/app/goal-map");
		cy.wait("@goalMap").then(({ request, response }) => {
			const filters = new URLSearchParams(request.body);
			expect(filters.get("root"), "Goal map root in " + request.body).to.equal(fixture.primary);
			expect(response.body.message.trees.map((node) => node.name)).to.deep.equal([fixture.primary]);
		});
		cy.get(".dinext-goal-map-chart canvas").should("exist");
		cy.window().should((win) => {
			const map = win.document.querySelector('[data-page-route="goal-map"]').goal_map;
			expect(map.trees.map((node) => node.name)).to.deep.equal([fixture.primary]);
		});

		cy.login(fixture.lead, fixture.password);
		cy.openDesk("/app/my-team");
		dashboard("My Team", "team-goals").then((data) => {
			expect(data.total).to.equal(8);
			expect(data.items.map((row) => row.name)).to.deep.equal([fixture.risk]);
		});
		cy.get(team + " .dx-team-goal").should("contain.text", "Overdue").and("contain.text", "Просрочена");
		cy.get(team + " .dx-team-goal .avatar").should("be.visible");
		cy.get(team + " .dx-goal-status.dx-negative").click();
		cy.location("pathname").should("include", "/app/dinext-goal");
		cy.window().should((win) => {
			expect(win.cur_list.data.map((row) => row.name)).to.deep.equal([fixture.risk]);
		});
		cy.openDesk("/app/my-team");
		cy.get(team + " .dx-goal-subject").click();
		cy.window().its("cur_frm.doc.name").should("eq", fixture.risk);
		cy.noPermissionDialog();
	});
});
