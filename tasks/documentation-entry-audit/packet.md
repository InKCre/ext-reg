# Registry 文档走查记录

走查开始时 `origin/main` 为 `2a03bbb`；交付前以 [#94](https://github.com/InKCre/ext-reg/pull/94) 合并后的 `9dafd7c` 重新核对。表中「修改前」指开始走查时。远端 `develop` 当时为 `6c487fa`，另含 Rust 原生分发和 Rust SDK 变更。验收部署、工具链与 Registry 行为以新版 `main` 为准。

## 来自 11 月实际协作的问题

- 用户在 11 月 20–23 日多次明确去中心化是 Forge 方案前提，要求优先利用已有制品托管，避免每位作者另开静态站，同意验证两种路径，并明确第一方与第三方应通过同一个发现入口。检查发现 [ext-reg #76](https://github.com/InKCre/ext-reg/pull/76) 仍是 Draft，head 为 `cf6ad27`。从 README 走到 Registry API、作者说明与当前 Runtime，没有找到 `main` 上的 Forge loader；后续改动依据相应候选和 Hub 合同。
- 同一次协作中，用户要求重新考虑逐 Peer 参与设计。当前 Spoke 固定的 Hub 合同和 Runtime 仍表达共享配置、业务状态与每 Peer 选择的两个层面。新入口直接导航到该合同，同时把重设计留给跨仓产品任务。用户的个人部署验收和当时的 Heroku 配额属于那次任务。
- 11 月 6 日给 Rust 相关任务的 ext-reg 写入授权止于 `develop`，且允许使用预览。本轮用户另行明确五仓进入 `main`，采用该任务当前决定。开发目标及预览机制由仓库工作流解释。
- 11 月 27 日检索到 ext-reg 测试验收会话及重启指令，未找到其中独立确认的新产品合约。仓库自己的验收说明由 CI、隔离数据库约束和真实预览脚本验证。

## 从实际入口重走

| 要回答的问题 | 修改前 | 修改后及事实来源 |
| --- | --- | --- |
| 用户选发行后到哪里安装？旧链接能否继续使用？ | README 只提公共目录，需自行找到 Registry Web，扩展分发与返回目标不可见 | README → Registry Web「Public discovery」→ 路由、模板及 HTTP 检查，明确 Python/MF、自定义 App origin、旧参数兼容及两参数冲突 400 |
| 作者怎样拿到 CLI、分别发布 wheel、Remote 或文档？ | README 用未指明来源的 pip 安装，Toolkit README 和文档示例将 0.3 与 v2 参数混用 | README → Toolkit README → 正式 GitHub Release wheel、Hub 的 Python 发布示例、Publisher 或静态文档协议。CLI 对精确坐标及候选参数有可执行定义。Web Runtime 查询新文档时须传精确分发，省略该参数走历史 v1 |
| 新贡献者怎样启动服务、跑本地检查？ | README／AGENTS 指向 uv 和 Worker，CONTRIBUTING 声称有 Pyodide Worker build | README 或 AGENTS → CONTRIBUTING → 本地开发「验证」→ Python、PDM、pnpm、一次性实例和 CI 容器检查。独立实例要求覆盖迁移创建实例级角色。#94 提供的 Python Peer、浏览器和 CI 候选联调同样从本地开发说明进入 |
| 评审者从哪里得到目标 PR 的 URL 和真实样例？ | 有预览基础设施说明，缺少从 PR 状态与 SHA 到数据和实际安装的顺序 | README → PR 预览「找到并验收候选」→ `ext-reg preview`、run summary、`/livez`、seed 脚本。区分 URL 回跳和 Web App 请求预览 Registry 后的实际安装，保留 trusted controller 与候选镜像 revision 区别 |
| 运维可否用旧服务回退？历史恢复材料在哪里？ | README 仍称 Worker/D1 当前运行，生产 runbook 将两次迁移时间线、执行机路径和当前操作混排 | README → 生产 runbook → 工作流、同库不兼容维护窗口与 D1 首迁历史。现有生产 controller 对所有 deploy 都要求 web formation 为 0。可恢复快照与前滚判断在 runbook，历史事实可回读对应 revision，已核实的本机路径移到长期 checkout 忽略的 Agent 指南 |
| 如何从旧 Web Runtime 路径找兼容信息？ | `client-web-runtime.md` 重命名后旧入口消失 | 原路径和原标题锚点 → 当前 Web Runtime「名称迁移与交付」，保留旧不可变发行、别名与新包发布条件 |
| 跨仓联合 SDK 可以同 PR 准备版本吗？ | 只在本地开发尾部用 #58 的当时条件表述 | CONTRIBUTING → CI label 与可执行检查。可重复例外与仍有效约束留贡献入口；#58 的授权、候选版本及事实留历史 PR |

覆盖包括仓库 README、AGENTS、贡献入口、Toolkit 长描述、文档索引、六篇原本地设计、旧入口及全部三种部署文档，初始基线还核对了两个历史任务包，#94 已将它们从主线移除，可在 [旧提交的 tasks](https://github.com/InKCre/ext-reg/tree/2a03bbb05e02fb7e9841149aa5bcb88a12e94fe9/tasks) 查询。机制说明、发布片段及四个 changelog 一并核对。生成日志和已有发行说明按历史原样保留。固定 Hub 及组织治理只核入口、版本和事实归属。

## 本轮核验

正式 Toolkit wheel 已在干净的 Python 虚拟环境中按 Toolkit README 的命令安装。`inkcre-ext --help`、`docs show --help`、`preview build --help` 通过，文档示例的 `docs pack` 产出合法 v2 JSON 和包含 `index.html` 的 ZIP。候选未上传。在 #94 合并前后复查 Git 管理的 Markdown。全部仓库内目标与锚点有效；保留了旧 Web Runtime 路径及标题锚点和生产手册的全部原锚点。另核对发布门禁、格式及改动范围。

本轮文档检查未创建生产或预览资源，未重跑完整 PostgreSQL 与浏览器安装验收。预览路径由 CI 定义、seed fixture 和可执行版本检查追踪。11 月 30 日公开 Registry 的根路径和文档引用的发行列表返回 503。生产工作流仍指向该域名，六个发行列表 URL 都匹配应用已有 GET 路由。历史 GitHub Deployment 成功仅证明其当时的交付检查；当前故障原因尚不明确。
