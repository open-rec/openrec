const storageKey = "openrec.language";
function language() {
  try {
    const saved = localStorage.getItem(storageKey);
    if (saved === "zh-CN" || saved === "en") return saved;
  } catch { /* Storage can be disabled in a private window. */ }
  return /^zh\b/i.test(navigator.language) ? "zh-CN" : "en";
}

const locale = language();
const english = {
  "OpenRec · 推荐体验": "OpenRec · Recommendations",
  "rec-server / 指定体验 · 只读": "rec-server / Preview · Read only",
  "推荐榜单": "Feeds", "猜你喜欢": "For you", "热门推荐": "Popular", "新品推荐": "New",
  "重新加载": "Refresh", "用户": "User", "场景": "Scene", "AB 实验": "A/B test",
  "读取中…": "Loading…", "体验组": "Group", "按实验配比": "Assigned group",
  "点击": "Clicks", "曝光": "Views", "负反馈": "Dislike", "购买": "Buy", "收藏": "Save",
  "驻留": "Dwell", "重置曝光": "Reset views", "重置负反馈": "Reset dislikes",
  "推荐列表": "Recommended items", "返回推荐列表": "Back to feed", "相关推荐": "Related items",
  "数据来源与行为说明": "How recommendations and feedback work",
  "猜你喜欢与相关推荐通过 SDK 请求 rec-server。热门和新品读取生效中的 Elasticsearch 召回表。": "For you and Related items use rec-server via the SDK. Popular and New read the active Elasticsearch indexes.",
  "标记绿点的行为会影响后续推荐。指定实验体验为只读，不上报行为。卡片图案根据物品 ID 生成。": "Events marked with a green dot affect future recommendations. Experiment previews are read only. Artwork is generated from item IDs.",
  "移动端操作": "Navigation", "推荐": "Feed", "行为": "Activity", "设置": "Settings",
  "关闭": "Close", "新出现": "New here", "不喜欢此物品": "Hide item", "屏蔽类目": "Hide category",
  "屏蔽标签": "Hide tags",
  "未确认操作": "Action unconfirmed",
  "无法读取演示配置 · ": "Could not read demo settings · ",
  "影响下次推荐": "Affects the next recommendation",
  "卡片至少一半进入视口并持续一秒后记录曝光。提前点击可见卡片也会记录曝光。": "An impression is counted after half the card is visible for a second or you click it while at least half is visible.",
  "当前使用服务端曝光。在线实验分组由浏览器按卡片可见性记录曝光。": "The server records impressions. Experiment groups use actual card visibility in the browser.",
  "已记录负反馈，下次推荐生效": "Feedback saved for the next request",
  "已记录购买": "Purchase saved",
  "已记录收藏": "Saved to collection",
  "直接召回": "Direct retrieval",
  "缺少物品资料 · ": "Missing item data · ",
  "查看详情 ": "View details ",
  "行为记录": "Activity",
  "推荐设置": "Settings",
  "召回来源": "Retrieval sources",
  "当前榜单未返回分路分数": "No channel scores for this list",
  "最终分数": "Final score",
  "排序分数": "Model score",
  "执行状态": "Status",
  "请求超时": "Request timed out",
  "发生降级": "Degraded response",
  "候选与排序": "Candidates and ranking",
  "本次没有返回模型排序分数。": "This response has no model scores.",
  "运行图版本": "Graph version",
  "实验 ID": "Experiment ID",
  "修订版本": "Revision",
  "分组": "Group",
  "请求 ID": "Request ID",
  "追踪 ID": "Trace ID",
  "只读体验": "Read-only preview",
  "本次请求": "This request",
  "推荐解释": "Why this item?",
  "仅用于猜你喜欢": "For You only",
  "实验目录暂不可用": "Experiment list unavailable",
  "暂无生效实验": "No active experiments",
  "选择实验，进入只读体验": "Choose an experiment to preview",
  "实时读取召回表 · 不参与实验": "Live index · Outside experiments",
  "指定体验 · 只读，不计入报表": "Read-only preview · Excluded from reports",
  "跟随线上": "Live routing",
  " 组": "",
  "未入组": "Unassigned",
  "超时": "Timeout",
  "降级": "Degraded",
  "原体验版本不可用，请重新选择或跟随线上": "Preview expired. Select another revision or return to live routing.",
  "已重置负反馈": "Dislikes cleared",
  "已重置曝光": "Impressions cleared",
  "重置失败 · ": "Reset failed · ",
  "上报失败 · ": "Could not send event · ",
  "推荐结果": "Recommendations",
  "正在加载指定体验…": "Loading preview…",
  "正在加载…": "Loading…",
  "体验身份未确认": "Preview identity unconfirmed",
  "浏览器请求往返耗时": "Browser round-trip time",
  " 条": " items",
  "指定体验暂无候选，请切换用户或实验。": "No preview candidates. Try another user or experiment.",
  "暂无可用候选。试试切换用户、场景或重置曝光。": "No candidates. Try another user or scene, or reset impressions.",
  "指定体验不可用，请重新选择或跟随线上": "Preview unavailable. Reselect it or return to live routing.",
  "加载失败 · ": "Load failed · ",
  "物品详情": "Item details",
  "全部物品字段": "All item fields",
  "相关推荐加载中…": "Loading related items…",
  "暂无相关推荐": "No related items",
  "相关推荐加载失败 · ": "Could not load related items · "
};

export function t(key) {
  return locale === "en" ? english[key] ?? key : key;
}

// Translate static markup once, before the application renders any catalog or user data.
export function initLanguage(beforeSwitch) {
  document.documentElement.lang = locale;
  for (const root of [document, ...Array.from(document.querySelectorAll("template"), (el) => el.content)]) {
    const texts = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    while (texts.nextNode()) {
      const node = texts.currentNode;
      const key = node.data.trim();
      if (Object.hasOwn(english, key)) node.data = node.data.replace(key, t(key));
    }
    for (const element of root.querySelectorAll("[aria-label], [title]")) {
      for (const attr of ["aria-label", "title"])
        if (element.hasAttribute(attr)) element.setAttribute(attr, t(element.getAttribute(attr)));
    }
  }
  const button = document.getElementById("language");
  const next = locale === "en" ? "zh-CN" : "en";
  button.textContent = next === "en" ? "EN" : "中文";
  button.lang = next;
  button.title = next === "en" ? "English" : "简体中文";
  button.onclick = () => {
    try {
      beforeSwitch();
      localStorage.setItem(storageKey, next);
      location.reload();
    } catch {
      button.textContent = locale === "en" ? "Storage blocked" : "存储不可用";
    }
  };
}
