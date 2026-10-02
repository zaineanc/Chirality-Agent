// The menu's actions in main.py, as the backend's /jobs kinds
export const ACTIONS = [
  { kind: "update", menu: "Menu 3", title: "Update data", cost: "No requests · ~6 min", sendsReport: false,
    description: "Downloads the latest Petrinex, AER, GHGRP and grants data and rebuilds the summaries. A source that fails keeps its previous data." },
  { kind: "report", menu: "Menu 4", title: "Report", cost: "1 request · ~1–5 min", sendsReport: true,
    description: "Writes the report on the chosen operators from the data already downloaded." },
  { kind: "update_report", menu: "Menu 1", title: "Update + report", cost: "1 request · ~7–11 min", sendsReport: true,
    description: "Updates the data first, then writes the report." },
];

export const ACTION_TITLES = Object.fromEntries(ACTIONS.map(a => [a.kind, a.title]));
