"""Real Chromium actions: assertions check both backend responses and visible state."""
from openrec_test.lifecycle import cleanup_guard
import datetime as dt

import pytest
from playwright.sync_api import expect


def response(page, path, action, method="GET", kind=None):
    def matches(value):
        return (path in value.url and value.request.method == method and
                (kind is None or (value.request.post_data_json or {}).get("type") == kind))
    with page.expect_response(matches, timeout=180000) as pending:
        action()
    result = pending.value
    assert result.ok, f"HTTP {result.status}: {result.text()[:2000]}"
    value = result.json()
    assert value.get("ok", True) is not False, value
    assert not value.get("error"), value
    return value


def confirmed_response(page, path, action, label, target, method="POST"):
    action()
    dialog = page.get_by_role("dialog", name=f"确认{label}？")
    expect(dialog).to_be_visible()
    expect(dialog.locator("code")).to_contain_text(target)
    expect(dialog.get_by_role("button", name="取消")).to_be_focused()
    accept = dialog.get_by_role("button", name="确认" + label, exact=True)
    result = response(page, path, accept.click, method)
    expect(dialog).to_have_count(0)
    return result


def demo(page, clients, user):
    page.goto(clients["web"].base, wait_until="domcontentloaded")
    page.locator("#userId").fill(user)
    with page.expect_response(lambda value: "/api/tab/guess" in value.url and f"userId={user}" in value.url) as pending:
        page.locator("#userId").press("Tab")
    value = pending.value.json()
    assert pending.value.ok and value["userId"] == user and value["count"] > 0, value
    expect(page.locator("#grid .card").first).to_be_visible()
    expect(page.locator("#grid .unresolved")).to_have_count(0)


def console(page, clients, label):
    page.goto(clients["console"].base, wait_until="domcontentloaded")
    page.locator(".nav-item").filter(has_text=label).click()


@pytest.mark.parametrize("tab", ["hot", "new", "guess"])
def test_demo_navigation(user, clients, page, tab):
    demo(page, clients, user)
    value = response(page, "/api/tab/" + tab,
                     lambda: page.locator(f'#tabs [data-tab="{tab}"]').click())
    assert value["count"] > 0, value
    value = response(page, "/api/tab/" + tab + "?scene=scene_1",
                     lambda: page.locator("#scene").select_option("scene_1"))
    assert value["scene"] == "scene_1" and value["count"] > 0, value
    response(page, "/api/tab/", lambda: page.locator("#reload").click())
    expect(page.locator("#grid .card").first).to_be_visible()


@pytest.mark.parametrize("kind", ["collect", "buy"])
def test_demo_action_buttons(user, clients, page, poll, kind):
    demo(page, clients, user)
    response(page, "/api/feedback", lambda: page.locator(f'#grid [data-act="{kind}"]').first.click(), "POST", kind)
    poll(lambda: clients["web"].request("/api/state", params={"userId": user, "scene": "scene_0"}),
         lambda value: value["counters"][kind] > 0)


def test_demo_detail_related_back(user, clients, page):
    demo(page, clients, user)
    response(page, "/api/feedback", lambda: page.locator("#grid .card-title").first.click(), "POST", "click")
    expect(page.locator("#detail")).to_be_visible()
    expect(page.locator("#detailEntity")).not_to_be_empty()
    expect(page.locator("#relatedGrid .card").first).to_be_visible()
    page.locator("#detailBack").click()
    expect(page.locator("#grid")).to_be_visible()


