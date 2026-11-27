import React, { useEffect, useState } from "react";
import InfoTip from "../components/common/InfoTip";
import SubNav from "../components/layout/SubNav";
import AssetsView from "../components/shared/AssetsView";
import FilesView from "../components/shared/FilesView";
import useRemembered from "../hooks/useRemembered";
import { isAdmin } from "../hooks/useAccount";
import { getSharedFiles } from "../api/client";
import { C, FONT_DISPLAY } from "../styles/theme";

// MOCK data sharing (backend/app/pages/sharing.py, sharing_assets.py). Four views, one tab each:
//   Assets  — the operator's wells, facilities and pipelines (the public data's licensee today): filter, search by
//             licence, see which have files, open one to upload to it or show it on the map;
//   Files   — the organization's uploads, any status or access;
//   Library — approved public files from every operator;
//   Review  — the admin's queue.
// On a wide window the page fills the screen and its tables scroll inside (App's fixed pages).
export default function SharedPage({ account, operators, onShowOnMap }) {
  const admin = isAdmin(account);
  const [tab, setTab] = useRemembered("atlas.shared.tab", "assets");
  const [version, setVersion] = useState(0);   // bumped after an upload, review or removal: every view reloads
  const changed = () => setVersion(v => v + 1);
  const [pending, setPending] = useState(0);
  useEffect(() => {
    if (!admin) return;
    getSharedFiles("review").then(rows => setPending(rows.length)).catch(() => {});
  }, [admin, version]);

  const tabs = [];
  if (admin || account?.operator) tabs.push(["assets", "Assets"]);
  if (!admin) tabs.push(["files", "Files"]);
  tabs.push(["library", "Library"]);
  if (admin) {
    let review = "Review";
    if (pending) review = `Review (${pending})`;
    tabs.push(["review", review]);
  }
  let shown = tab;
  if (!tabs.some(([k]) => k === tab)) shown = tabs[0][0];

  let body = <FilesView mode={shown} version={version} onChanged={changed} onShowOnMap={onShowOnMap} />;
  if (shown === "assets") {
    body = <AssetsView account={account} operators={operators} version={version} onChanged={changed}
                       onShowOnMap={onShowOnMap} />;
  }
  return (
    <div style={s.page}>
      <div style={s.head}>
        <h1 style={s.title}>Shared
          <InfoTip label="About shared data">
            Operators share files tied to their wells, facilities and pipelines. Chirality reviews each one. Public files
            appear in the Library; private ones are only used for anonymous benchmarks.
          </InfoTip>
        </h1>
      </div>
      <SubNav items={tabs} value={shown} onChange={setTab} label="View" />
      {body}
    </div>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, width: "100%", maxWidth: 1480, margin: "0 auto", padding: "16px 24px 14px",
          display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" },
  head: { display: "flex", alignItems: "center", gap: 12 },
  title: { margin: 0, display: "inline-flex", alignItems: "center", gap: 6, fontFamily: FONT_DISPLAY, fontSize: 24,
           color: C.text }
};
