import React, { useCallback, useRef, useState } from "react";

// A box as tall as its flex share (`draw(height)`); a fixed 260 px on a phone (`fixed`). Nothing is drawn until the
// box is over 100 px, so a chart never renders squashed while the layout settles.
export default function Fill({ fixed, draw }) {
  const [boxHeight, setBoxHeight] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setBoxHeight(Math.floor(e.contentRect.height)));
    observer.current.observe(node);
  }, []);
  if (fixed) return draw(260);
  return <div ref={ref} style={s.fill}>{boxHeight > 100 && draw(boxHeight)}</div>;
}

const s = {
  fill: { flex: 1, minHeight: 0 }
};