@pytest.mark.parametrize("scope", ["id", "category", "tags"])
def test_demo_dislikes_and_reset(user, clients, page, poll, scope):
    demo(page, clients, user)
    # Cluster records a visible card only after the browser dwell threshold
    # and the streaming projection. Establish a key to delete before resetting.
    poll(lambda: clients["web"].request("/api/state", params={"userId": user, "scene": "scene_0"}),
         lambda value: value["counters"]["expose"] > 0)
    page.locator('#grid [data-act="feedback"]').first.click()
    response(page, "/api/feedback", lambda: page.locator(f'#grid [data-act="dislike-{scope}"]').first.click(), "POST", "dislike")
    poll(lambda: clients["web"].request("/api/state", params={"userId": user, "scene": "scene_0"}),
         lambda value: value["counters"]["dislike"] > 0)
    value = response(page, "/api/reset/dislike", lambda: page.locator("#resetDislike").click(), "POST")
    assert value["counters"]["dislike"] == 0, value
    value = response(page, "/api/reset", lambda: page.locator("#reset").click(), "POST")
    # The page immediately reloads and reports fresh exposures; a zero counter races
    # with those writes. The API suite checks zero after a quiescent reset.
    assert value["deleted"]["expose"] is True, value
    expect(page.locator("#grid .card").first).to_be_visible()


def test_console_mode_navigation(page, clients, mode):
    page.goto(clients["console"].base, wait_until="domcontentloaded")
    expect(page.locator(".nav-item").filter(has_text="Airflow 自动化")).to_have_count(1)
    expect(page.locator(".nav-item").filter(has_text="离线任务 DAG")).to_have_count(0)
    expect(page.locator(".nav-item.disabled")).to_have_count(4 if mode == "standalone" else 0)


@pytest.mark.parametrize("kind", ["USER", "ITEM", "EVENT"])
def test_console_entity_search(user, clients, page, kind):
    console(page, clients, "实体排查")
    page.get_by_role("button", name=kind, exact=True).click()
    identity = user if kind != "ITEM" else "item_2"
    page.locator(".query-form input").first.fill(identity)
    value = response(page, "/api/entities/", lambda: page.get_by_role("button", name="查询", exact=True).click())
    if kind != "EVENT":
        assert value["id"] == identity, value
        expect(page.locator(".entity-details dl").first).to_contain_text(identity)
        page.get_by_text("原始 JSON", exact=True).click()
        expect(page.locator(".entity-json")).to_contain_text(identity)
        if kind == "USER":
            events = response(page, "/api/entities/events?", page.get_by_role("button", name="查看用户行为 →").click)
            assert events["user_id"] == identity and events["event_type"] == "*"
            expect(page.get_by_role("table", name="行为明细")).to_be_visible()
    else:
        assert value is not None
        page.get_by_label("筛选物品 ID").fill("not-an-item-" + user)
        expect(page.get_by_role("table", name="行为明细").locator(".empty")).to_be_visible()
        page.get_by_label("物品 ID（精确）").fill("item_2")
        page.get_by_label("开始时间（本地）").fill("2026-01-01T00:00")
        page.get_by_label("结束时间（本地）").fill("2026-01-02T00:00")
        filtered = response(page, "/api/entities/events?", page.get_by_role("button", name="查询", exact=True).click)
        assert all(row["id"] == "item_2" for row in filtered["events"])


@pytest.mark.parametrize("kind", ["USER", "ITEM"])
def test_console_entity_discovery(page, clients, kind):
    console(page, clients, "实体排查")
    page.get_by_role("button", name=kind, exact=True).click()
    page.get_by_role("button", name="条件检索").click()
    page.get_by_label("场景", exact=True).fill("scene_0")
    path = "/api/entities/" + kind.lower() + "s?"
    listing = response(page, path, page.get_by_role("button", name="查询", exact=True).click)
    assert 0 < listing["checked"] <= 10 and listing["rows"]
    first = listing["rows"][0]
    assert first["scene"] == "scene_0"
    if listing["next"]:
        second = response(page, path, page.get_by_role("button", name="下一页").click)
        assert first["id"] not in {row["id"] for row in second["rows"]}
        response(page, path, page.get_by_role("button", name="上一页").click)
    page.locator("tbody tr").first.get_by_role("button", name=first["id"], exact=True).click()
    dialog = page.get_by_role("dialog")
    expect(dialog.locator(".entity-details")).to_contain_text(first["id"])
    dialog.get_by_role("button", name="关闭").click()
    if kind == "USER":
        events = response(page, "/api/entities/events?", page.get_by_role("button", name="查看行为").first.click)
        assert events["user_id"] == first["id"] and events["scene"] == first["scene"]


