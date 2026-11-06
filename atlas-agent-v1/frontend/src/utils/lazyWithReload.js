import React from "react";

// React.lazy for a part of the page loaded on demand (its own file), that survives Atlas being rebuilt while a tab
// stays open: each build renames those files and removes the old ones, so an open tab asks for a file that is gone. Then
// the page reloads once to get the new files (once per tab session, so a file that is really missing still shows its
// error instead of reloading forever).
const KEY = "atlas.reloadedForCode";

export default function lazyWithReload(load) {
  return React.lazy(() => load()
    .then(module => {
      try { window.sessionStorage.removeItem(KEY); } catch { /* storage blocked: nothing to clear */ }
      return module;
    })
    .catch(error => {
      let tried = false;
      try {
        tried = window.sessionStorage.getItem(KEY) === "1";
        window.sessionStorage.setItem(KEY, "1");
      } catch { tried = true; }  // without storage, never reload (it couldn't tell a second try)
      if (tried) throw error;
      window.location.reload();
      return new Promise(() => {});  // the page is reloading
    }));
}
