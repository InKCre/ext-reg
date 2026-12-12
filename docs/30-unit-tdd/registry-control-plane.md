# Registry Control Plane

## Authority Boundary

同一 Extension 的各分发独立定版、发布，已发布内容不可变。Registry 保留名称、昵称、发布者权限、来源与生命周期，不拥有部署安装、Peer 启用或运行事实，也不解析插件业务数据兼容性。

旧的统一发行保留历史读取路径，禁止根据后来补齐的文件改变历史关联。关联中有被封禁的发行时，不能通过旧入口绕过。各分发的直接读取只检查自己的发布状态。

部署共享配置、业务状态与安装／启用选择的边界见 [Hub 发行与安装合同](../_shared/20-product-tdd/extension-release-and-installation.md#部署共享状态与-peer-参与)。判断其他扩展来源是否可用时，应查看目标宿主版本及其已经交付的来源接入能力。

## Native Admission and Reads

[发布接口](../../contracts/openapi.json)和[原生发行验收](../../scripts/check_registry.py)定义可提交的文件与读取投影。Registry 只为当前托管位置重写 MF 的公开路径；扩展本身的兼容性由宿主判断。

## Extension Documentation

每次文档发布产生独立快照和来源，旧快照的归属不能从新分发反推。管理入口与内容站隔离，撤销读取权限后历史快照同样不可访问。作者端限制与恢复步骤见[静态文档发布协议](documentation-admission.md)。

[并发与重放验收](../../scripts/check_documentation.py)区分发布回执与当前指针。超时后保留原候选，禁止自动采纳更新的 ETag。重试返回历史成功只证明提交曾经完成，不能证明当前内容仍可访问。

## Persistence and Security

对象上传和校验期间不持有数据库事务锁。中断后未被关联的对象不能作为发布证据。封禁须覆盖缓存重验证，但无法收回已下载副本。

交付在启动新版前执行[追加迁移](../../src/inkcre_extension_registry/migrations/)。运行角色只取得已明确授权的业务表权限，新增表需要单独授权。旧 D1 恢复使用[历史导入验收](../../scripts/check_d1_import.py)。

发布凭据限于受权的名称空间。预览服务只获得所属数据库分支和存储桶的凭据，云平台控制凭据只属于可信交付控制器。

Registry 验证文件结构与完整性，不证明发布者可信。Python 扩展在受信任 Core 进程中运行，Module Federation Remote 获得宿主页面权限，[Rust 可执行扩展](rust-extension-sdk.md)在宿主授予的本机权限下运行。Host 继续拥有兼容性判断和运行时协商。

## 原生发行完整性与迁移

检查期间新增文件会使发布失效，发布者可按当前集合重试。历史迁移保留原有关联和读取入口，见[非空旧库回放与 HTTP 验收](../../scripts/check_registry.py)。迁移后不得回退到只能解释统一发行的版本。