def test_console_graph_editor_publish_rollback(page, clients, unique_id):
    # Exercise the longest supported experiment name in both the card and dialog.
    unique_id = unique_id.ljust(64, "x")
    api = clients["console"]
    console(page, clients, "在线AB实验")
    page.get_by_role("button", name="Runtime 方案", exact=True).click()
    expect(page.locator(".graph-node").first).to_be_visible()
    for label in ["适应窗口", "＋", "−", "1:1"]:
        page.get_by_role("button", name=label, exact=True).click()
    try:
        page.get_by_placeholder("方案名，例如 test1 或 rank_v2").fill(unique_id)
        response(page, "/api/serving-graph/experiments", lambda: page.get_by_role("button", name="新增方案", exact=True).click(), "POST")
        button = page.get_by_role("button", name="发布方案 " + unique_id, exact=True)
        expect(button).to_be_enabled()
        card = page.locator(".experiment-select").filter(has_text=unique_id)
        expect(card).to_be_visible()
        assert card.evaluate("node => node.scrollWidth <= node.clientWidth + 1")
        # Dismissing the modal must neither submit nor change the draft.
        writes = []
        page.on("request", lambda req: writes.append(req.url) if "/serving-graph/publish" in req.url else None)
        field = page.get_by_label("超时（ms）")
        original = field.input_value()
        field.fill("0")
        button.click()
        expect(page.get_by_role("alert")).to_contain_text("正整数")
        expect(page.get_by_role("dialog")).to_have_count(0)
        field.fill(original)
        for cancel in ("Escape", "取消"):
            button.click()
            dialog = page.get_by_role("dialog")
            expect(dialog.locator("code")).to_have_text(unique_id)
            assert dialog.evaluate("node => node.scrollWidth <= node.clientWidth + 1")
            if cancel == "Escape":
                page.keyboard.press("Escape")
            else:
                dialog.get_by_role("button", name=cancel).click()
            expect(dialog).to_have_count(0)
            expect(button).to_be_focused()
            assert not writes
        first = confirmed_response(page, "/api/serving-graph/publish", button.click, "发布方案", unique_id)
        assert len(writes) == 1
        field.fill(str(int(field.input_value()) + 1))
        confirmed_response(page, "/api/serving-graph/publish", button.click, "发布方案", unique_id)
        row = page.locator(".history-list > div").filter(has_text=first["version"])
        confirmed_response(page, "/api/serving-graph/rollback", row.get_by_role("button", name="回滚至此").click,
                           "回滚方案", first["version"])
        assert api.request("/api/serving-graph", params={"experiment": unique_id})["version"] == first["version"]
    finally:
        with cleanup_guard():
            api.request("/api/serving-graph/experiments/" + unique_id, method="DELETE")


def test_console_monitor_dashboard(page, clients):
    console(page, clients, "监控大盘")
    expect(page.locator(".scrape-status")).to_contain_text("rec-server", timeout=60000)
    page.get_by_label("大盘时间范围").select_option("6h")
    assert "from=now-6h" in page.get_by_role("link", name="在 Grafana 中打开 ↗").get_attribute("href")
    expect(page.frame_locator("iframe").locator("body")).to_contain_text("API QPS by AB", timeout=60000)


