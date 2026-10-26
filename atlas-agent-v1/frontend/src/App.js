import React, { useState, useEffect } from "react";
import TopNav from "./components/layout/TopNav";
import Footer from "./components/layout/Footer";
import ErrorBoundary from "./components/common/ErrorBoundary";
import HomePage from "./pages/HomePage";
import ReportPage from "./pages/ReportPage";
import DataPage from "./pages/DataPage";
import IncidentsPage from "./pages/IncidentsPage";
import AcquisitionsPage from "./pages/AcquisitionsPage";
import SourceInfo from "./pages/SourceInfo";
import ExportsPage from "./pages/ExportsPage";
import usePage from "./hooks/usePage";
import useStatus from "./hooks/useStatus";
import useJob from "./hooks/useJob";
import useMediaQuery from "./hooks/useMediaQuery";
import useWarmup from "./hooks/useWarmup";
import LoadingScreen from "./components/layout/LoadingScreen";
import { C, FONT } from "./styles/theme";

const REPORT_KINDS = ["report", "update_report"];

// Page layout: the top navigation bar, the current page and the footer. The backend status and the running or last job live
// here, so Home (which starts jobs) and the report page (which shows their result) share them.
export default function App() {
  const page = usePage();
  const statusState = useStatus();
  const jobState = useJob(statusState.reload);
  const { job } = jobState;
  const warmup = useWarmup();  // the backend's start-up: the loading screen covers the app until it is done
  // The Data overview fills the window and never scrolls on a wide screen (its views scroll inside); on a phone it scrolls
  const phone = useMediaQuery("(max-width: 860px)");
  const fixed = page === "data" && !phone;
  const [lastReport, setLastReport] = useState(null);  // {job's started_at, finished_at, result}: kept across later jobs
  const [seen, setSeen] = useState(null);              // the report the user last opened (its started_at)

  useEffect(() => {
    if (job?.status === "done" && REPORT_KINDS.includes(job.kind) && job.result?.report !== undefined) {
      setLastReport(prev => (prev?.started_at === job.started_at ? prev
        : { started_at: job.started_at, finished_at: job.finished_at, result: job.result }));
    }
  }, [job]);

  useEffect(() => {
    if (page === "report" && lastReport) setSeen(lastReport.started_at);
  }, [page, lastReport]);

  const reportRunning = job?.status === "running" && REPORT_KINDS.includes(job.kind);
  const badges = { report: reportRunning ? "Writing" : lastReport && seen !== lastReport.started_at ? "New" : null };

  return (
    <div style={fixed ? { ...s.shell, ...s.fixed } : s.shell}>
      <TopNav active={page} badges={badges} overMap={page === "home"} />
      <main style={fixed ? { ...s.main, ...s.mainFixed } : s.main}>
        {/* Kept mounted while hidden, so a running job's log and the chosen operators survive a visit to another page */}
        <div hidden={page !== "home"}>
          <ErrorBoundary><HomePage statusState={statusState} jobState={jobState} reportReady={!!lastReport} visible={page === "home"} /></ErrorBoundary>
        </div>
        {page !== "home" && (
          <ErrorBoundary key={page}>
            {page === "report" && <ReportPage report={lastReport} job={job} reportRunning={reportRunning} />}
            {page === "data" && <DataPage status={statusState.status} />}
            {page === "incidents" && <IncidentsPage status={statusState.status} />}
            {page === "acquisitions" && <AcquisitionsPage status={statusState.status} />}
            {page === "exports" && <ExportsPage />}
            {page === "source-info" && <SourceInfo status={statusState.status} />}
          </ErrorBoundary>
        )}
      </main>
      {page !== "home" && !fixed && <Footer />}
      <LoadingScreen {...warmup} />
    </div>
  );
}

const s = {
  // A column as tall as the window at least, so the footer sits at the bottom of a short page
  shell: { minHeight: "100vh", display: "flex", flexDirection: "column", background: C.bg, fontFamily: FONT, color: C.textSoft },
  main: { flex: 1 },
  fixed: { height: "100vh", overflow: "hidden" },
  mainFixed: { minHeight: 0, display: "flex", flexDirection: "column" }
};
