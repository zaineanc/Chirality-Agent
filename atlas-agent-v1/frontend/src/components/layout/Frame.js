import React, { forwardRef } from "react";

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
export function SlateRail({ as: Tag = "aside", floating = false, className, children, ...rest }) {
  let fill = "slate-rail";
  if (floating) fill = null;
  return <Tag className={classes(fill, "dark-chrome", className)} {...rest}>{children}</Tag>;
}
