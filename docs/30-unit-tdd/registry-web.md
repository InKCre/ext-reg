# Registry Web

公开发现无需 JavaScript。搜索无结果和目录为空时，用户应能选择不同的恢复路径。发布操作与发行浏览共用服务端权限边界。

## Public discovery

[目录与版本选择验收](../../scripts/check_registry.py)覆盖公开发行与回跳参数。版本选择不表示已经安装，最终操作由目标 App 重新读取发行并请用户确认。

混合部署时，旧书签的 `client_origin` 和新参数 `app_origin` 可同时指向同一来源。交接只传递目标和发行选择，不携带凭据或 Peer 身份。

## Publisher workspace

发布凭据只在当前页面内存中使用。即使脚本未能加载，也不能经原生表单、地址或日志传出凭据。上传与发布需要分别决定。超时后先核对已有结果，区分写入失败和成功后的刷新失败。私有列表受并发发布影响，已上传标志以服务端接纳为准。

## Design ownership

设计令牌归 [UI](https://github.com/InKCre/ui)，页面组合归 [Registry](../../web/registry.scss)。预编译样式让 Python 包可独立部署，[样式检查](../../scripts/check-web-styles.mjs)核对生成结果。静态目录和发布控件避免营销内容，不呈现未经 Registry 核实的信任或流行度结论。
