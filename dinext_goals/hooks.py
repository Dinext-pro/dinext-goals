app_name = "dinext_goals"
app_title = "Dinext Goals"
app_publisher = "Dinext"
app_description = "Dinext Goals"
app_email = "info@dinext.ru"
app_license = "GNU General Public License (v3)"

required_apps = ["dinext_common", "erpnext"]

after_install = "dinext_goals.install.after_install"
after_migrate = ["dinext_goals.install.after_migrate"]

fixtures = [
	{
		"doctype": "Role",
		"filters": [
			["name", "in", ["Goal Manager", "Goal Owner", "Goal Approver", "Goal Finance Approver"]],
		],
	},
	{
		"doctype": "Workflow State",
		"filters": [
			["workflow_state_name", "in", ["Parent Approval", "Finance Approval"]],
		],
	},
	{
		"doctype": "Workflow",
		"filters": [
			["name", "in", ["Goal Approval"]],
		],
	},
	{
		"doctype": "Goal Type",
		"filters": [
			["name", "in", ["OKR", "KPI", "Project Goal", "Personal", "Strategic"]],
		],
	},
	{
		"doctype": "Goal Template",
		"filters": [
			[
				"name",
				"in",
				[
					"Бонус руководителя подразделения",
					"Бонус сотрудника",
					"Премия за утилизацию",
					"Проектный бонус",
				],
			],
		],
	},
]

has_permission = {
	"Dinext Goal": "dinext_goals.goals.permissions.goal_has_permission",
	"Goal Log": "dinext_goals.goals.permissions.goal_log_has_permission",
}

permission_query_conditions = {
	"Dinext Goal": "dinext_goals.goals.permissions.goal_query_conditions",
	"Goal Log": "dinext_goals.goals.permissions.goal_log_query_conditions",
}

app_include_js = ["/assets/dinext_goals/js/goal_navbar.js", "/assets/dinext_goals/js/appraisal_entry.js"]
app_include_css = ["/assets/dinext_goals/css/goal_navbar.css"]

# Old Dinext cards used GOAL-YYYY-#####. HRMS uses HR-GOAL-YYYY-####.
website_redirects = [
	{
		"source": r"/app/goal/(GOAL-[0-9]{4}-[0-9]{5,})(\?.*)?",
		"target": r"/app/dinext-goal/\1\2",
		"redirect_http_status": 302,
		"match_with_query_string": True,
	}
]

doctype_js = {
	"Goal": "public/js/hr_goal.js",
	"Appraisal": "public/js/appraisal_goals.js",
	"Appraisal Cycle": "public/js/appraisal_cycle_goals.js",
	"Project": "public/js/project_goals.js",
	"Dinext Goal": "public/js/goals_common.js",
	"Goal Template": "public/js/goals_common.js",
	"Goal Campaign": "public/js/goals_common.js",
}

override_doctype_dashboards = {
	"Project": "dinext_goals.integrations.project.get_dashboard_data",
}

scheduler_events = {
	"daily": ["dinext_goals.tasks.daily"],
}

dinext_goals_metric_providers = {
	"gl_profit": "dinext_goals.providers.gl_profit.provider",
	"project_budget_profit": "dinext_goals.providers.project_budget.provider",
	"timesheet_utilization": "dinext_goals.providers.timesheet_utilization.provider",
	"energy_points": "dinext_goals.providers.energy_points.provider",
}

workflow_approval_domain_handlers = {
	"Dinext Goal": {
		"validate_vote": "dinext_goals.goals.approvers.validate_submission_vote",
		"fingerprint_exclusions": "dinext_goals.integrations.hrms.fingerprint_exclusions",
	},
}

workflow_approval_fingerprint_excluded_fields = [
	{
		"Dinext Goal": [
			"appraisal_sync_status",
			"appraisal_sync_error",
			"progress",
			"current_value",
			"achievement_percent",
			"planned_progress",
			"deviation",
			"rag_status",
			"is_overdue",
			"last_calculated_on",
			"coefficient",
			"result_value",
			"approver_users",
			"goal_projects",
			"status",
		],
	}
]

workflow_approval_email_profile_providers = ["dinext_goals.workflow_settings.email_profiles"]

workflow_approval_preserve_fixture_transition_ids = ['Goal Approval']

dinext_dashboard_providers = ["dinext_goals.dashboard.provide"]

before_uninstall = "dinext_goals.integrations.hrms_setup.before_uninstall"
after_sync = "dinext_goals.integrations.hrms_setup.setup"
after_app_install = "dinext_goals.integrations.hrms_setup.after_app_install"
extend_bootinfo = "dinext_goals.integrations.hrms.boot"

override_doctype_class = {"Goal": "dinext_goals.integrations.hr_goal.ManagedGoal"}

doctype_list_js = {"Goal": "public/js/hr_goal_list.js"}
doctype_tree_js = {"Goal": "public/js/hr_goal_tree.js"}

doc_events = {
	"Goal": {
		"before_insert": "dinext_goals.integrations.hrms.guard_insert",
		"before_validate": "dinext_goals.integrations.hrms.guard_update",
		"on_update": "dinext_goals.integrations.hrms.on_hr_update",
		"on_trash": "dinext_goals.integrations.hrms.guard_insert",
		"before_rename": "dinext_goals.integrations.hrms.guard_insert",
	},
}
