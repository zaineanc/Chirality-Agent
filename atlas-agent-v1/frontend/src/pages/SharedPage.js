import React, { useEffect, useState } from "react";
import InfoTip from "../components/common/InfoTip";
import PageHeader from "../components/common/PageHeader";
import SubNav from "../components/layout/SubNav";
import { ViewFrame } from "../components/layout/Frame";
import AssetsView from "../components/sharing/AssetsView";
import FilesView from "../components/sharing/FilesView";
import DeadLettersView from "../components/sharing/DeadLettersView";
import useRemembered from "../hooks/useRemembered";
import { isAdmin, reviews } from "../hooks/useAccount";
import { getSharedFiles } from "../api/client";

// MOCK data sharing (backend/app/pages/sharing.py, sharing_assets.py). Four views, one tab each:
//   Assets  — the operator's wells, facilities and pipelines (the public data's licensee today): filter, search by
//             licence, see which have files, open one to upload to it or show it on the map;
//   Files   — the organization's uploads, any status or access, and Upload for a file covering several wells;
//   Library — approved public files from every operator;
//   Review  — for the admin, intermediaries and reviewers (backend/sharing/roles.py): Files waiting, and Dropped = the
//             dead-letter queue (sources' dropped rows, shared files' rows that broke their contract).
// On a wide window the page fills the screen and its tables scroll inside (App's fixed pages).
export default function SharedPage({ account, operators, onShowOnMap }) {
  const admin = isAdmin(account);
  const reviewer = reviews(account);
  const [tab, setTab] = useRemembered("atlas.shared.tab", "assets");
  const [reviewTab, setReviewTab] = useRemembered("atlas.shared.review", "files");
  const [version, setVersion] = useState(0);   // bumped after an upload, review or removal: every view reloads
  const changed = () => setVersion(v => v + 1);
  const [pending, setPending] = useState(0);
  useEffect(() => {
    if (!reviewer) return;
    getSharedFiles("review").then(rows => setPending(rows.length)).catch(() => {});
  }, [reviewer, version]);

  const tabs = [];
  if (admin || account?.operator) tabs.push(["assets", "Assets"]);
  if (!admin && account?.operator) tabs.push(["files", "Files"]);
  tabs.push(["library", "Library"]);
  if (reviewer) {
    let review = "Review";
    if (pending) review = `Review (${pending})`;
    tabs.push(["review", review]);
  }
  let shown = tab;
  if (!tabs.some(([k]) => k === tab)) shown = tabs[0][0];

  let body = <FilesView mode={shown} version={version} onChanged={changed} onShowOnMap={onShowOnMap}
                        canUpload={Boolean(account?.operator)} />;
  if (shown === "review") {
    let inner = <FilesView mode="review" version={version} onChanged={changed} onShowOnMap={onShowOnMap} />;
    if (reviewTab === "dropped") inner = <DeadLettersView version={version} onChanged={changed} />;
    body = (
      <>
        <SubNav items={[["files", "Files"], ["dropped", "Dropped"]]} value={reviewTab} onChange={setReviewTab} label="Review" />
        {inner}
      </>
    );
  }
  if (shown === "assets") {
    body = <AssetsView account={account} operators={operators} version={version} onChanged={changed}
                       onShowOnMap={onShowOnMap} />;
  }
  return (
    <ViewFrame full style={s.page}>
      <PageHeader band title={<>Shared
          <InfoTip label="About shared data">
            Operators share files tied to their wells, facilities and pipelines, or tables covering several wells. Tables
            are checked against a data contract; rows that fail go to Review. Public files appear in the Library; private
            ones are only used for anonymous benchmarks.
          </InfoTip>
        </>} />
      <SubNav items={tabs} value={shown} onChange={setTab} label="View" />
      {body}
    </ViewFrame>
  );
}

const s = {
  page: { flex: 1, minHeight: 0, width: "100%",   // the whole window, edge to edge (a ViewFrame full)
          display: "flex", flexDirection: "column", gap: 12, boxSizing: "border-box" }
};
