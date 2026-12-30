import { t } from "../i18n.js";
import { $, state, toast } from "../state.js";
import { earlyClick } from "../features/exposure.js";
import { report } from "../features/feedback.js";
import { explain, score } from "./sheet.js";
import { print } from "./illustration.js";

function tags(item) {
  if (Array.isArray(item.tags)) return item.tags.filter(Boolean);
  return String(item.tags || "")
    .split(/[,|]/)
    .map((value) => value.trim().replace(/^[\[\]"']+|[\[\]"']+$/g, ""))
    .filter(Boolean);
}

function closeMenu() {
  const active = document.querySelector('.card [aria-expanded="true"]');
  if (active) {
    active.setAttribute("aria-expanded", "false");
    active.nextElementSibling.hidden = true;
  }
  return active;
}

document.addEventListener("click", (event) => {
  if (!event.target.closest('[data-act="feedback"]')) closeMenu();
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") closeMenu()?.focus();
});

function actions(node, item) {
  const buttons = node.querySelector(".card-actions");
  const dislikes = { id: item.id, category: item.category, tags: tags(item) };
  for (const key of Object.keys(dislikes)) {
    buttons.querySelector('[data-act="dislike-' + key + '"]').disabled = !dislikes[key]?.length;
  }
  buttons.addEventListener("click", async (event) => {
    const button = event.target.closest("button");
    if (!button || button.disabled) return;
    const act = button.dataset.act;
    if (act === "feedback") {
      if (closeMenu() !== button) {
        button.nextElementSibling.hidden = false;
        button.setAttribute("aria-expanded", "true");
      }
      return;
    }
    const scope = act.split("-")[1];
    button.disabled = true;
    const ok = scope
      ? await report(item, "dislike", JSON.stringify({ [scope]: dislikes[scope] }))
      : await report(item, act);
    button.disabled = false;
    if (!ok || !node.isConnected) return;
    if (scope) {
      node.classList.add("disliked");
      toast(t("已记录负反馈，下次推荐生效"));
    } else {
      button.classList.add("done");
      toast(act === "buy" ? t("已记录购买") : t("已记录收藏"));
    }
  });
}

function card(item, fresh, openDetail) {
  const node = $("card").content.firstElementChild.cloneNode(true);
  const find = (cls) => node.querySelector("." + cls);
  node.dataset.itemId = item.id;
  node.entryItem = item;
  find("cover").prepend(print(item.id));
  find("position").textContent = String(item.position).padStart(2, "0");
  find("fresh").hidden = !fresh;
  const count = Object.keys(item.recallScores || {}).length;
  const badge = find("badge");
  badge.textContent = (item.recallFrom || t("直接召回")) + (count > 1 ? " +" + (count - 1) : "");
  badge.title = badge.textContent;
  find("total").textContent = score(item.score);
  find("card-title").textContent = item.title || item.id;
  find("card-title").title = item.title || item.id;
  find("tags").textContent = item.resolved
    ? [item.id, item.category].filter(Boolean).join(" · ")
    : t("缺少物品资料 · ") + item.id;
  node.classList.toggle("unresolved", !item.resolved);
  find("explain").onclick = () => explain(item);
  if (item.list.context.source === "preview") {
    find("card-actions").remove();
    return node;
  }
  const story = find("story");
  story.tabIndex = 0;
  story.setAttribute("role", "button");
  story.setAttribute("aria-label", t("查看详情 ") + (item.title || item.id));
  story.onkeydown = (event) => {
    if (event.key === "Enter" || event.key === " ") {
      event.preventDefault();
      story.click();
    }
  };
  story.onclick = () => {
    earlyClick(node);
    report(item, "click");
    openDetail(item, story);
  };
  actions(node, item);
  return node;
}

export function renderCards(target, data, openDetail, track = false) {
  const list = { userId: data.userId, scene: data.scene, context: data.context || {} };
  const previous = track && state.previous.get(state.tab);
  const items = data.items || [];
  target.replaceChildren(
    ...items.map((item) => card({ ...item, list }, previous && !previous.has(item.id), openDetail)),
  );
  if (track) state.previous.set(state.tab, new Set(items.map((item) => item.id)));
}
