import React, { useState, useEffect } from "react";
import TopNav from "./components/layout/TopNav";
import Footer from "./components/layout/Footer";
import ErrorBoundary from "./components/common/ErrorBoundary";
import ControlPanel from "./pages/ControlPanel";
import ReportPage from "./pages/ReportPage";
import DataPage from "./pages/DataPage";
import MapPage from "./pages/MapPage";
import IncidentsPage from "./pages/IncidentsPage";
import AcquisitionsPage from "./pages/AcquisitionsPage";
import SourceInfo from "./pages/SourceInfo";
import usePage from "./hooks/usePage";
import useStatus from "./hooks/useStatus";
import useJob from "./hooks/useJob";
import { C, FONT } from "./styles/theme";

const REPORT_KINDS = ["report", "update_report"];

// Page layout: the top navigation bar, the current page and the footer. The backend status and the running or last job live
// here, so the control panel (which starts jobs) and the report page (which shows their result) share them.
export default function App() {
  const page = usePage();
  const statusState = useStatus();
  const jobState = useJob(statusState.reload);
  const { job } = jobState;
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
    <div style={s.shell}>
      <TopNav active={page} badges={badges} />
      <main style={s.main}>
        {/* Kept mounted while hidden, so a running job's log and the chosen operators survive a visit to another page */}
        <div hidden={page !== "control-panel"}>
          <ErrorBoundary><ControlPanel statusState={statusState} jobState={jobState} reportReady={!!lastReport} /></ErrorBoundary>
        </div>
        {page !== "control-panel" && (
          <ErrorBoundary key={page}>
            {page === "report" && <ReportPage report={lastReport} job={job} reportRunning={reportRunning} />}
            {page === "data" && <DataPage status={statusState.status} />}
            {page === "map" && <MapPage status={statusState.status} />}
            {page === "incidents" && <IncidentsPage status={statusState.status} />}
            {page === "acquisitions" && <AcquisitionsPage status={statusState.status} />}
            {page === "source-info" && <SourceInfo status={statusState.status} />}
          </ErrorBoundary>
        )}
      </main>
      <Footer />
    </div>
  );
}

const s = {
  // A column as tall as the window at least, so the footer sits at the bottom of a short page
  shell: { minHeight: "100vh", display: "flex", flexDirection: "column", background: C.bg, fontFamily: FONT, color: C.textSoft },
  main: { flex: 1 }
};
