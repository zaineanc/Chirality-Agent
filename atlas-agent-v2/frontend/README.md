# frontend/

## Purpose
The web app people use: a React single-page app (Create React App). It only displays what the backend computes; it
never calculates figures itself. `python main.py` menu 1 builds it into `build/` and serves it from the backend on
port 8000; menu 2 runs it in developer mode on port 3000.

## Structure
| Path | What it holds |
|---|---|
| `src/App.js` | The shell: sign-in, top bar, sidebar, and which page the address hash (`#/...`) shows. |
| `src/index.js` | Start-up: fonts (bundled, nothing fetched from the internet) and the styles. |
| `src/pages/` | One file per page (Map = `HomePage.js`, Operators = `DataPage.js`, Transfers = `AcquisitionsPage.js`, Snapshot, Areas, Facilities, Well Rankings, Land Sales, Compare, Incidents, Water, Benchmarks, Shared, Exports, Tables, About the data = `SourceInfo.js`, the front page `LandingPage.js`, its mock sign-in popup in `components/landing/SignInDialog.js`). |
| `src/components/` | The pieces pages are made of, one folder per feature. See [src/components/README.md](src/components/README.md). |
| `src/api/client.js` | Every call to the backend, in one file. |
| `src/hooks/` | Shared React hooks: the signed-in account, remembered choices (`useRemembered`, localStorage `atlas.*`), screen size, theme, the job and update status, a page's target operator (`useTargetPage`). |
| `src/utils/` | Plain helpers: number and unit formats (`units.js`, `format.js`), rates (`rate.js`, "avg boe/d"), file saving, logos, table rows. |
| `src/constants/` | Fixed lists: the pages (`pages.js`), sources (`sources.js`), provinces, map settings. |
| `src/styles/` | `tokens.css` (every colour, light and dark), `theme.js` (those tokens for components: `C`, `FONT`, `R`, `ui`), `global.css` (hover and media rules). |
| `src/demo/` | The guided demo; `anonymize.js` swaps company names for made-up ones. |
| `public/` | `index.html`, icons, the front page's screen recordings (`landing/`). |
| `build/` | The built app (made by menu 1; not in git). |

## Maintenance
- Install once: `npm install`. Check before handing in: `CI=true npx react-scripts build` must finish with no
  warnings (CI runs the same).
- **A new page:** an entry in `src/constants/pages.js`, a file in `src/pages/`, a line in `App.js`, and its backend
  route (see `backend/app/README.md`).
- **Styling:** inline style objects; colours only as tokens from `styles/tokens.css` through `styles/theme.js`, never a
  literal colour in a component. Every table takes `className="atlas-table"`.
- **Rules from the user:** no ternary operators (eslint `no-ternary` fails the build); one-word labels; no explanatory
  notes on screen (an InfoTip when something needs explaining); an option with no data is left out; menus and pickers
  never scroll; every chart titles both axes.
- `src/constants/sources.js` describes each data source for About the data: update it with a source's backend change.
- After a rebuild, an open tab keeps the old code until it is reloaded.
