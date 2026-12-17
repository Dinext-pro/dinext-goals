"""Default navigation and personal lists contributed to Dinext."""

CARDS = (
	{
		"section": "My Work",
		"element_type": "Workspace",
		"target": "Goals",
		"label": "Goals",
		"description": "Goal dashboard: counts, my progress and goals at risk.",
		"icon": "arrow-up-right",
	},
)


def provide():
	return {
		"priority": 80,
		"sources": {"Dinext": {"items": CARDS}},
	}
