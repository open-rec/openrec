import { t } from "../i18n.js";
import { $, identity, preview, state, element } from "../state.js";
import { read } from "../api.js";
import { renderCards } from "../components/card.js";
import { fields } from "../components/sheet.js";
import { controls, describe, expired, refreshPlans } from "./experiment.js";
import { observe, suspend } from "./exposure.js";
import { refreshCounters } from "./feedback.js";

function resetView() {
  suspend();
  state.sequence++;
  if (history.state?.openrecDetail) history.replaceState(null, "");
  state.detail = null;
  $("grid").replaceChildren();
  $("grid").hidden = false;
  $("detail").hidden = true;
  $("relatedGrid").replaceChildren();
  $("count").textContent = $("timing").textContent = $("source").textContent = "";
  $("heading").textContent = t("推荐结果");
  $("count").hidden = $("decision").hidden = $("timing").hidden = false;
  $("empty").hidden = false;
  $("decision").classList.remove("preview");
  $("decision").textContent = "";
}

export function invalidate(message) {
  resetView();
  $("empty").textContent = message;
}

export async function load() {
  resetView();
  const sequence = state.sequence;
  const plan = preview();
  controls();
  for (const tab of $("tabs").children)
    tab.setAttribute("aria-pressed", String(tab.dataset.tab === state.tab));
  if (plan && expired()) {
    $("empty").textContent = t("原体验版本不可用，请重新选择或跟随线上");
    return;
  }
  $("empty").textContent = plan ? t("正在加载指定体验…") : t("正在加载…");
  const params = { ...identity(), size: state.pageSize };
  if (plan) {
    Object.assign(params, { ab_id: plan.ab_id, revision: plan.revision });
    if ($("group").value) params.group_id = $("group").value;
  }
  const start = performance.now();
  try {
    const data = await read("/api/tab/" + state.tab, params);
    if (sequence !== state.sequence) return;
    const ctx = data.context || {};
    if (
      plan &&
      (ctx.source !== "preview" ||
        ctx.ab_id !== plan.ab_id ||
        ctx.revision !== plan.revision ||
        (params.group_id && ctx.group_id !== params.group_id))
    )
      throw new Error(t("体验身份未确认"));
    $("decision").classList.toggle("preview", ctx.source === "preview");
    $("decision").textContent = describe(ctx);
    $("decision").title = ctx.graphVersion || "";
    $("source").textContent = t(data.source || "");
    $("timing").textContent = Math.round(performance.now() - start) + " ms";
    $("timing").title = t("浏览器请求往返耗时");
    $("count").textContent = (data.items?.length || 0) + t(" 条");
    if (data.error || !data.items?.length) {
      $("empty").textContent =
        data.error ||
        (plan ? t("指定体验暂无候选，请切换用户或实验。") : t("暂无可用候选。试试切换用户、场景或重置曝光。"));
      return;
    }
    $("empty").hidden = true;
    renderCards($("grid"), data, openDetail, true);
    observe();
  } catch (error) {
    if (sequence !== state.sequence) return;
    $("empty").textContent = plan ? t("指定体验不可用，请重新选择或跟随线上") : t("加载失败 · ") + error.message;
    if (plan) refreshPlans(invalidate);
  } finally {
    if (sequence === state.sequence) refreshCounters();
  }
}

function returnToList() {
  if (!state.detail) return;
  suspend();
  const { scroll, focus } = state.detail;
  state.detail = null;
  $("relatedGrid").replaceChildren();
  $("detail").hidden = true;
  $("grid").hidden = false;
  $("heading").textContent = t("推荐结果");
  $("count").hidden = $("decision").hidden = $("timing").hidden = false;
  focus.focus({ preventScroll: true });
  window.scrollTo(0, scroll);
  observe();
}

export function back() {
  if (!state.detail) return;
  if (history.state?.openrecDetail) history.back();
  else returnToList();
}

history.scrollRestoration = "manual";
window.addEventListener("popstate", returnToList);

async function openDetail(item, story) {
  suspend();
  if (!state.detail) {
    state.detail = { scroll: scrollY, focus: story };
    history.pushState({ openrecDetail: true }, "");
  }
  const sequence = ++state.sequence;
  $("grid").hidden = true;
  $("detail").hidden = false;
  $("heading").textContent = t("物品详情");
  $("count").hidden = $("decision").hidden = $("timing").hidden = true;
  const info = element("details", "");
  info.append(
    element("summary", t("全部物品字段")),
    fields(
      [
        "id",
        "title",
        "category",
        "tags",
        "scene",
        "weight",
        "status",
        "pubTime",
        "modifyTime",
        "expireTime",
        "extFields",
      ].map((key) => [key, item[key]]),
    ),
  );
  $("detailEntity").replaceChildren(
    element("h2", item.title || item.id),
    element("p", [item.id, item.category, item.tags].filter(Boolean).join(" · ")),
    info,
  );
  $("relatedGrid").replaceChildren();
  $("relatedEmpty").hidden = false;
  $("relatedEmpty").textContent = t("相关推荐加载中…");
  $("detailBack").focus({ preventScroll: true });
  window.scrollTo(0, 0);
  try {
    // Use the explicit item trigger independently of the clicked list's A/B arm.
    const data = await read("/api/tab/related", { ...identity(), size: state.pageSize, itemId: item.id });
    if (!state.detail || sequence !== state.sequence) return;
    refreshCounters();
    $("relatedEmpty").hidden = !!data.items?.length;
    $("relatedEmpty").textContent = data.error || t("暂无相关推荐");
    renderCards($("relatedGrid"), data, openDetail);
    observe();
  } catch (error) {
    if (state.detail && sequence === state.sequence)
      $("relatedEmpty").textContent = t("相关推荐加载失败 · ") + error.message;
  }
}
