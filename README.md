[Русский](README.ru.md)

<!-- dinext-presentation:start -->
<p align="center">
  <a href="https://dinext.pro"><img src="docs/assets/readme/dinext-logo.png" alt="Dinext" width="128"></a>
</p>
<h1 align="center">Dinext Goals</h1>

<hr>

<p align="center">Define goals and metrics, organize goal campaigns and track results through goal maps and approvals.</p>

<p align="center">
  <img src="docs/assets/readme/overview.png" alt="Goal-map example from the Dinext platform documentation." width="960">
</p>
<p align="center"><sub>Goal-map example from the Dinext platform documentation.</sub></p>

<p align="center">
  <a href="https://dinext.pro">Website</a> · <a href="https://docs.dinext.ru">Documentation</a>
</p>
<!-- dinext-presentation:end -->

## 📖 Overview

Dinext Goals is a Frappe app for setting and tracking company, project and individual goals. The **Goal Map** shows how goals relate to each other, which ones are behind plan and which records contribute to the results.

With Frappe HR (HRMS) installed on the same site, create and edit goals in Dinext. HRMS receives progress from selected goals and keeps its standard appraisal and feedback workflows.

## ✨ Features

- Create individual goals or groups with weighted child goals. Link goals to projects and review progress against the plan.
- Enter actual values manually or calculate them from configured data sources, such as project budgets, timesheets or accounting entries.
- Use templates and campaigns to create recurring sets of goals, and route them through approval.
- Review goals on the Goal Map and include approved goals or groups in employee appraisals.

## 🚀 Installation

Install ERPNext and Dinext Common (`dinext_common`) on the target site first. For employee appraisals, install Frappe HR (`hrms`) on that site as well. From the Bench directory, run the following commands. Replace `site.example.com` with your site name.

```bash
bench get-app --branch develop https://github.com/Dinext-pro/dinext-goals.git
bench --site site.example.com install-app dinext_goals
```

After updating the app code on an existing installation, run `bench --site site.example.com migrate`. On a site with both apps installed, the integration is active automatically. The migration separates existing Dinext cards into `Dinext Goal` and restores the standard HRMS `Goal` for appraisals.

## 🛠️ Usage

Open the **Goals** workspace. Create a **Dinext Goal** with an owner, dates and a target. Choose how the actual value is tracked, submit the goal for approval and follow its progress on the **Goal Map**.

### Review goals in the portal

In **My Cabinet**, open **Primary Goal** to see your progress against today’s plan and the time left. For a numeric goal, the card also shows the actual and target values with their unit. The card and the Desk toolbar select the same active goal covering today, starting with the highest level in your hierarchy. The card still works when the toolbar indicator is off. Select the goal title to open the record, **Goal Map** to see its active tree or **Other active goals** to open the rest of your active goals.

In **My Team**, **Team Goals** counts all active goals you can read for your direct and indirect reports. Select a status to open the matching list. The detail list puts overdue goals and the largest deviations first. Its row limit does not affect the counts.

With a version of Dinext Common that supports cabinet insights, use the Dashboard editor to filter either widget by goal type and choose whether to show progress bars, details and links. For the team, you can also set a due date range, the number of rows and whether to show only deviations.

### Include a goal in an HRMS appraisal

1. In HRMS, add the employee to an open **Appraisal Cycle** with an appraisal template and the intended **KRA** (Key Result Area). The Dinext goal owner must be linked to exactly one active employee in the same company, and the goal dates must fall within the cycle.
2. In the draft Dinext goal, select **Include in Appraisal**, then set **Appraisal Cycle** and **KRA**. You can select a single goal or a group. For a group, select the group itself so its children contribute once through the weighted result.
3. Approve the goal in Dinext. After approval, the result is published to the linked HRMS goal and updates as progress changes. Open **View Dinext Goals** from the appraisal or its cycle to find the source. Use the standard **View Goals** in the appraisal to check the linked goal in the HRMS goal tree.

For example, if two children are at 90% and 75% with weights of 60% and 40%, the group contributes one result of 84%. If another independent goal contributes 76% to the same KRA, HRMS averages the two results to 80% in automatic mode. HRMS applies the appraisal’s KRA weights and preserves manual scoring when selected.

Users with HRMS permissions can close, archive or reopen a linked goal while its appraisal remains open. Closing keeps the last synchronized progress. Archiving excludes the goal from automatic scoring. Reopening resumes synchronization if the Dinext goal is active. Submitted appraisals and completed cycles keep their recorded results.

## 📦 Technologies

Python for the Frappe DocTypes, calculations and integration. JavaScript for Desk forms and the Goal Map. Cypress for browser acceptance tests.

## 🔧 Configuration

- Assign goal roles according to the user’s responsibilities. The app includes `Goal Owner`, `Goal Manager`, `Goal Approver` and `Goal Finance Approver`.
- In **Goals Settings**, configure the thresholds for yellow and red progress indicators, daily recalculation and what appears on the map and in the Desk toolbar.
- Review the **Goal Approval** workflow and configure appraisal cycles and KRA in HRMS if the site uses employee appraisals.

## ✅ Requirements

- A Frappe Bench with Frappe and ERPNext v15, Python 3.10 or later and Dinext Common.
- Frappe HR v15 on the same site for employee appraisal integration.

## 🤝 Contributing

Create a feature or fix branch from `develop` and open a pull request into `develop`. Update both README files when changing installation or usage and check the results of the applicable GitHub Actions workflows.

## 📄 Documentation

Use the platform documentation for working with Dinext. [Dinext documentation](https://docs.dinext.ru)

## 🗂️ Repository structure

| Path | Contents |
| --- | --- |
| `dinext_goals/dinext_goals/` | DocTypes, reports, dashboards, workspace and Goal Map |
| `dinext_goals/goals/`, `dinext_goals/progress/`, `dinext_goals/providers/` | Goal access and lifecycle, calculations and data sources |
| `dinext_goals/dashboard.py`, `dinext_goals/cabinets.py` | Dashboard registration and personal and team goal summaries |
| `dinext_goals/integrations/`, `dinext_goals/patches/` | HRMS and project integration, data migrations |
| `dinext_goals/public/`, `dinext_goals/translations/` | Desk assets and translations |
| `dinext_goals/fixtures/`, `dinext_goals/setup/` | Starter records and site setup |
| `dinext_goals/tests/`, `cypress/`, `.github/workflows/` | Server tests, browser tests and GitHub checks |
| `docs/assets/readme/`, `openspec/config.yaml`, `pyproject.toml` | README assets, OpenSpec reference and package metadata |

## 🔗 Appraisal data flow

```mermaid
flowchart LR
    A["Dinext goal or weighted group"] --> B["Approval in Dinext"]
    B --> C["Progress on the linked HRMS goal"]
    C --> D["KRA in the HRMS appraisal"]
```

## License

This application is licensed under the [GNU General Public License v3](license.txt).
