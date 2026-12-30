export const state = {
  tab: "guess",
  userId: "user_0",
  scene: "scene_0",
  pageSize: 12,
  exposureMode: "server",
  experiment: null,
  catalog: [],
  sequence: 0,
  previous: new Map(),
  detail: null,
};

export const identity = () => ({ scene: state.scene, userId: state.userId });
export const isCurrent = (list) => list.userId === state.userId && list.scene === state.scene;
export const preview = () => state.tab === "guess" && state.experiment;
export const $ = (id) => document.getElementById(id);
export function element(tag, value, className) {
  const node = document.createElement(tag);
  node.textContent = value;
  if (className) node.className = className;
  return node;
}

let timeout;
export function toast(message, error = false) {
  $("toast").textContent = message;
  $("toast").className = error ? "show error" : "show";
  clearTimeout(timeout);
  timeout = setTimeout(() => ($("toast").className = ""), 2600);
}
