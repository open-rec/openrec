import { initLanguage, t } from "./i18n.js";
import { $, state, toast } from "./state.js";
import { read } from "./api.js";
import { icons } from "./components/illustration.js";
import { showPanel } from "./components/sheet.js";
import { refreshPlans, selectPlan } from "./features/experiment.js";
import { observe, suspend } from "./features/exposure.js";
import { reset } from "./features/feedback.js";
import { load, invalidate, back } from "./features/recommendation.js";

function changeTab(tab) {
  state.tab = tab;
  window.scrollTo(0, 0);
  load();
}

async function boot() {
  // A locale switch must keep read-only previews pinned to their original revision.
  const restored = history.state?.languageSwitch;
  if (restored) history.replaceState(null, "");
  initLanguage(() => {
    const { userId, scene, tab, experiment } = state;
    history.replaceState({ languageSwitch: { userId, scene, tab, experiment, group: $("group").value } }, "");
  });
  icons(document);
  icons($("card").content);
  const config = await read("/api/config").catch((error) => {
    toast(t("无法读取演示配置 · ") + error.message, true);
    return {};
  });
  for (const key of ["userId", "scene", "pageSize", "exposureMode"]) state[key] = config[key] ?? state[key];
  if (restored) {
    state.userId = restored.userId;
    state.scene = restored.scene;
    state.tab = restored.tab;
  }
  $("userId").value = state.userId;
  $("userId").disabled = false;
  for (const scene of new Set([...(config.scenes || []), state.scene]))
    $("scene").add(new Option(scene, scene));
  $("scene").value = state.scene;
  for (const counter of document.querySelectorAll(".counters [data-type]")) {
    if (config.affectingBehaviours?.includes(counter.dataset.type)) {
      counter.classList.add("affecting");
      counter.title = t("影响下次推荐");
    }
  }
  $("exposureNote").textContent =
    state.exposureMode === "viewport"
      ? t("卡片至少一半进入视口并持续一秒后记录曝光。提前点击可见卡片也会记录曝光。")
      : t("当前使用服务端曝光。在线实验分组由浏览器按卡片可见性记录曝光。");
  $("tabs").onclick = (event) => {
    const button = event.target.closest("[data-tab]");
    if (button) changeTab(button.dataset.tab);
  };
  $("reload").onclick = load;
  $("userId").onchange = () => {
    state.userId = $("userId").value = $("userId").value.trim() || "user_0";
    state.previous.clear();
    load();
  };
  $("userId").onkeydown = (event) => {
    if (event.key === "Enter") event.target.blur();
  };
  $("scene").onchange = () => {
    state.scene = $("scene").value;
    selectPlan();
    refreshPlans(invalidate);
    load();
  };
  $("experiment").onchange = () => {
    selectPlan(state.catalog[$("experiment").selectedIndex]);
    changeTab("guess");
  };
  $("follow").onclick = () => {
    selectPlan();
    changeTab("guess");
  };
  $("group").onchange = () => {
    state.previous.clear();
    load();
  };
  $("detailBack").onclick = back;
  $("reset").onclick = () => reset(false, load);
  $("resetDislike").onclick = () => reset(true, load);
  $("home").onclick = () => (state.detail ? back() : window.scrollTo(0, 0));
  for (const button of document.querySelectorAll("[data-panel]"))
    button.onclick = () => showPanel(button.dataset.panel);
  window.addEventListener("pagehide", suspend);
  window.addEventListener("pageshow", (event) => {
    if (event.persisted) observe();
  });
  matchMedia("(max-width: 760px)").addEventListener("change", observe);
  document.addEventListener("visibilitychange", () => (document.hidden ? suspend() : observe()));
  window.addEventListener("focus", () => refreshPlans(invalidate));
  setInterval(() => {
    if (!document.hidden) refreshPlans(invalidate);
  }, 30000);
  if (restored?.experiment) {
    selectPlan(restored.experiment);
    $("group").value = restored.group;
    await refreshPlans(invalidate);
  } else {
    refreshPlans(invalidate);
  }
  load();
}
boot();
