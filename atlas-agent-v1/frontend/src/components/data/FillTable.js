import React, { useEffect, useRef, useState } from "react";
import DataTable from "./DataTable";

// A DataTable that fills the space it is given (a one-screen page's section): it measures its box and gives the table
// that height less its search bar and pager (CHROME), so the rows scroll inside and the page doesn't. Without a
// measured height (a phone, where the page scrolls) the table keeps `fallback`.
const CHROME = 112;   // px: the table's search / filter bar above the rows and its pager below them
const MIN_ROWS = 200; // px: never shorter than this, however small the window

export default function FillTable({ fill = true, fallback = 480, ...table }) {
  const box = useRef(null);
  const [height, setHeight] = useState(null);
  useEffect(() => {
    const el = box.current;
    if (!fill || !el || typeof ResizeObserver === "undefined") return;
    const measure = () => setHeight(el.clientHeight);
    measure();
    const watch = new ResizeObserver(measure);
    watch.observe(el);
    return () => watch.disconnect();
  }, [fill]);
  let rows = fallback;
  if (fill && height) rows = Math.max(MIN_ROWS, height - CHROME);
  let boxStyle = s.free;
  if (fill) boxStyle = s.fill;
  return (
    <div ref={box} style={boxStyle}>
      <DataTable {...table} height={rows} />
    </div>
  );
}

const s = {
  // not overflow: hidden, so the table's Filter / Columns popups can float past its edge
  fill: { flex: 1, minHeight: 0, display: "flex", flexDirection: "column" },
  free: {}
};