@pytest.mark.cluster
def test_console_airflow_categories(page, clients):
    console(page, clients, "Airflow 自动化")
    groups = {
        "每日召回": ["openrec_daily_recall", "openrec_daily_user_recall"],
        "模型训练": ["openrec_rank_model"],
        "版本回滚": ["openrec_recall_rollback", "openrec_rank_model_rollback"],
        "集群维护": ["openrec_cluster_bootstrap"],
    }
    for title, dags in groups.items():
        group = page.locator(".dag-list section").filter(has=page.get_by_role("heading", name=title))
        for dag in dags:
            expect(group.get_by_text(dag, exact=True)).to_be_visible()
    page.get_by_text("openrec_rank_model", exact=True).click()
    expect(page.get_by_role("button", name="调度配置")).to_have_count(0)
    page.get_by_role("button", name="任务依赖").click()
    expect(page.locator(".dag-task-list button").first).to_be_visible()
    page.locator(".dag-list").get_by_text("openrec_daily_user_recall", exact=True).click()
    expect(page.get_by_role("button", name="调度配置")).to_be_visible()
    expect(page.locator(".dag-task-list")).to_have_count(0)


@pytest.mark.cluster
@pytest.mark.parametrize("dag", ["openrec_daily_recall", "openrec_daily_user_recall"])
def test_console_dag_edit_publish_rollback(page, clients, dag):
    api = clients["console"]
    path = "/api/dag-configs/" + dag
    old = api.request(path)
    baseline = old["version"] or api.request(path + "/publish", old["config"])["version"]
    try:
        console(page, clients, "Airflow 自动化")
        page.locator(".dag-list").get_by_text(dag, exact=True).click()
        page.get_by_role("button", name="调度配置", exact=True).click()
        version = page.locator(".config-panel .panel-title small")
        expect(version).to_have_text(f"当前版本 {baseline}")
        field = page.get_by_label("失败重试次数")
        expect(field).to_have_value(str(old["config"]["retries"]))
        field.fill(str(int(field.get_attribute("max")) + 1))
        page.get_by_role("button", name="校验并发布", exact=True).click()
        assert not field.evaluate("el => el.validity.valid")
        expect(page.get_by_role("dialog")).to_have_count(0)
        field.fill(str(old["config"]["retries"]))
        if len(old["config"]["algorithms"]) > 1:
            rows = page.locator(".algorithm-order")
            first_label = rows.first.locator("label").inner_text()
            rows.first.get_by_role("button", name="下移").click()
            expect(rows.nth(1).locator("label")).to_have_text(first_label)
            rows.nth(1).get_by_role("button", name="上移").click()
            expect(rows.first.locator("label")).to_have_text(first_label)
        publish = page.get_by_role("button", name="校验并发布", exact=True)
        # Establish the exact predecessor even when the active version was itself rolled back.
        first = confirmed_response(page, path + "/publish", publish.click, "发布配置", dag)
        assert first["config"] == old["config"]
        expect(version).to_have_text(f"当前版本 {first['version']}")
        retries = 0 if old["config"]["retries"] else 1
        field.fill(str(retries))
        second = confirmed_response(page, path + "/publish", publish.click, "发布配置", dag)
        assert second["version"] != first["version"]
        assert second["config"] == {**old["config"], "retries": retries}
        expect(version).to_have_text(f"当前版本 {second['version']}")
        rollback = page.get_by_role("button", name="回滚配置", exact=True)
        restored = confirmed_response(page, path + "/rollback", rollback.click, "回滚配置", dag)
        assert restored["version"] == first["version"]
        expect(version).to_have_text(f"当前版本 {first['version']}")
        active = api.request(path)
        assert active["version"] == first["version"]
        assert active["config"] == old["config"]
    finally:
        with cleanup_guard():
            api.request(path + "/rollback", {"version": baseline})
            active = api.request(path)
            assert active["version"] == baseline and active["config"] == old["config"]


@pytest.mark.cluster
def test_console_airflow_task_logs(page, clients):
    console(page, clients, "Airflow 自动化")
    page.locator(".dag-list button").filter(has_text="openrec_daily_recall").click()
    response(page, "/tasks", lambda: page.locator(".run").first.click())
    response(page, "/logs", lambda: page.locator(".task-row").first.click())
    expect(page.locator(".task-log")).to_be_visible()
    page.locator(".dag-list").get_by_text("openrec_daily_user_recall", exact=True).click()
    expect(page.locator(".task-log")).to_have_count(0)


