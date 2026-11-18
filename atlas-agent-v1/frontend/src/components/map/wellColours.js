// PROTOTYPE: the well view's colours, shared by its 3D, Log and Section tabs.
// Rock types in the mud-log convention (the strip log's codes): sandstone yellow, siltstone tan, shale green-grey...
export const LITH = { SS: ["Sandstone", "#e8c547"], SLTST: ["Siltstone", "#b9a173"], SHALE: ["Shale", "#7f9a83"],
                      SHGY: ["Shale, grey", "#9aa3ab"], LS: ["Limestone", "#6f9fd8"], DOL: ["Dolomite", "#b48ad6"],
                      COAL: ["Coal", "#2b2b2b"] };
// coal is drawn a little lighter on the dark 3D background, so its layer still shows
const ROCK_3D = { ...Object.fromEntries(Object.entries(LITH).map(([k, [, c]]) => [k, c])), COAL: "#4b4f56" };
export const NOT_DESCRIBED = "#5d6878";
// One colour per formation, in depth order: eight hues that differ from their neighbours (none gold, the app's
// highlight, nor the blue of the lateral and stages); a formation's layer, top ring, label and list swatch share it
const FORMATION = ["#e9a15b", "#8fc79a", "#c49ad9", "#e5807a", "#d4b08c", "#8fd3c7", "#c3c56f", "#e39ac0"];

// mode "formation" | "rock": { name: hex }
export function formationColours(formations, mode) {
  return Object.fromEntries(formations.map((f, k) => {
    if (mode === "rock") return [f.name, ROCK_3D[f.rock?.code] || NOT_DESCRIBED];
    return [f.name, FORMATION[k % FORMATION.length]];
  }));
}

// what a formation's rock type rests on, for the list: "Shale 90% · strip log", "Sandstone · from its name"
export function rockText(f) {
  if (!f.rock?.code) return "Rock type not described";
  const name = (LITH[f.rock.code] || [f.rock.code])[0];
  if (f.rock.source === "strip log") {
    return `${name} ${Math.round(100 * (f.rock.shares?.[f.rock.code] || 0))}% · strip log`;
  }
  return `${name} · from its name`;
}
