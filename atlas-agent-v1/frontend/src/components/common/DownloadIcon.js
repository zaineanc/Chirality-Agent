import React from "react";

// A small download arrow in the button's colour (a text arrow can render as a coloured emoji)
export default function DownloadIcon() {
  return (
    <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" style={{ marginRight: 6, verticalAlign: "-1px" }}>
      <path d="M6 1v7M2.5 5 6 8.5 9.5 5M1.5 11h9" fill="none" stroke="currentColor" strokeWidth="1.6" />
    </svg>
  );
}
