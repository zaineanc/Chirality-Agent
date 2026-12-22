import { useCallback, useRef, useState } from "react";

// An element's width in px, kept current as it resizes: [ref to put on it, width (0 until measured)]. Tables use it
// to leave out their least needed columns when narrow, so they never scroll sideways.
export default function useWidth() {
  const [width, setWidth] = useState(0);
  const observer = useRef(null);
  const ref = useCallback(node => {
    observer.current?.disconnect();
    if (!node) return;
    observer.current = new ResizeObserver(([e]) => setWidth(Math.floor(e.contentRect.width)));
    observer.current.observe(node);
  }, []);
  return [ref, width];
}
