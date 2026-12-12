# Web Extension Runtime

Host SDK `@inkcre/core` 拥有部署持久化模型、Peer 发现、传输和错误分类；Runtime 拥有 Extension 生命周期编排、管理命令和精确发行读取的入口。应用决定操作当前浏览器 Runtime、在线远端 Host，还是只改变部署中的 desired state。

发现能力不保证目标在线或请求已执行。管理命令由调用方选择精确 Peer，保留原传输失败分类。发布说明使用已选来源，文档外链的呈现与浏览器隔离由 UI 负责。

共享的是扩展身份，每个 Peer 单独选择来源、版本和启用意图。启用意图需要在加载失败后保留。其他 Peer 也能更改这份选择，恢复过程中已过期的模块要释放。仓库来源要求 Host SDK 与数据库共同支持 `source_repository`。未知分发的历史选择只按原版本解析。

[宿主边界验收](../../runtimes/web/check-boundaries.mjs)覆盖切换来源、在途禁用、跨 Peer 变更、恢复和关闭。另见[管理协议](../../runtimes/web/src/peer-management.ts)和[公开依赖](../../runtimes/web/package.json)。

## 名称迁移与交付

已发布的 `@inkcre/extension-runtime-client-web` 包、`runtime-client-web-v0.4.2`
标签与对应 TGZ 保持不可变。新名称包发布前，消费者可把新的 dependency/import key
指向该精确旧 TGZ，锁定其完整性；这只是安装别名，不能描述为新包已经发布。新名称正式产物
可用后，消费者再替换依赖来源。旧 Host 和 Extension 继续消费已有产物，不要求同时升级。
Registry 的 `app_origin` 交接及旧参数兼容由 [Registry Web](registry-web.md) 拥有。