@pytest.mark.cluster
@pytest.mark.parametrize("channel,label", [("hot", "热门召回"), ("new", "新品召回")])
def test_console_recall_preview(page, clients, channel, label):
    console(page, clients, "召回索引")
    page.locator(".tab").filter(has_text=label).click()
    panel = page.locator(".recall-preview")
    expect(panel).to_contain_text(label)
    listing = clients["console"].request("/api/recall/releases/" + channel)
    expect(page.locator(".alias")).to_contain_text(listing["alias"])
    if listing["rollback_target"]:
        previous = page.locator(".release").filter(has_text=listing["rollback_target"])
        expect(previous).to_contain_text("回滚目标")
    panel.get_by_label("场景").fill("scene_0")
    with page.expect_response(lambda r: f"/api/recall/preview/{channel}?" in r.url) as pending:
        panel.get_by_role("button", name="查询榜单").click()
    assert pending.value.ok
    rows = pending.value.json()
    assert isinstance(rows, list) and len(rows) <= 10
    if rows:
        expect(panel.locator("tbody tr td:nth-child(2)")).to_have_text([row["id"] for row in rows])
        panel.locator("tbody tr").first.get_by_role("button").click()
        dialog = page.get_by_role("dialog", name="物品详情")
        expect(dialog).to_contain_text(rows[0]["id"])
        dialog.get_by_role("button", name="关闭").click()
        expect(dialog).to_have_count(0)
    else:
        expect(panel.locator(".empty")).to_be_visible()


@pytest.mark.cluster
def test_console_recall_switch_rollback(page, clients):
    api = clients["console"]
    before = api.request("/api/recall/releases/hot")["active_indexes"]
    assert len(before) == 1
    try:
        console(page, clients, "召回索引")
        confirmed_response(page, "/api/recall/releases/switch", page.locator("button.switch").first.click,
                           "切换召回索引", "热门召回")
        assert api.request("/api/recall/releases/hot")["active_indexes"] != before
        confirmed_response(page, "/api/recall/releases/rollback",
                           page.get_by_role("button", name="↶ 回滚上一版本", exact=True).click, "回滚召回索引", "热门召回")
        assert api.request("/api/recall/releases/hot")["active_indexes"] == before
    finally:
        with cleanup_guard():
            api.request("/api/recall/releases/switch", {"algorithm": "hot", "target_index": before[0]})
            assert api.request("/api/recall/releases/hot")["active_indexes"] == before


@pytest.mark.cluster
def test_console_analytics_query_refresh(page, clients):
    console(page, clients, "数据分析")
    expect(page.locator(".analytics-filter button").first).to_be_enabled(timeout=180000)
    today = dt.datetime.now(dt.timezone.utc).date().isoformat()
    page.get_by_label("开始日期").fill(today)
    page.get_by_label("结束日期").fill(today)
    for label in ["查询", "↻ 强制刷新"]:
        value = response(page, "/api/analytics/business", lambda: page.get_by_role("button", name=label, exact=True).click())
        assert "summary" in value and "daily" in value, value
    page.get_by_role("button", name="每日明细").click()
    export = page.get_by_role("button", name="导出每日 CSV")
    if value["daily"]:
        expect(page.get_by_role("table", name="每日指标").locator("tbody tr")).to_have_count(len(value["daily"]))
        with page.expect_download() as download:
            export.click()
        assert len(download.value.path().read_text().splitlines()) == len(value["daily"]) + 1
    else:
        expect(export).to_be_disabled()
    page.get_by_role("button", name="近 7 天").click()
    expect(page.locator(".report-scope")).to_contain_text("上次结果")


