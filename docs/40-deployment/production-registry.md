# 生产 Registry 与 PostgreSQL 切换

官方公开服务于 2026 年 12 月 2 日停用，Heroku production dyno 已缩为零，生产和 PR 预览部署工作流已停用。下文记录旧服务的拓扑与恢复流程。新扩展从[发布者仓库](https://github.com/InKCre/docs/blob/main/20-product-tdd/extension-release-and-installation.md#从发布者仓库发现和安装)交付。

公开 Registry 的 Web、API、静态资源和原生分发由同一 CPython / FastAPI 容器提供，元数据写入 Registry 专用 Neon PostgreSQL，产物写入私有 R2。确认部署版本时查询 [`/livez`](https://registry.inkcre.dev/livez)，并核对当前交付记录。代码合入和包发布各有独立流程。

[生产工作流](../../.github/workflows/production.yml)仅接受精确 current-main SHA。`verify` 执行仓库检查、用 production 环境凭据只读查询已配置的 Heroku app 并确认 container stack，再构建镜像。此操作不要求停止 web。应先完成预检，再安排停机，避免在维护窗口内才发现凭据过期或 app 不可访问。`deploy` 在受保护环境中重新核验 main 后，才检查旧 web formation 与进程是否均已停止，再迁移数据库、配置独立的运行凭据、发布同一镜像并验证公开 origin。即使本次没有不兼容迁移，当前 controller 也要求 web formation 为 0。D1 数据导入、路由切换和旧资源删除需要运营方另行安排。

生产配置的变量与密钥名称见[生产工作流](../../.github/workflows/production.yml)。迁移连接使用 `registry_owner`，只交给迁移容器和可信交付控制器。运行服务仅获得同库的普通 `registry_app` 连接与单桶 S3 对象凭据。Registry 使用独立数据库和发布生命周期。运维凭据与域名、TLS 和缓存边界见下文。

Heroku 交付设置 `FORWARDED_ALLOW_IPS=*`，由平台入口传递外部请求协议。审阅 smoke 结果时，确认 `/simple` 补斜杠仍跳转到该 origin 的 HTTPS `/simple/`。Publisher 凭据仍决定 namespace 授权。

## 当前 PostgreSQL 原生发行切换

同库 schema 切换若使旧镜像无法解释新关联，需要停止旧进程。原生发行 v2 的 `0005` / `0006` 是已执行的例子，保留历史文件、R2 key、URL 和文档回执。下列步骤适用于这一类切换。发布日志、生产验收和迁移记录见[原生发行 v2 历史记录](https://github.com/InKCre/ext-reg/blob/7e47baa5d67a96af3ebe403f711374931ba5c5b8/docs/40-deployment/production-registry.md#当前-postgresql-原生发行切换)。

1. 固定已验证的 current-main SHA，先运行 `operation=verify`。保存当前镜像 revision、数据库迁移位置、数据库可恢复快照及历史下载和文档身份摘要。
2. 暂停所有 publisher 并等待在途请求结束。由获准的操作员将既有 app 的 web formation 缩至 0，等待旧 web dyno 停止；维护窗口内不允许其他操作员或自动化重新扩容。Heroku maintenance 页面或 Eco 休眠不能替代停止进程。
3. 对同一 SHA 运行 `operation=deploy`。控制器在任何数据库、配置和发布变更之前读取 [Heroku Formation Info 和 Dyno List](https://devcenter.heroku.com/articles/platform-api-reference)。它要求 web quantity 为 0，且完整 dyno 列表中的 web 状态仅为 down/crashed；idle、starting、up、未知状态及不完整列表均拒绝。不自动停机，也不自动回滚。
4. 控制器依次迁移、配置 runtime 登录和 app、推送目标镜像、发布镜像、恢复 `web=1:eco`，最后验证 exact `/livez`。再检查 v1 历史只读、旧写 410、v2 坐标、原 wheel/MF 字节与文档 receipt，确认后恢复已采用 v2 的 publisher。恢复 publisher 不包含新 Extension 正式发行授权。

日志以 app、目标 revision 和 phase 标识失败位置，并立即 flush，使非交互 runner 在 provider 操作完成前也能看到当前阶段。migration 或 release 失败时控制器不执行 scale-up，保持旧进程停止；调查迁移记录及实际 release 后，以兼容当前 schema 的镜像向前恢复。smoke 失败发生在新镜像已启动之后，不能当作部署未发生；保持 publisher 暂停，核验实际 revision 和服务状态后修复。迁移后直接启动旧镜像不是安全回滚。恢复旧数据库快照需要单独确认维护期间的写入及恢复范围，不能把 schema 不兼容视为自动回滚依据。

## 生产资源与 TLS

Registry 使用 Heroku app `inkcre-ext-reg-production`，其默认 origin 为 `https://inkcre-ext-reg-production-a6bbc8ada2d2.herokuapp.com`；web formation 为一个 Eco dyno。Neon 项目为 `wandering-base-13707928`，数据库 `registry` 位于根分支 `br-muddy-term-aw4iive7`。R2 使用原有私有桶 `inkcre-extension-registry-production-v2`。PR 分支从固定空 `preview-base` 创建，生产导入不改变这个基础分支。

Cloudflare zone `inkcre.dev` 中的 `registry.inkcre.dev` 使用代理 CNAME，目标为 Heroku 为该域名分配的 `classical-mapusaurus-sbqqxbde9bay1zrkw4vh1zhp.herokudns.com`。这个 hostname 的 Configuration Rule 设置 `ssl=strict`，Single Redirect Rule 将 HTTP 以 308 转向 HTTPS，并保留路径和查询参数；不修改其他 hostname 的 TLS 配置。文档内容使用 DNS-only CNAME `*.inkcre.dev`，指向 Heroku 分配的 `thawing-opossum-dgyx69y8psreeea1hcg8r0k0.herokudns.com`。精确的 `app`、`design`、`registry` 等记录优先于 wildcard；新增子域不得依赖 wildcard 的 Registry 421 响应作为正式路由。

Registry 的 Cache Rule 对此 hostname 设置 `cache=true`、`edge_ttl.mode=bypass_by_default`、`browser_ttl.mode=respect_origin`、`origin_cache_control=true` 与 `respect_strong_etags=true`。页面和 API 的 `no-store` 禁止缓存；文件的 `public, no-cache` 要求边缘和浏览器每次回源重验证，不覆盖为固定 TTL。这样 release 的可读状态仍由应用在每次请求中检查，ETag 匹配时返回 304，边缘复用已经验证的字节。Cloudflare 默认 Browser Cache TTL 会把部分静态后缀改成四小时缓存，不能沿用这个默认值。切换后按 hostname 清除 Registry 缓存，不清除整个 zone。

Heroku ACM 已为 `registry.inkcre.dev` 与 `*.inkcre.dev` 分别签发公开受信任证书。内容 wildcard 必须保持 DNS only，才能让 Heroku 验证并续期；若改为 Cloudflare proxy，必须先提供另一条可验证且由浏览器信任的完整 TLS 路径，不能让旧的 Cloudflare Origin CA 证书直接面向客户端。`registry.inkcre.dev` 仍可保持代理，因为其 Heroku origin 也有 ACM 证书。域名增删后运行 `heroku certs:auto --wait`，并分别验证合法但不存在的 snapshot Host 返回 404、非模板 Host 返回 421。参见 [Heroku ACM](https://devcenter.heroku.com/articles/automated-certificate-management) 与 [Heroku SSL](https://devcenter.heroku.com/articles/ssl)。

## 首次切换

以下为 2026-09-13 从旧 D1 首次导入的历史流程，供恢复和离线演练参考。同库的不兼容 PostgreSQL 迁移应走上面的维护窗口。

1. 明确来源 D1、目标 PostgreSQL、R2 桶、Heroku app、公开路由和获准变更窗口。先验证空库迁移、快照导入及整个发布流程；保存旧 Worker 版本与现有路由配置。
2. 暂停旧入口的发布写入并等待在途请求结束。本次使用 hostname 级临时 WAF 规则，拒绝 `registry.inkcre.dev` 的非 GET / HEAD / OPTIONS 请求，并实测规则生效；旧 Worker 的 workers.dev 和版本预览入口均关闭。停止 Web、Toolkit、CI publisher 等所有写入来源；只读分发可以继续。不要在旧入口仍接收写入时进行最终导入，也不要引入临时双写。
3. 使用 `pnpm dlx wrangler@4.120.0 d1 export <database> --remote --output <private-snapshot.sql>` 保存最终快照。来源 ID 显式传入，不从已删除的 Worker 配置猜测。限制快照文件权限；它包含凭据哈希和私有元数据。用 SQLite 将这份受信任导出转换成临时 SQLite 文件，执行完整性与外键检查。原始 token 从不进入快照。
4. 对空目标执行[历史 D1 导入回放](#历史-d1-导入回放)。导入器拒绝非空目标，在同一事务中转换内部 ID 并核验每张表全部逻辑字段的规范化内容摘要；任何失败回滚全部导入。旧时间戳、空值、JSON、凭据哈希、release 状态及 R2 key 都参与比较。
5. 保存回放中 `--verify-only` 生成的行数和摘要报告；抽查既有 wheel、Core Metadata、MF manifest / assets 的实际 R2 内容与公开身份。导入不移动、重写或公开 R2 对象。旧 `migrations/` 是来源 schema 历史，包内 Tortoise 迁移是新库 schema 历史。
6. 启动已验证镜像，先通过 app origin 验证只读目录、详情、私有认证和原生协议。预先完成 Heroku 域名及回源证书配置并校验证书与主机名，再移除 Worker Custom Domain、创建上述代理 CNAME。按 hostname 清除旧缓存，等待路由收敛，并验证缓存、ETag、GET / HEAD、Simple 内容协商及下载。再次导出旧 D1，确认隔离后摘要仍与导入来源相等，随后移除临时 WAF 写入暂停规则，恢复新服务的发布能力。
7. 保存最终来源快照、导入摘要、镜像 revision、数据库迁移位置及路由验收。旧 D1 / Worker 的删除须在约定保留窗口后另行执行，不能以 PR 合并代替资源删除授权。

## 历史 D1 导入回放

从 [`2a03bbb05e02fb7e9841149aa5bcb88a12e94fe9`](https://github.com/InKCre/ext-reg/tree/2a03bbb05e02fb7e9841149aa5bcb88a12e94fe9) 单独检出历史 Registry。该提交保存 D1 来源 schema、导入器、验收和配套 PostgreSQL 迁移。使用 Python 3.13、`pdm==2.28.0`、`hishel==1.4.0` 和 `unearth==0.18.3` 安装该版本的锁定依赖。

将可信的历史快照转换为 SQLite 文件，先运行 `PRAGMA integrity_check` 和 `PRAGMA foreign_key_check`。通过 `MIGRATION_DATABASE_URL` 指定专用空 PostgreSQL 目标的 owner 连接。演练使用独立实例，因为迁移会创建实例级角色 `registry_app`。从历史 checkout 依次执行：

```bash
pdm install --frozen-lockfile
pdm run tortoise -c inkcre_extension_registry.migration_config.TORTOISE_ORM upgrade
pdm run python -m inkcre_extension_registry.import_d1 /path/to/snapshot.sqlite
pdm run python -m inkcre_extension_registry.import_d1 /path/to/snapshot.sqlite --verify-only
```

两次命令的逐表行数和摘要应一致。先导入并核验固定版本的 schema，再按目标服务版本向前迁移。演练可在独立的一次性 PostgreSQL 实例运行历史 checkout 的 `pdm run python scripts/check_registry.py`，以 `REGISTRY_TEST_DATABASE_URL` 指定空库。该检查自建合成 D1 快照和本地 Moto S3。

## 故障恢复

切流前任何失败都维持旧入口的写入暂停，调查目标库和对象状态后重试；如果取消切换，可恢复旧入口写入。导入器不会清空已有目标，失败后只有在确认它是本次专属迁移目标时才能重建。

新库尚未接受写入时，可以恢复旧路由与旧 Worker。新库已经接受写入后，旧 D1 不再完整；此时先停止新写入并保全两侧数据，通过修复新服务或经核验的数据合并恢复。直接回退旧 Worker 不能声称无损恢复。

PostgreSQL 事务不覆盖 R2。中断上传可能留下不可达 staging 对象；公开可见性仍由数据库关联和 release 状态决定。后续修复追加迁移，不回写已部署历史，也不使用 `--fake` 掩盖 schema 与迁移记录不一致。

MF snapshot 上传和发布前的对象检查在进程内共享四个并发额度，每个请求最多运行四个对象 worker。它们复用现有 boto3 客户端；十条连接的保留池容量本身不限制并发。上传仍逐对象先 HEAD、缺失时 PUT，全部完成后才在 release 行锁事务内提交 association；发布仍等待全部关联对象可用。失败或取消会等待已启动的对象调用结束，部分 staging 对象可以由相同 snapshot 重试复用，不会提前成为公开关联。

服务输出 `mf_upload` 的 `receive`、`validation`、`lookup`、`staging` 和 `commit` 阶段完成日志，以及 `mf_publish phase=objects` 的检查日志。`duration_ms` 是该阶段墙钟耗时，`commit` 包含事务后的 descriptor 查询；日志以 extension/version 关联请求，不记录凭据或文件内容。排查 H12 时将这些日志与 Heroku request 日志对应，区分接收和 ZIP 校验、R2 往返、数据库提交；未完成阶段不会输出完成耗时。相同 release 的并行重试应结合请求时间判断，不能把相同身份的相邻日志当作同一个请求。

[Heroku H12](https://devcenter.heroku.com/articles/request-timeout) 表示路由器在 30 秒内没有收到响应，应用仍可能完成当前请求。上传得到 503 或连接超时不能证明提交失败。恢复时保留原 ZIP、prepare descriptor、source revision 和 build identity；重新查询发行状态，对相同候选幂等重试并在公开后核验全部字节。MF-only Release 在 `preparing` 时公共读取仍是 404，须通过已认证的 Publisher 状态检查或继续同一发行的 publish；对象尚未就绪的 409 可以有限等待，鉴权、内容冲突、yanked 或 blocked 不应作为临时错误重试。有限并发减少逐文件往返累积，不保证上游故障或大 snapshot 一定在路由超时内完成。

## 本次迁移的恢复坐标

2026-09-13 的旧 Worker / D1 标识和导入来源见[当时的交付记录](https://github.com/InKCre/ext-reg/blob/7e47baa5d67a96af3ebe403f711374931ba5c5b8/docs/40-deployment/production-registry.md#本次迁移的恢复坐标)。2026-10-13 的原生发行 v2 回放证据见该记录的切换段。旧资源不再承接公开流量。生产 PostgreSQL 有新写入后，旧来源不再是实时副本。删除旧资源前需确认保留窗口与授权。

恢复前由获准操作员定位受控备份，确认快照、来源 revision、schema 位置和对象摘要。备份及演练资料可能包含凭据哈希、私有元数据或 TLS 私钥，访问权限由运维控制。生产运行凭据由 GitHub production environment 和 Heroku app 持有。
