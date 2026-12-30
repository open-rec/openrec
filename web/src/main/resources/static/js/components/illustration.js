// Small deterministic prints for fixture items, which have no poster field.
const palettes = [
  ["#c3d7db", "#fdefcc", "#668f95", "#34535c", "#183736"],
  ["#ecd8b5", "#f26d41", "#d3a264", "#b15d3e", "#562d35"],
  ["#ced9a9", "#fffacb", "#94af78", "#427964", "#153f3b"],
  ["#c5c5df", "#fff4da", "#9498c4", "#48568a", "#282d55"],
  ["#f4c6b5", "#fff1b7", "#e39984", "#b05256", "#5a303d"],
  ["#c4ded2", "#ffb657", "#68aa9c", "#236678", "#183751"],
];
const paths = {
  reload: "M20 11a8 8 0 1 0-2 6M20 5v6h-6",
  back: "M20 12H4m7-7-7 7 7 7",
  close: "m6 6 12 12M18 6 6 18",
  star: "m12 3 2.85 5.8 6.4.94-4.63 4.5 1.1 6.38L12 17.6l-5.72 3 1.1-6.37-4.63-4.5 6.4-.94Z",
  bag: "M5 8h14l1 13H4L5 8Zm4 1V6a3 3 0 0 1 6 0v3",
  minus: "M7 12h10M21 12a9 9 0 1 0-18 0 9 9 0 1 0 18 0",
  info: "M12 11v5M12 8v.2M21 12a9 9 0 1 0-18 0 9 9 0 1 0 18 0",
  grid: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h6v6h-6z",
  activity: "M3 13h5l3-8 4 14 2-6h4",
  settings: "M4 7h9m4 0h3M4 17h3m4 0h9M17 7a2 2 0 1 0-4 0 2 2 0 1 0 4 0M11 17a2 2 0 1 0-4 0 2 2 0 1 0 4 0",
};
function svg(tag, attributes) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [key, value] of Object.entries(attributes)) node.setAttribute(key, value);
  return node;
}
export function icons(root) {
  for (const slot of root.querySelectorAll("[data-icon]")) {
    const icon = svg("svg", { viewBox: "0 0 24 24", "aria-hidden": true });
    icon.append(svg("path", { d: paths[slot.dataset.icon] }));
    slot.append(icon);
  }
}
export function print(id) {
  let seed = 2166136261;
  for (const ch of String(id)) seed = Math.imul(seed ^ ch.charCodeAt(0), 16777619);
  function random(n) {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return Math.floor((n * seed) / 4294967296);
  }
  const art = svg("svg", { viewBox: "0 0 300 110", preserveAspectRatio: "xMidYMid slice" });
  const [sky, sun, ...layers] = palettes[random(palettes.length)];
  art.append(svg("rect", { width: 300, height: 110, fill: sky }));
  const x = 84 + random(140);
  art.append(svg("circle", { cx: x, cy: 30 + random(26), r: 16 + random(16), fill: sun }));
  const angular = random(2);
  layers.forEach((color, i) => {
    let d = "M-4 114";
    const bottom = 65 + i * 21;
    for (let xx = -4; xx <= 340; xx += 38) {
      const y = bottom - random(angular ? 43 : 35);
      d += (xx < 0 || angular ? " L" : " S" + (xx - 17) + " " + y + " ") + xx + " " + y;
    }
    art.append(svg("path", { d: d + " V115 Z", fill: color }));
  });
  for (let i = 0; i < 3; i++) {
    const y = 18 + random(32);
    art.append(
      svg("path", {
        d: "M" + (x > 150 ? random(95) + 15 : random(80) + 201) + " " + y + "h" + (12 + random(33)),
        stroke: "#fff",
        "stroke-width": 1.5,
        opacity: 0.57,
      }),
    );
  }
  return art;
}
