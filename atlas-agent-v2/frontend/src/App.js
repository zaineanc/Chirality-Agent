import React, { useState, useEffect } from "react";
import TopNav from "./components/layout/TopNav";
import SideBar from "./components/layout/SideBar";
import { monthLabel } from "./components/charts/TimeSeriesChart";
import CommandPalette from "./components/layout/CommandPalette";
import Footer from "./components/layout/Footer";
import ErrorBoundary from "./components/common/ErrorBoundary";
import HomePage from "./pages/HomePage";
import DataPage from "./pages/DataPage";
import BenchmarkPage from "./pages/BenchmarkPage";
import SharedPage from "./pages/SharedPage";
import IncidentsPage from "./pages/IncidentsPage";
import AcquisitionsPage from "./pages/AcquisitionsPage";
import SourceInfo from "./pages/SourceInfo";
import ExportsPage from "./pages/ExportsPage";
import TablesPage from "./pages/TablesPage";
import SnapshotPage from "./pages/SnapshotPage";
import AreasPage from "./pages/AreasPage";
import FacilitiesPage from "./pages/FacilitiesPage";
import WellRankingsPage from "./pages/WellRankingsPage";
import LandSalesPage from "./pages/LandSalesPage";
import WaterPage from "./pages/WaterPage";
import ComparePage from "./pages/ComparePage";
import usePage from "./hooks/usePage";
import useStatus from "./hooks/useStatus";
import useJob from "./hooks/useJob";
import useMediaQuery from "./hooks/useMediaQuery";
import useWarmup from "./hooks/useWarmup";
import useUpdates from "./hooks/useUpdates";
import useRemembered from "./hooks/useRemembered";
import { Toaster, toast } from "sonner";
import UpdatesBell from "./components/updates/UpdatesBell";
import LoadingScreen from "./components/layout/LoadingScreen";
import LoadProgress from "./components/common/LoadProgress";
import useLoading from "./hooks/useLoading";
import { C, FONT } from "./styles/theme";
import DemoTour from "./demo/DemoTour";
import { STEPS, DEMO_LICENCE } from "./demo/steps";
import { PAGES } from "./constants/pages";
import { getAccounts, getBcBenchmark, getSession, logout, prepareDemo, setAccount, SIGNED_OUT } from "./api/client";
import LandingPage from "./pages/LandingPage";
import { AccountContext } from "./hooks/useAccount";
import { SiteOperatorProvider } from "./hooks/useSiteOperator";
import { ThemeContext, useThemeState } from "./hooks/useTheme";
import { setDemo } from "./demo/anonymize";
const DEMO_WELL = `AB-${DEMO_LICENCE}`;  // the example well's map id (client data: its 3D view)

// The well the demo follows: the demo operator's BC benchmark well with the most metrics (the earliest spud first), as a
// WA number (its map id); null when it has none
async function demoWellOf(operator) {
  const b = await getBcBenchmark({ target: operator }).catch(() => null);
  if (!b?.wells?.rows?.length) return null;
  const f = b.wells.fields, keys = b.metrics.map(m => m.key);
  const rows = b.wells.rows.map(r => Object.fromEntries(f.map((k, i) => [k, r[i]])));
  const filled = r => keys.filter(k => r[k] != null).length;
  rows.sort((a, z) => filled(z) - filled(a) || String(a.spud_date || "").localeCompare(String(z.spud_date || "")));
  return String(rows[0].wa_num);
}

const UPDATE_KINDS = ["update"];

// Page layout: the top navigation bar, the current page and the footer. The backend status and the running or last job
// (a data update) live here, so every page shares them.
// The public front page first (pages/LandingPage.js), its Sign in opens the sign-in as a popup over it, and a
// signed-in account lands on Home (the map). Nothing else loads until someone signs in. Two sign-ins
// (backend/app/routes/auth.py): the demo's test accounts (not kept across page loads) or, with ATLAS_SIGN_IN=passwords,
// email and password (the session cookie keeps the browser signed in; a refused call returns it to the front page)
// The guided demo runs as a member account (`demoAs`): the whole app acts as it until the demo ends.
export default function App() {
  const theme = useThemeState();
  return <ThemeContext.Provider value={theme}><Gate /></ThemeContext.Provider>;
}

