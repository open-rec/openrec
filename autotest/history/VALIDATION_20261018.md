# OpenRec 目录重构与本地镜像复用验收（2026-10-18）

Standalone 和 cluster 均通过完整功能回归。最终两轮都使用已有本地镜像加载最新工作区代码，
没有构建或拉取镜像。结束时保留 cluster 运行，未删除 Docker 数据卷。

| 检查 | Standalone | Cluster |
|---|---:|---:|
| API | 13 通过，15 跳过 | 28 通过 |
| Demo API | 12 通过 | 12 通过 |
| Chromium UI | 17 通过，7 跳过 | 24 通过 |
| LR/FM/LightGBM 模型 UI 全流程 | 1 跳过 | 1 通过 |
| 功能用例合计 | **42 通过，23 模式不适用跳过** | **65 通过，0 跳过** |
| 删除传播、特征一致性、统计分析、每日召回、模型生命周期 | 不适用 | **5 项全部通过** |

两种模式的启动、数据导入、推荐预热和冒烟也均通过。Cluster 包括 Kafka → Spark → Redis/Hive、
Airflow 召回发布与别名切换、离线训练、在线评分、模型回滚和重启恢复。

- Standalone 完整报告 (`reports/20261018T092446Z-standalone-15a6aefd/index.html`)
- Cluster 完整报告 (`reports/20261018T094444Z-cluster-5c810306/index.html`)

报告位于验收主机本地、按仓库规则不提交的 `reports/` 目录；报告包含各组日志、JUnit、
工作区版本信息及功能验收超时配置。从远端克隆仓库后不能直接访问这些本地报告。

## 执行命令

在 auto-test 仓库中依次执行：

```bash
RECOMMEND_DEADLINE_MS=10000 OPENREC_GRAPH_NODE_TIMEOUT_MS=1000 \
/tmp/openrec-regression-venv/bin/python run.py standalone \
  --restart --suite full --continue-on-failure \
  --browser-path /tmp/openrec-regression-browsers

RECOMMEND_DEADLINE_MS=10000 OPENREC_GRAPH_NODE_TIMEOUT_MS=1000 \
/tmp/openrec-regression-venv/bin/python run.py cluster \
  --restart --suite full --continue-on-failure \
  --browser-path /tmp/openrec-regression-browsers
```

上述超时设置用于功能验收，不代表默认延迟或性能 SLA 验收。

## 修复与行为变化

- 分发路径统一使用 `openrec/standalone`、`openrec/cluster`、`openrec/data/test`，
  auto-test 的启动、验收脚本、数据定位和版本记录均使用新目录。
- auto-test 的 `--start` / `--restart` 默认传入 `--reuse-images`；需要构建镜像时显式使用
  `--build-images`。`--local` 仍只用于选择下载镜像源。
- 复用模式使用 `--no-build --pull never`，缺少所需镜像直接失败。Java 服务、插件、SDK、
  初始化器、实时处理器、Demo 和控制台前端从当前源码编译；Python 代码通过挂载加载，
  Spark 分发 ZIP 重新生成。已有镜像负责提供兼容的运行环境和依赖。
- 控制台源码和静态产物放在同一运行目录，避免只读父目录下创建嵌套挂载点失败。
- rank-engine 显式通过 Bash 执行挂载的启动脚本，不依赖 Dockerfile 中的 chmod。
- 更新初始化任务名称的 RedisService 注释经过 Java 格式化，修复构建格式检查阻塞。

依赖或 Dockerfile 变化时仍需显式重建相应镜像。本轮最终结果是当前代码在已有镜像依赖环境中
的回归；不是所有镜像的全量重建验收。

## 补充校验与失败记录

- auto-test：`/tmp/openrec-regression-venv/bin/python -m unittest discover -s tests -q`，22 项通过。
- openrec：`python3 -m unittest discover -s scripts/tests -q`，54 项通过。
- openrec：`bash scripts/ci/validate.sh` 通过；环境没有 shellcheck，Shell 验证为语法检查。
- 新增本地源码装配测试，覆盖两种模式的挂载结构和 Spark ZIP 内容；rank-engine 启动修复后
  该测试再次通过。

早期尝试的报告均保留：首次 standalone 构建遇到 Java 注释格式问题；cluster 镜像构建在
下载依赖时按用户要求取消；新增复用入口曾遇到控制台嵌套挂载和 rank-engine 启动权限问题。
这些问题修复后重新运行了上述最终完整回归，没有通过删减用例或放宽断言掩盖失败。
