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

	const goalMap = (win) => win.document.querySelector('[data-page-route="goal-map"]').goal_map;

	it("opens the employee's branches from both widgets and keeps map filters", () => {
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
		cy.intercept("**/api/method/dinext_goals.api.get_goal_map*").as("goalMap");
		cy.get(personal + " .dx-goal-map").click();
		cy.location("pathname").should("eq", "/app/goal-map");
		cy.wait("@goalMap").then(({ request, response }) => {
			const filters = new URLSearchParams(request.body);
			expect(filters.get("root")).to.be.null;
			expect(JSON.parse(filters.get("goal_owner"))).to.deep.equal([fixture.employee]);
			const trees = response.body.message.trees;
			expect(trees.map((node) => node.name)).to.include(fixture.primary);
			const group = trees.find((node) => node.name === fixture.group);
			expect(group.children[0].name).to.equal(fixture.middle);
			expect(group.children[0].children[0].name).to.equal(fixture.leaf);
		});
		cy.get(".dinext-goal-map-chart canvas").should("exist");
		cy.window().should((win) => {
			expect(goalMap(win).trees.map((node) => node.name)).to.include(fixture.group);
		});

		cy.login(fixture.lead, fixture.password);
		cy.openDesk("/app/my-team");
		dashboard("My Team", "team-goals").then((data) => {
			expect(data.total).to.equal(8);
			expect(data.items.map((row) => row.name)).to.deep.equal([fixture.risk]);
		});
		cy.get(team + " .dx-team-goal").should("contain.text", "Overdue").and("contain.text", "Просрочена");
		cy.get(team + " .dx-team-goal .avatar").should("be.visible");
		cy.get(team + " .dx-goal-map").click();
		cy.location("pathname").should("eq", "/app/goal-map");
		cy.window().should((win) => {
			expect(goalMap(win).trees.map((node) => node.name)).to.include(fixture.group);
		});
		cy.window().then(async (win) => {
			const { filters } = goalMap(win);
			await filters.status.set_value(["Draft"]);
			filters.status.df.change();
			await filters.period_from.set_value(fixture.period);
			await filters.period_to.set_value(fixture.period);
		});
		cy.window().then((win) => win.frappe.set_route("my-team"));
		cy.location("pathname").should("eq", "/app/my-team");
		cy.get(team + " .dx-goal-map").click();
		cy.window().should((win) => {
			const map = goalMap(win);
			expect(map.get_filters()).to.include({ period_from: fixture.period, period_to: fixture.period });
			expect(map.get_filters().status).to.deep.equal(["Draft"]);
			expect(map.get_filters().goal_owner).to.deep.equal([fixture.employee]);
			expect(map.trees.map((node) => node.name)).not.to.include(fixture.primary);
		});
		cy.openDesk("/app/my-team");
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
