import { t } from "../i18n.js";
import { $, state, preview } from "../state.js";
import { read } from "../api.js";

let refreshId = 0;
let catalogReady = false;
export function expired() {
  const chosen = state.experiment;
  return (
    chosen && !state.catalog.some((plan) => plan.ab_id === chosen.ab_id && plan.revision === chosen.revision)
  );
}
export function controls() {
  const plan = preview();
  $("experiment").disabled = state.tab !== "guess" || !state.catalog.length;
  $("groupControl").hidden = !plan || expired();
  const status =
    state.tab !== "guess"
      ? t("仅用于猜你喜欢")
      : !catalogReady
        ? t("实验目录暂不可用")
        : !state.catalog.length
          ? t("暂无生效实验")
          : t("选择实验，进入只读体验");
  const select = $("experiment");
  select.selectedIndex =
    state.tab === "guess"
      ? state.catalog.findIndex((p) => p.ab_id === plan?.ab_id && p.revision === plan.revision)
      : -1;
  select.title = select.selectedOptions[0]?.textContent || status;
  $("catalogStatus").textContent = select.selectedIndex === -1 ? status : "";
  $("follow").disabled = !plan;
  $("reset").disabled = $("resetDislike").disabled = !!plan;
  $("identity").textContent = state.userId + " · " + state.scene + "  ›";
}

export function describe(ctx) {
  if (state.tab !== "guess") return t("实时读取召回表 · 不参与实验");
  const parts = [ctx.source === "preview" ? t("指定体验 · 只读，不计入报表") : t("跟随线上")];
  if (ctx.ab_id) parts.push(ctx.ab_id + " / r" + ctx.revision + " / " + ctx.group_id + t(" 组"));
  else parts.push(t("未入组"));
  if (ctx.runtime) parts.push(ctx.runtime);
  if (ctx.timedOut || ctx.degraded) parts.push(ctx.timedOut ? t("超时") : t("降级"));
  return parts.join(" · ");
}

export async function refreshPlans(invalidate) {
  const id = ++refreshId;
  const data = await read("/api/experiments").catch(() => ({ available: false }));
  if (id !== refreshId) return;
  const plans = data.activeExperiments || [];
  catalogReady = !!data.available;
  const wasExpired = expired();
  if (JSON.stringify(state.catalog) !== JSON.stringify(plans)) {
    state.catalog = plans;
    $("experiment").replaceChildren(
      ...plans.map((plan) => new Option([plan.name, plan.ab_id, plan.scene].join(" · "), plan.ab_id)),
    );
  }
  // Keep the original selection pinned until the user explicitly leaves preview.
  if (!wasExpired && expired()) {
    state.previous.clear();
    if (state.tab === "guess") invalidate(t("原体验版本不可用，请重新选择或跟随线上"));
  }
  controls();
}

export function selectPlan(plan = null) {
  state.experiment = plan;
  $("group").value = "";
  if (plan) {
    if (!Array.from($("scene").options).some((o) => o.value === plan.scene))
      $("scene").add(new Option(plan.scene, plan.scene));
    state.scene = $("scene").value = plan.scene;
  }
  state.previous.clear();
}
