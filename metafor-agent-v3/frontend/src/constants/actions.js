// The menu's actions in main.py, as the backend's /jobs kinds
export const ACTIONS = [
  { kind: "update", menu: "Menu 3", title: "Update data", cost: "0 requests · ~6–11 min", sendsReport: false,
    description: "Download the latest Petrinex and AER data into the database." },
  { kind: "report", menu: "Menu 4", title: "Generate report", cost: "1 request · ~1–3 min", sendsReport: true,
    description: "Build the operator report from the data already downloaded." },
  { kind: "update_report", menu: "Menu 1", title: "Update + report", cost: "1 request · ~8–14 min", sendsReport: true,
    description: "Update the data first, then build the report." },
];

export const ACTION_TITLES = Object.fromEntries(ACTIONS.map(a => [a.kind, a.title]));
