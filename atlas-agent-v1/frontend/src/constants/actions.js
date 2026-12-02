// The menu's data update in main.py, as the backend's /jobs kind
export const ACTIONS = [
  { kind: "update", menu: "Menu 3", title: "Update data",
    description: "Latest regulator and federal data; rebuilds summaries. A failed source keeps its old data." },
];

export const ACTION_TITLES = Object.fromEntries(ACTIONS.map(a => [a.kind, a.title]));
