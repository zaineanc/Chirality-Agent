import React from "react";
import TopNav from "./components/layout/TopNav";
import ControlPanel from "./pages/ControlPanel";
import SourceInfo from "./pages/SourceInfo";
import usePage from "./hooks/usePage";
import { C, FONT } from "./styles/theme";

// Page layout: the top navigation bar over the current page
export default function App() {
  const page = usePage();
  return (
    <div style={s.shell}>
      <TopNav active={page} />
      <main>
        {/* Kept mounted while hidden, so a running job's log, the chosen operators and the last report survive
            a visit to another page */}
        <div hidden={page !== "control-panel"}><ControlPanel /></div>
        {page === "source-info" && <SourceInfo />}
      </main>
    </div>
  );
}

const s = {
  shell: { minHeight: "100vh", background: C.bg, fontFamily: FONT, color: C.textSoft }
};
