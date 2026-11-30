# InKCre Extension Registry

InKCre 扩展 Registry 提供公开目录，管理扩展身份、发布权限与原生发行。Python wheel 与 Module Federation Remote 分别发布，Registry 负责交付各自的产物。info-base 保存部署扩展身份与各 Peer 的精确分发选择、启用意图。实际运行由宿主报告。生产部署使用 Heroku 上的 CPython、Neon PostgreSQL 和私有 R2。

## 使用 Registry

- **查找和安装扩展**。在 Web App 的扩展页选择 Browse Registry，也可直接打开[公开 Registry](https://registry.inkcre.dev)。在详情页选择分发和版本，再返回 Web App 确认安装。见[回跳与旧链接兼容](docs/30-unit-tdd/registry-web.md#public-discovery)。
- **发布扩展或文档**。从 [Toolkit 安装及发布入口](toolkit/README.md)选择 Python wheel、Module Federation 或静态扩展文档。Registry 发布须持有对应 namespace 的发布凭据。
- **接入 Registry**。Python 消费者使用 Simple Repository API，浏览器使用原生 Module Federation manifest。查阅[发行及历史兼容](docs/30-unit-tdd/registry-control-plane.md)和生成的 [OpenAPI](contracts/openapi.json)。

## 开发与运维

- [贡献指南](CONTRIBUTING.md)提供冻结依赖安装、检查及 PR 流程。[本地开发](docs/40-deployment/local-development.md)提供 CPython 服务启动、PostgreSQL 迁移、隔离验收数据库以及 Python Peer 和浏览器的跨仓联调。
- [PR 预览](docs/40-deployment/pull-request-previews.md)说明如何确认候选 revision 和使用预置的 RSS wheel 验收。正式服务的交付及故障恢复见[生产 Registry](docs/40-deployment/production-registry.md)。
- [文档索引](docs/index.md)涵盖源码、内部设计和共享协议。开发 Agent 从 [AGENTS.md](AGENTS.md)开始。
