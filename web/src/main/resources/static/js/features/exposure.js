import { $, state } from "../state.js";
import { expose, report } from "./feedback.js";

const visible = new Map();
let observer;

function dockHeight() {
  return document.querySelector(".dock").offsetHeight;
}

function leave(node) {
  const view = visible.get(node);
  if (!view) return;
  visible.delete(node);
  clearTimeout(view.timer);
  const seconds = Math.floor((performance.now() - view.since) / 1000);
  if (seconds) report(node.entryItem, "stay", String(seconds));
}

export function suspend() {
  observer?.disconnect();
  observer = null;
  for (const node of visible.keys()) leave(node);
}

export function observe() {
  suspend();
  if (document.hidden || $("sheet").open || !window.IntersectionObserver) return;
  observer = new IntersectionObserver(
    (entries, current) => {
      if (observer !== current || document.hidden) return;
      for (const { target: node, isIntersecting, intersectionRatio } of entries) {
        if (!isIntersecting || intersectionRatio < 0.5) leave(node);
        else if (!visible.has(node))
          visible.set(node, {
            since: performance.now(),
            timer: setTimeout(() => expose(node, "viewport"), 1000),
          });
      }
    },
    { threshold: 0.5, rootMargin: "0px 0px -" + dockHeight() + "px 0px" },
  );
  for (const node of $(state.detail ? "relatedGrid" : "grid").children) {
    if (node.entryItem?.list.context.source !== "preview") observer.observe(node);
  }
}

export function earlyClick(node) {
  const box = node.getBoundingClientRect();
  const height = Math.min(box.bottom, innerHeight - dockHeight()) - Math.max(box.top, 0);
  const width = Math.min(box.right, innerWidth) - Math.max(box.left, 0);
  if (width > 0 && height > 0 && width * height >= (box.width * box.height) / 2) expose(node, "early-click");
}
