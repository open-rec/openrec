import { t } from "../i18n.js";
import { $, element } from "../state.js";
import { observe, suspend } from "../features/exposure.js";

const sheet = $("sheet");
let restore;

function show(title, body, cleanup) {
  suspend();
  restore = cleanup;
  $("sheetTitle").textContent = title;
  $("sheetContent").replaceChildren(body);
  sheet.showModal();
  sheet.scrollTop = 0;
}

export function showPanel(id) {
  const panel = $(id);
  show(id === "activity" ? t("行为记录") : t("推荐设置"), panel, () => $(id + "Host").append(panel));
}
export function fields(entries) {
  const list = element("dl", "", "fields");
  for (const [key, value] of entries) {
    const text = typeof value === "object" && value != null ? JSON.stringify(value) : value;
    list.append(element("dt", key), element("dd", text == null || text === "" ? "—" : text));
  }
  return list;
}
export const score = (value) => (Number.isFinite(value) ? value.toFixed(4) : "—");

export function explain(item) {
  const ctx = item.list.context;
  const body = element("div", "", "explanation");
  body.append(element("h3", item.title || item.id), element("p", item.id));
  const contributions = Object.entries(item.recallScores ?? {});
  if (!contributions.length && item.recallFrom) contributions.push([item.recallFrom, item.recallScore]);
  body.append(element("h4", t("召回来源")));
  if (contributions.length) body.append(fields(contributions.map(([key, value]) => [key, score(value)])));
  else body.append(element("p", t("当前榜单未返回分路分数")));
  const ranking = [
    [t("最终分数"), score(item.score)],
    [t("排序分数"), score(item.rankScore)],
  ];
  if (ctx.timedOut || ctx.degraded) ranking.push([t("执行状态"), ctx.timedOut ? t("请求超时") : t("发生降级")]);
  body.append(element("h4", t("候选与排序")), fields(ranking));
  if (item.rankScore == null) body.append(element("small", t("本次没有返回模型排序分数。")));
  if (ctx.runtime || ctx.ab_id) {
    const route = [
      ["Runtime", ctx.runtime],
      [t("运行图版本"), ctx.graphVersion],
    ];
    if (ctx.ab_id) route.push([t("实验 ID"), ctx.ab_id], [t("修订版本"), ctx.revision], [t("分组"), ctx.group_id]);
    route.push([t("请求 ID"), ctx.requestId], [t("追踪 ID"), ctx.traceId]);
    body.append(element("h4", ctx.source === "preview" ? t("只读体验") : t("本次请求")), fields(route));
  }
  show(t("推荐解释"), body);
}

$("close").onclick = () => sheet.close();
sheet.addEventListener("click", (e) => {
  const b = sheet.getBoundingClientRect();
  if (
    e.target === sheet &&
    (e.clientX < b.left || e.clientX > b.right || e.clientY < b.top || e.clientY > b.bottom)
  )
    sheet.close();
});
sheet.addEventListener("close", () => {
  restore?.();
  restore = null;
  $("sheetContent").replaceChildren();
  observe();
});
