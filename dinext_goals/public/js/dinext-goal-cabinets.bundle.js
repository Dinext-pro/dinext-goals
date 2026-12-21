const { register, el, link, avatar, bar } = dinext_common.dashboard.insights;

const number = (value, digits = 2) =>
	value == null ? "—" : format_number(value, null, Number.isInteger(value) ? 0 : digits);

function status(key) {
	return {
		Red: __("Off track"),
		Yellow: __("At risk"),
		Green: __("On track"),
	}[key] || __("No RAG status");
}

function tone(key) {
	return key === "Red" ? "dx-negative" : key === "Green" ? "dx-positive" : "";
}

function subject(parent, goal) {
	link(parent, {
		parts: ["Form", "Dinext Goal", goal.name],
		label: goal.subject || goal.name,
	}, "btn-reset text-left text-wrap text-break font-weight-bold dx-goal-subject");
}

function tree(parent, owner) {
	link(parent, {
		parts: ["goal-map"],
		filters: { goal_owner: [owner], from_goal_widget: true },
		label: __("Goal Map"),
	}, "btn btn-link btn-xs dx-goal-map");
}

function list(parent, enabled, label, filters, classes) {
	if (enabled) link(parent, { parts: ["List", "Dinext Goal"], label, filters }, "btn-reset " + classes);
	else el(parent, "span", label, classes);
}

function progress(goal) {
	return __("Progress {0}% · plan {1}%", [number(goal.progress, 1), number(goal.planned, 1)]);
}

function deadline(goal) {
	if (!goal.due) return "";
	const due = __("Due {0}", [frappe.datetime.str_to_user(goal.due)]);
	if (goal.days_left == null) return due;
	if (goal.days_left === 0) return __("Due today");
	if (goal.days_left === 1) return __("Due tomorrow");
	return [due, __("{0} days left", [number(goal.days_left)])].join(" · ");
}

register("primary_goal", (parent, data) => {
	const goal = data.goal;
	if (goal) {
		subject(parent, goal);
		const line = el(parent, "div", "", "dx-line flex-wrap");
		if (goal.target != null) {
			const metric = el(line, "div", "", "text-break");
			el(metric, "span", number(goal.actual), "dx-metric");
			el(metric, "span", " / " + [number(goal.target), goal.unit].filter(Boolean).join(" "));
			metric.setAttribute("title", __("Actual / Target"));
		} else {
			el(line, "strong", number(goal.progress, 1) + "%", "dx-metric");
		}
		el(line, "span", status(goal.rag_status), tone(goal.rag_status));
		if (data.show_chart) bar(parent, goal.progress, goal.planned);
		el(parent, "div", progress(goal), "dx-meta");
		if (data.show_details && goal.due) el(parent, "div", deadline(goal), "dx-meta");
	} else {
		el(parent, "div", __("No active goal for today"), "dx-meta");
	}
	const links = el(parent, "div", "", "dx-line flex-wrap");
	const label = goal ? __("Other active goals") : __("Active Goals");
	list(links, data.show_list && data.other_count, label + " · " + number(data.other_count),
		data.filters, "small dx-goal-list");
	if (data.show_map && data.goal_owner) tree(links, data.goal_owner);
});

register("team_goal_risks", (parent, data) => {
	const counts = el(parent, "div", "", "dx-line flex-wrap");
	list(counts, data.show_list && data.total, __("Active Goals") + " · " + number(data.total),
		data.filters, "font-weight-bold dx-goal-list");
	for (const { status: key, count } of data.summary) {
		list(counts, data.show_list && count, status(key) + " · " + number(count),
			{ ...data.filters, rag_status: key || ["is", "not set"] }, "small dx-goal-status " + tone(key));
	}
	if (!data.total) el(parent, "div", __("No goals match the filters"), "dx-meta");
	else if (data.show_details && !data.items.length) el(parent, "div", __("No goals at risk"), "dx-meta");
	for (const goal of data.items) {
		const row = el(parent, "div", "", "dx-entry dx-team-goal");
		avatar(row, goal.employee, goal.photo);
		const body = el(row, "div", "", "flex-grow-1 text-break");
		const heading = el(body, "div", "", "dx-line");
		subject(heading, goal);
		if (data.show_map && goal.goal_owner) tree(heading, goal.goal_owner);
		const info = el(body, "div", "", "dx-meta");
		el(info, "span", goal.employee + " · ");
		el(info, "span", goal.overdue ? __("Overdue", null, "Dinext Goal") : status(goal.rag_status), tone(goal.rag_status));
		el(info, "span", " · " + [progress(goal), deadline(goal)].filter(Boolean).join(" · "));
		if (data.show_chart) bar(body, goal.progress, goal.planned);
	}
	if (data.appraisals) link(parent, data.appraisals);
});
