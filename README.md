# InKCre Extension Registry

官方公开 Registry 已停用。发现、安装和发布新扩展从发布者的仓库开始，见 [Extension 分发契约](https://github.com/InKCre/docs/blob/main/20-product-tdd/extension-release-and-installation.md#从发布者仓库发现和安装)。

本仓保留 [Extension Developer Toolkit](toolkit/README.md)、宿主 Runtime 和旧 Registry 实现。旧 Python 与 Module Federation 发行接口见[发行及历史兼容](docs/30-unit-tdd/registry-control-plane.md)和 [OpenAPI](contracts/openapi.json)。

## 开发与运维

- [贡献指南](CONTRIBUTING.md)提供冻结依赖安装、检查及 PR 流程。[本地开发](docs/40-deployment/local-development.md)提供 CPython 服务启动、PostgreSQL 迁移、隔离验收数据库以及 Python Peer 和浏览器的跨仓联调。
- 旧服务的交付和恢复资料见[生产 Registry](docs/40-deployment/production-registry.md)与[旧 PR 预览](docs/40-deployment/pull-request-previews.md)。
- [文档索引](docs/index.md)涵盖源码、内部设计和共享协议。开发 Agent 从 [AGENTS.md](AGENTS.md)开始。
