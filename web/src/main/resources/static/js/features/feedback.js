import { t } from "../i18n.js";
import { feedback, read, send } from "../api.js";
import { $, identity, isCurrent, preview, state, toast } from "../state.js";

let latest = 0;
function counters(values, list, sequence) {
  if (!values || !isCurrent(list) || sequence !== latest) return;
  for (const row of document.querySelectorAll(".counters [data-type]")) {
    row.querySelector("b").textContent = values[row.dataset.type] ?? "–";
  }
}

export async function refreshCounters() {
  const list = identity(),
    sequence = ++latest;
  try {
    const data = await read("/api/state", list);
    counters(data.counters, list, sequence);
  } catch {
    counters({}, list, sequence);
  }
}

export async function reset(dislike, reload) {
  if (preview()) return;
  const list = identity(),
    sequence = ++latest,
    request = state.sequence;
  try {
    const data = await send(dislike ? "/api/reset/dislike" : "/api/reset", list);
    if (!isCurrent(list) || preview() || request !== state.sequence) return;
    counters(data.counters, list, sequence);
    toast(dislike ? t("已重置负反馈") : t("已重置曝光"));
    state.previous.clear();
    reload();
  } catch (error) {
    toast(t("重置失败 · ") + error.message, true);
  }
}

function attribution(item, source) {
  const { traceId, requestId } = item.list.context;
  if (!traceId) return null;
  const bytes = crypto.getRandomValues(new Uint8Array(16));
  return {
    eventId: Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join(""),
    traceId,
    requestId,
    position: item.position,
    source,
    time: Math.floor(Date.now() / 1000),
  };
}

async function submit(suffix, list, payload) {
  const sequence = isCurrent(list) ? ++latest : 0;
  try {
    const data = await feedback("/api/feedback" + suffix, {
      userId: list.userId,
      scene: list.scene,
      ...payload,
    });
    counters(data.counters, list, sequence);
    return data.ok;
  } catch (error) {
    if (isCurrent(list)) toast(t("上报失败 · ") + error.message, true);
    return false;
  }
}

export function report(item, type, value) {
  if (item.list.context.source === "preview") return Promise.resolve(false);
  return submit("", item.list, { type, itemId: item.id, value, attribution: attribution(item, "web") });
}

// A list has its own identity even on direct-table tabs without a trace.
const batches = new Map();
export function expose(node, reason) {
  const item = node.entryItem,
    list = item.list;
  if (
    node.exposed ||
    document.hidden ||
    !node.isConnected ||
    list.context.source === "preview" ||
    (state.exposureMode !== "viewport" && list.context.source !== "experiment")
  )
    return;
  node.exposed = true;
  if (!batches.has(list)) {
    const batch = { type: "expose", itemIds: [], attributions: [] };
    batches.set(list, batch);
    setTimeout(() => {
      batches.delete(list);
      submit("/batch", list, batch);
    }, 0);
  }
  const batch = batches.get(list);
  batch.itemIds.push(item.id);
  batch.attributions.push(attribution(item, reason));
}