@pytest.mark.cluster
def test_console_model_tabs_and_target(page, clients):
    console(page, clients, "排序模型")
    expect(page.get_by_role("heading", name="排序模型", exact=True)).to_be_visible()
    for target in ["user", "item"]:
        response(page, "/api/models/releases/global?target_type=" + target,
                 lambda: page.get_by_label("排序目标", exact=True).select_option(target))
        for label in ["全局特征中心", "离线训练", "在线部署"]:
            page.get_by_role("button", name=label, exact=True).click()
            expect(page.locator(".notice.error")).to_have_count(0)
            if label == "全局特征中心":
                query = page.get_by_label("搜索特征")
                query.fill("empty_search_result_7f092ce")
                expect(page.get_by_role("table", name="全局特征目录")).to_contain_text("没有匹配的特征")
                query.clear()
            elif label == "在线部署":
                expected = "用户排序" if target == "user" else "物品排序"
                expect(page.locator(".graph-status")).to_contain_text(expected)
                expect(page.locator(".runtime-source")).to_be_visible()
                comparison = page.get_by_role("table", name="排序版本对比")
                expect(comparison).to_have_count(0)
                boxes = page.locator(".compare-option input")
                if boxes.count() >= 2:
                    boxes.nth(0).check()
                    boxes.nth(1).check()
                    expect(comparison).to_contain_text("验证 AUC")
                    page.get_by_role("button", name="清空对比", exact=False).click()
                    expect(comparison).to_have_count(0)
    # Lifecycle training/deployment is separately exercised by rank-model acceptance.


def test_console_experiment_controls(page, clients, unique_id):
    api = clients["console"]
    deleted = False
    try:
        console(page, clients, "在线AB实验")
        page.get_by_role("button", name="Runtime 方案", exact=True).click()
        page.get_by_placeholder("方案名，例如 test1 或 rank_v2").fill(unique_id)
        response(page, "/api/serving-graph/experiments", lambda: page.get_by_role("button", name="新增方案", exact=True).click(), "POST")
        confirmed_response(page, "/api/serving-graph/publish",
                           page.get_by_role("button", name="发布方案 " + unique_id, exact=True).click, "发布方案", unique_id)
        row = page.locator(".experiment-list article").filter(has_text=unique_id)
        expect(row).to_be_visible()
        for label in ["启用", "关闭"]:
            confirmed_response(page, "/enabled", row.get_by_role("button", name=label, exact=True).click,
                               label + "方案", unique_id, "PUT")
        confirmed_response(page, "/api/serving-graph/experiments/" + unique_id,
                           row.get_by_role("button", name="删除", exact=True).click, "删除方案", unique_id, "DELETE")
        deleted = True
        expect(row).to_have_count(0)
    finally:
        with cleanup_guard():
            if not deleted:
                api.request("/api/serving-graph/experiments/" + unique_id, method="DELETE")


def test_demo_browser_exposure_and_stay(user, clients, page, poll):
    demo(page, clients, user)
    state = lambda: clients["web"].request("/api/state", params={"userId": user, "scene": "scene_0"})
    poll(state, lambda value: value["counters"]["expose"] > 0)
    # Actual dwell is the behavior under test; not a substitute for waiting on network readiness.
    page.wait_for_timeout(1500)
    response(page, "/api/feedback", lambda: page.locator('#tabs [data-tab="hot"]').click(), "POST", "stay")
    poll(state, lambda value: value["counters"]["stay"] > 0)


@pytest.mark.cluster
def test_console_airflow_pause_resume(page, clients):
    api = clients["console"]
    path = "/api/airflow/dags/openrec_daily_recall"
    original = api.request(path)["dag"]["is_paused"]
    try:
        console(page, clients, "Airflow 自动化")
        page.locator(".dag-list button").filter(has_text="openrec_daily_recall").click()
        for paused in [not original, original]:
            label = "暂停" if paused else "启用"
            confirmed_response(page, path, page.get_by_role("button", name=label, exact=True).click,
                               label + "调度", "openrec_daily_recall", "PATCH")
            assert api.request(path)["dag"]["is_paused"] is paused
    finally:
        with cleanup_guard():
            api.request(path, {"is_paused": original}, method="PATCH")
            assert api.request(path)["dag"]["is_paused"] is original
