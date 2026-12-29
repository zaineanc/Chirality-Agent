# frontend/src/components/

## Purpose
The building blocks of the pages, one folder per feature. A page file (`src/pages/`) lays out its view; the pieces it
uses live here. Shared widgets are in `common/`, `charts/` and `tables/`; everything else belongs to one page.

## Structure
**Shared by every page**
| Folder | What it holds |
|---|---|
| `common/` | Small widgets: Button, Card, Chips, Badge, Icon, InfoTip, PageHeader, Figures (the key-figure row), Fill (a panel that fills the window), OperatorSelect, OperatorLogo, PublicTag (a ticker after a listed company's name), ThemeToggle, ErrorBoundary, loading bits. |
| `charts/` | The charts: TimeSeriesChart, ColumnChart, BarList, PieChart, Sparkline, StatTiles, RangeBrush. |
| `tables/` | DataTable (search, filters, sort, columns, pages, CSV; a `server` mode for tables too large to send whole), FillTable, TableFilters, PickList, MonthPicker, ColumnList. |
| `layout/` | The frame around pages: SideBar, TopNav, SubNav, Footer, CommandPalette (Ctrl K), LoadingScreen, `Frame.js` (ViewFrame, FrameBand, SlateRail, ViewsPanel). |

**One page each**
| Folder | Page |
|---|---|
| `map/` (+ `detailsWindow/`, `well3d/`) and `home/` | Map: the map view, layers, filters, search, the details window, the well views (3D, section, logs, stages), the side panels. |
| `operators/` | Operators: one file per view (summary, production, areas, activity, fracs, outlook, flaring, water). |
| `snapshot/`, `areas/`, `facilities/`, `landsales/`, `transfers/`, `compare/`, `benchmark/`, `sharing/` | Snapshot, Areas, Facilities, Land Sales, Transfers, Compare, Benchmarks, Shared. |
| `sources/` | About the data. |
| `landing/` | The front page's video and motion. |
| `status/`, `run/`, `updates/` | The Exports card, the running job's card, the "What's new" bell and panel. |

## Maintenance
- Put a component in a page's folder until a second page needs it; then move it to `common/`, `charts/` or `tables/`.
- Colours only through `styles/theme.js` (`C`, `tint()`); no literal colours. Hover and media rules go in
  `styles/global.css`, not inline.
- A table is a `DataTable` (or `FillTable` to fill the panel) with `className="atlas-table"`, so search, filters,
  columns and CSV behave the same everywhere.
- Charts title both axes (`xTitle` / `yTitle`); pies, sparklines and the brush have none.
- No ternary operators: eslint fails the build on one.
