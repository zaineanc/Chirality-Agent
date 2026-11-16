// The menu's actions in main.py, as the backend's /jobs kinds
export const ACTIONS = [
  { kind: "update", menu: "Menu 3", title: "Update data", cost: "No requests", sendsReport: false,
    description: "Latest Petrinex, AER, GHGRP and grants data; rebuilds summaries. A failed source keeps its old data." },
  { kind: "report", menu: "Menu 4", title: "Report", cost: "1 request", sendsReport: true,
    description: "Report on the chosen operators from stored data." },
  { kind: "update_report", menu: "Menu 1", title: "Update + Report", cost: "1 request", sendsReport: true,
    description: "Update, then report." },
];

export const ACTION_TITLES = Object.fromEntries(ACTIONS.map(a => [a.kind, a.title]));
