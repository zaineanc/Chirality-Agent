import React from "react";
import Card from "../common/Card";
import { C, ui } from "../../styles/theme";
import { resetTime } from "../../utils/format";

// Free OpenRouter requests left today (checking costs no request)
export default function RequestsCard({ status }) {
  const requests = status?.requests;
  return (
    <Card title="Free requests today">
      {requests ? (
        <>
          <div style={s.bigNumber}>{requests.remaining}<span style={s.of}> / {requests.limit}</span></div>
          <div style={ui.muted}>{requests.used} used · resets at {resetTime()}</div>
        </>
      ) : <div style={ui.muted}>{status ? "Couldn't check the OpenRouter quota" : "…"}</div>}
    </Card>
  );
}

const s = {
  bigNumber: { fontSize: 40, fontWeight: 700, color: C.text, lineHeight: 1.1 },
  of: { fontSize: 20, fontWeight: 300, color: C.muted }
};
