# ![InKCre Extension Developer Toolkit](.github/banner.svg)

[English](README.md) · **简体中文**　 [![GitHub Actions](https://github.com/InKCre/ext-reg/actions/workflows/ci.yml/badge.svg)](https://github.com/InKCre/ext-reg/actions/workflows/ci.yml)

**为 [InKCre](https://github.com/InKCre) 开发扩展。** 你可以把阅读器里的批注接入个人知识库，也可以为已有资料开发新的查看方式。

[开发工具](toolkit/README.md) · [Python 运行时](runtimes/core-py) · [Web 运行时](runtimes/web) · [参与开发](CONTRIBUTING.md)

## 接入一个新来源

先看 [Python 采集扩展](https://github.com/InKCre/impl-py/tree/main/extensions)怎样取得资料，再看 [Web 扩展](https://github.com/InKCre/impl-ts/tree/main/extensions)怎样向用户展示。已有资料也可以直接成为新应用的输入。

官方公开 Registry 已停用。安装扩展前，请核对[发布者与分发](https://github.com/InKCre/docs/blob/main/20-product-tdd/extension-release-and-installation.md#发布者与分发)，从可信发布者处取得制品。使用旧版工具前请核对目标和版本，历史接口见[发行及兼容说明](docs/30-unit-tdd/registry-control-plane.md)和 [OpenAPI](contracts/openapi.json)。

## 开发与运维

- [贡献指南](CONTRIBUTING.md)提供冻结依赖安装、检查及 PR 流程。[本地开发](docs/40-deployment/local-development.md)提供 CPython 服务启动、PostgreSQL 迁移、隔离验收数据库以及 [Python 服务](https://github.com/InKCre/impl-py)与浏览器的跨仓联调。
- 旧服务的交付和恢复资料见[生产 Registry](docs/40-deployment/production-registry.md)与[旧 PR 预览](docs/40-deployment/pull-request-previews.md)。
- [文档索引](docs/index.md)涵盖源码、内部设计和共享协议。开发 Agent 从 [AGENTS.md](AGENTS.md)开始。
