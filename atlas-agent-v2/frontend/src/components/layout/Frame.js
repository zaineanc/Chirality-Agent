import React, { forwardRef, useLayoutEffect, useRef, useState } from "react";
import { C } from "../../styles/theme";

// Atlas's framed look ("Slate frames", user 2026-12-02), as reusable pieces. The geometry (edges, insets, the band's
// padding) is the same in light and dark, so switching the theme only re-colours: nothing moves. The colours are the
// --frame-edge / --plot / --band tokens (tokens.css), slate on white in light, quiet in dark; the insets are the
// .frame rules in global.css (a frame's children other than its band sit inside its edge).

function classes(...names) {
  return names.filter(Boolean).join(" ");
}

// A view's window: an edge, the plot tint inside, a FrameBand first. `full`: a page's whole window, edge to edge under
// the top bar (no outer edge, wider insets); `tile`: a small window (a dashboard tile: tighter insets).
//   <ViewFrame full id="data-stage" role="tabpanel" aria-label="Summary"><FrameBand>…</FrameBand>…</ViewFrame>
export const ViewFrame = forwardRef(function ViewFrame({ as: Tag = "section", full = false, tile = false, className,
                                                         children, ...rest }, ref) {
  let size = null;
  if (full) size = "frame-full";
  if (tile) size = "frame-tile";
  return <Tag ref={ref} className={classes("frame", size, className)} {...rest}>{children}</Tag>;
});

// A window's title row: the slate band, in the top bar's dark colours (its chips, buttons and text follow them)
export function FrameBand({ className, children, ...rest }) {
  return <div className={classes("frame-band", "dark-chrome", className)} {...rest}>{children}</div>;
}

// A side list in the top bar's slate. `floating`: a panel that floats over a page (it brings its own surface,
// edge and padding), else a list beside the page's stage (filled and padded here).
export const SlateRail = forwardRef(function SlateRail({ as: Tag = "aside", floating = false, className, children,
                                                         ...rest }, ref) {
  let fill = "slate-rail";
  if (floating) fill = null;
  return <Tag ref={ref} className={classes(fill, "dark-chrome", className)} {...rest}>{children}</Tag>;
});

// A page's Views list as a drawer along the side of the application (user: "the panel appears aligned with the side of
// the application"): flush with the window's left edge, from just under its frame's title band to the bottom, over the
// view. Put it straight inside a <ViewFrame full> (the frame is its positioning box); it measures the band, which can
// wrap to two lines on a narrow window, so it always starts right under it.
export function ViewsPanel({ style, children, ...rest }) {
  const ref = useRef(null);
  const [top, setTop] = useState(0);
  useLayoutEffect(() => {
    const band = ref.current?.parentElement?.querySelector(":scope > .frame-band");
    if (!band) return undefined;
    const place = () => setTop(band.offsetTop + band.offsetHeight);
    place();
    const watch = new ResizeObserver(place);
    watch.observe(band);
    return () => watch.disconnect();
  }, []);
  return (
    <SlateRail floating ref={ref} style={{ ...panel, top, ...style }} {...rest}>{children}</SlateRail>
  );
}

const panel = { position: "absolute", left: 0, bottom: 0, zIndex: 6, width: 288, boxSizing: "border-box", margin: 0,
                overflowY: "auto", background: C.surface, borderRight: `1px solid ${C.line}`, boxShadow: C.shadowFloat };