function Gate() {
  const [account, setAccountState] = useState(null);
  const [demoAs, setDemoAs] = useState(null);
  // the sign-in in use; null until the backend answers (nothing shows meanwhile, so a signed-in browser skips the front page)
  const [mode, setMode] = useState(null);
  // a shared Compare link (#/compare?op=...) opened before signing in still opens after it; anything else lands on Home
  const [arrivedAt] = useState(() => window.location.hash);
  const signIn = a => {
    setAccount(a.id);
    setAccountState(a);
    let next = "#/";
    if (arrivedAt.startsWith("#/compare?")) next = arrivedAt;
    window.location.hash = next;
  };
  const leave = () => {
    setAccount(null); setDemoAs(null); setAccountState(null); window.location.hash = "#/";
  };
  const signOut = () => {
    if (mode === "passwords") logout().catch(() => {});
    leave();
  };
  const actAs = a => { setAccount((a || account).id); setDemoAs(a); };

  useEffect(() => {
    getSession().then(session => {
      setMode(session.mode);
      if (session.account) signIn(session.account);
    }).catch(() => setMode("demo"));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // passwords: a session that ended (signed out elsewhere, end date passed) returns to the front page
  useEffect(() => {
    window.addEventListener(SIGNED_OUT, leave);
    return () => window.removeEventListener(SIGNED_OUT, leave);
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  if (!mode) return null;
  if (!account) return <LandingPage mode={mode} onSignIn={signIn} />;
  const current = demoAs || account;
  return (
    <AccountContext.Provider value={current}>
      <SiteOperatorProvider>
        <AtlasApp account={current} signedIn={account} onDemoAccount={actAs} onSignOut={signOut} />
      </SiteOperatorProvider>
    </AccountContext.Provider>
  );
}

// On Benchmarks a member benchmarks only its own operator (peers named); every other page lists the whole target list
const scopeStatus = (status, account) => {
  if (!status || account.role === "admin") return status;
  return { ...status, target_operators: (status.target_operators || []).filter(t => t.name === account.operator) };
};

function AtlasApp({ account, signedIn, onDemoAccount, onSignOut }) {
  const page = usePage();
  // "Show on map" from another page: Home applies it (operator, province, area) and the address goes to Home
  const [mapRequest, setMapRequest] = useState(null);
  const showOnMap = request => {
    setMapRequest({ ...request, at: Date.now() });
    window.location.hash = "#/";
  };
  // Search (Ctrl K) and, on a phone, the sidebar as a drawer; an operator picked in Search opens on the Operators page
  const [searching, setSearching] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [operatorPick, setOperatorPick] = useState(null);
  const openSearch = React.useCallback(() => setSearching(true), []);
  const closeMenu = React.useCallback(() => setMenuOpen(false), []);
  const openOperator = React.useCallback(name => {
    setOperatorPick({ name, at: Date.now() });
    window.location.hash = "#/data";
  }, []);
  const statusState = useStatus();
  const jobState = useJob(statusState.reload);
  const { job } = jobState;
  const warmup = useWarmup();  // the backend's start-up: the loading screen covers the app until it is done
  const loading = useLoading();  // the backend calls in progress, for the progress pill
  // The data's version (the last warm-up's): after an update the backend prepares the pages again, then every page,
  // the status and the update history reload, so nobody has to refresh the browser
  // The guided demo (Demo at the bottom of Home's side navbar): { run, step, operator, well }, null outside it. It runs as
  // a member: the signed-in member, or for the admin the account marked demo (business_context/demo_accounts.json), whose
  // operator keeps its real name while every other company has a made-up name and code (demo/anonymize.js); it follows
  // that operator's best-documented BC well (demoWellOf). The data's version gains "demo", so every page loads again with
  // the made-up names; its end loads them again with the real ones, as the signed-in account
  const [demo, setDemoState] = useState(null);
  const [demoBusy, setDemoBusy] = useState(false);
  const startDemo = async () => {
    if (demoBusy) return;
    setDemoBusy(true);
    try {
      setDemo(false);
      // a member runs it as itself; the admin as the account marked demo, else the first member
      let as = signedIn;
      if (signedIn.role !== "member") {
        as = await getAccounts().then(list => list.find(a => a.demo) || list.find(a => a.role === "member"));
      }
      if (!as?.operator) throw new Error("no member account to run it as");
      onDemoAccount(as);
      await prepareDemo(DEMO_WELL, [as.operator]);
      setDemo(true);
      await statusState.reload();
      const well = await demoWellOf(as.operator);
      setDemoState(d => ({ run: (d?.run || 0) + 1, step: 0, operator: as.operator, well }));
    } catch (e) {
      setDemo(false);
      onDemoAccount(null);
      toast(`Demo failed: ${e.message}`);
    } finally {
      setDemoBusy(false);
    }
  };
  const exitDemo = () => {
    setDemo(false);
    setDemoState(null);
    onDemoAccount(null);
    statusState.reload();
    window.location.hash = "#/";
  };
  let demoStep = null;
  if (demo) demoStep = STEPS[demo.step];
  useEffect(() => {  // each step shows its page
    if (!demoStep) return;
    const path = PAGES.find(p => p.key === demoStep.page)?.path ?? "";
    if (window.location.hash.replace(/^#\/?/, "") !== path) window.location.hash = `#/${path}`;
  }, [demoStep]);
  let dataVersion = warmup.version;
  if (demo) dataVersion = `${warmup.version}|demo${demo.run}`;
  const status = statusState.status;
  const benchStatus = React.useMemo(() => scopeStatus(statusState.status, account), [statusState.status, account]);
  // These pages fill the window on a wide screen (their panels scroll inside) and scroll down only when the window is
  // shorter than --stage-min-h; on a phone they scroll
  const phone = useMediaQuery("(max-width: 860px)");
  const fixed = ["data", "source-info", "benchmarks", "acquisitions", "incidents", "shared", "exports", "tables", "areas",
                 "facilities", "land-sales", "water", "well-rankings", "snapshot", "compare"].includes(page) && !phone;
  // The update log: reloaded when an update job finishes here (and every two minutes, for updates run in the terminal);
  // a newer update than the one the app opened with shows a toast; the bell's dot until the user looks
  const updates = useUpdates();
  const shownVersion = React.useRef(undefined);
  useEffect(() => {
    if (!dataVersion) return;
    if (shownVersion.current && shownVersion.current !== dataVersion) { statusState.reload(); updates.reload(); }
    shownVersion.current = dataVersion;
  }, [dataVersion]);  // eslint-disable-line react-hooks/exhaustive-deps
  const latestRun = updates.runs[0];
  const [seenRun, setSeenRun] = useRemembered("atlas.updates.seen", "");
  const firstRun = React.useRef(undefined);
  useEffect(() => {
    if (job && job.status !== "running" && UPDATE_KINDS.includes(job.kind)) updates.reload();
  }, [job?.status, job?.kind]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (!updates.loaded) return;
    if (firstRun.current === undefined) { firstRun.current = latestRun?.run_id || null; return; }
    if (latestRun && latestRun.run_id !== firstRun.current) {
      firstRun.current = latestRun.run_id;
      let title = "Update done";
      if (latestRun.failed) title = `Update: ${latestRun.failed} failed`;
      toast(title,
            { description: latestRun.lines.slice(0, 2).join(" · "),
              action: { label: "Details", onClick: () => { window.location.hash = "#/sources"; } } });
    }
  }, [updates.loaded, latestRun]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    if (page === "source-info" && latestRun) setSeenRun(latestRun.run_id);
  }, [page, latestRun]);  // eslint-disable-line react-hooks/exhaustive-deps
  const bell = <UpdatesBell latest={latestRun} unseen={!!latestRun && latestRun.run_id !== seenRun}
                            onOpen={() => latestRun && setSeenRun(latestRun.run_id)} />;

  // the progress pill: the pages' data prepared again after an update, else the calls loading once the app is ready
  let progress = null;
  if (warmup.phase === "refreshing") {
    progress = <Refreshing warmup={warmup.warmup} />;
  } else if (warmup.phase === "ready" && loading.length) {
    const labels = [...new Set(loading.map(t => t.label))].join(", ");
    progress = <LoadProgress key="loading" variant="floating" label={`Loading ${labels}`} />;
  }
  let menuButton = null;  // the phone's menu button opens the sidebar as a drawer
  if (phone) menuButton = () => setMenuOpen(true);

  let shellStyle = s.shell, mainStyle = s.main;
  if (fixed) {
    shellStyle = { ...s.shell, ...s.fixed };
    mainStyle = { ...s.main, ...s.mainFixed };
  }
  // what the demo hands each page: Home its step, Benchmarks the view to open (and the demo's well when the step picks
  // one)
  let homeDemo = null, benchTour = null;
  if (demo) homeDemo = { run: demo.run, step: demoStep, operator: demo.operator, well: demo.well };
  if (demoStep?.bench) {
    let well = "";
    if (demoStep.bench.well) well = demo.well || "";
    benchTour = { ...demoStep.bench, well, at: demo.step };
  }
  const goToStep = n => setDemoState(d => {
    if (!d) return d;
    return { ...d, step: n };
  });

  return (
    <div className="app-shell" style={shellStyle}>
      <Toaster theme="dark" position="bottom-right" toastOptions={{ style: TOAST }} />
      <TopNav overMap={page === "home"} bell={bell} account={account} onSignOut={onSignOut} onSearch={openSearch}
        onMenu={menuButton} />
      <SideBar active={page} phone={phone} open={menuOpen} onClose={closeMenu} updated={updatedOn(latestRun)}
        dataThrough={dataThrough(status?.data_note)} onOperator={openOperator} />
      <CommandPalette open={searching} onClose={() => setSearching(false)} onOperator={openOperator}
        operators={(status?.target_operators || []).map(t => t.name)} />
      <main style={mainStyle}>
        {/* Kept mounted while hidden, so the map and a running update's log survive a visit to another page */}
        <div hidden={page !== "home"}>
          <ErrorBoundary><HomePage statusState={statusState} jobState={jobState} visible={page === "home"} dataVersion={dataVersion}
            demo={homeDemo} onDemo={startDemo}
            mapRequest={mapRequest} /></ErrorBoundary>
        </div>
        {page !== "home" && (
          <ErrorBoundary key={page}>
            {/* a fresh box per page (display: contents, so the layout is unchanged): its pages fade in (global.css) */}
            <div className="page-enter">
            {page === "data" && <DataPage status={status} dataVersion={dataVersion} onShowOnMap={showOnMap}
              demoTarget={demo?.operator || operatorPick?.name} />}
            {page === "shared" && <SharedPage account={account} operators={status?.target_operators} onShowOnMap={showOnMap} />}
            {page === "benchmarks" && <BenchmarkPage status={benchStatus} dataVersion={dataVersion} account={account} onShowOnMap={showOnMap}
              tour={benchTour} />}
            {page === "compare" && <ComparePage status={status} dataVersion={dataVersion} onOperator={openOperator} />}
            {page === "incidents" && <IncidentsPage status={status} dataVersion={dataVersion} />}
            {page === "acquisitions" && <AcquisitionsPage status={status} dataVersion={dataVersion} />}
            {page === "exports" && <ExportsPage dataVersion={dataVersion} />}
            {page === "tables" && <TablesPage dataVersion={dataVersion} />}
            {page === "snapshot" && <SnapshotPage status={status} dataVersion={dataVersion} onOperator={openOperator}
              onShowOnMap={showOnMap} />}
            {page === "areas" && <AreasPage status={status} dataVersion={dataVersion} onOperator={openOperator}
              onShowOnMap={showOnMap} />}
            {page === "land-sales" && <LandSalesPage status={status} dataVersion={dataVersion} onShowOnMap={showOnMap} />}
            {page === "water" && <WaterPage status={status} dataVersion={dataVersion} onShowOnMap={showOnMap} />}
            {page === "facilities" && <FacilitiesPage status={status} dataVersion={dataVersion} onOperator={openOperator}
              onShowOnMap={showOnMap} />}
            {page === "well-rankings" && <WellRankingsPage status={status} dataVersion={dataVersion} onOperator={openOperator}
              onShowOnMap={showOnMap} />}
            {page === "source-info" && <SourceInfo status={status} updates={updates} jobState={jobState} />}
            </div>
          </ErrorBoundary>
        )}
      </main>
      {page !== "home" && !fixed && <div style={s.footer}><Footer /></div>}
      {demo && <DemoTour step={demo.step} busy={demoBusy} onExit={exitDemo} operator={demo.operator}
        onStep={goToStep} />}
      <LoadingScreen {...warmup} />
      {progress}
    </div>
  );
}

// After an update: the backend prepares the pages' data again (the start-up's steps), shown with each step's state
function Refreshing({ warmup }) {
  const steps = warmup?.steps || [];
  const finished = steps.filter(st => st.state === "done" || st.state === "error").length;
  // a step under way counts as half done
  let running = 0;
  if (steps.some(st => st.state === "running")) running = 0.5;
  let share = null;
  if (steps.length) share = (finished + running) / steps.length;
  return <LoadProgress key="refreshing" variant="floating" delay={0} label="Loading new data"
    steps={steps.map(st => ({ label: st.label, state: st.state }))} share={share} />;
}

// "Dec 4" for the last update's end (the sidebar's foot), null before any
function updatedOn(run) {
  const when = run?.finished_at || run?.started_at;
  if (!when) return null;
  const date = new Date(String(when).replace(" ", "T"));
  if (Number.isNaN(date.getTime())) return null;
  return date.toLocaleString("en-CA", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" });
}

// The last month of production data: the latest "YYYY-MM to YYYY-MM" range in the status note, as "Sep 2026"
function dataThrough(note) {
  const ends = [...String(note || "").matchAll(/\d{4}-\d{2} to (\d{4}-\d{2})/g)].map(m => m[1]).sort();
  if (!ends.length) return null;
  return monthLabel(ends[ends.length - 1]);
}

// the app's toasts (sonner), in Atlas's palette
const TOAST = { background: C.raised, border: `1px solid ${C.line}`, color: C.text, fontFamily: FONT };

const s = {
  // A column as tall as the window at least, so the footer sits at the bottom of a short page
  shell: { minHeight: "100vh", display: "flex", flexDirection: "column", background: C.bg, fontFamily: FONT, color: C.textSoft },
  // the pages (and the footer) start after the sidebar (--side-w: SideBar.js sets it; 0 on a phone); the top bar spans
  // the whole width
  main: { flex: 1, paddingLeft: "var(--side-w, 0px)", minWidth: 0 },
  footer: { paddingLeft: "var(--side-w, 0px)" },
  // a one-screen page: the window's height, but never shorter than --stage-min-h (or what a part asked for with
  // useStageFit), so a short window scrolls the page instead of squashing its charts; clip (not hidden) keeps the top
  // bar sticky and never scrolls sideways
  fixed: { height: "max(100vh, var(--stage-min-h), var(--stage-fit-h, 0px))", overflow: "clip" },
  mainFixed: { minHeight: 0, display: "flex", flexDirection: "column" }
};
