# Documentation

## 按问题查找

| 读者 | 从这里开始 |
| --- | --- |
| 用户想查找扩展、确认原生分发和版本 | [目录与 Web App 回跳](30-unit-tdd/registry-web.md#public-discovery)说明精确版本、返回地址和旧参数兼容 |
| 作者想发布 wheel、Remote 或静态文档 | [Toolkit 发布入口](../toolkit/README.md)提供正式 wheel、各分发流程、文档保存与重试 |
| 宿主或 API 消费者需要精确发行、旧读入口或 HTTP 模型 | [当前 Registry 协议与历史迁移](30-unit-tdd/registry-control-plane.md)、[生成的 OpenAPI](../contracts/openapi.json) |
| 维护者要开始开发、运行检查或评审 PR | [贡献指南](../CONTRIBUTING.md)、[本地开发与隔离验收](40-deployment/local-development.md)、[Python Peer 联调](40-deployment/local-development.md#从-registry-工作树联调-python-peer)、[Web 联调](40-deployment/local-development.md#从-registry-工作树联调-web-的-module-federation) |
| 操作员要查阅旧 Registry 的交付、迁移或恢复资料 | [生产 Registry](40-deployment/production-registry.md)、[旧 PR 预览](40-deployment/pull-request-previews.md) |
| 维护者要查内部架构和不同宿主行为 | [内部设计](30-unit-tdd/README.md)、[部署说明](40-deployment/README.md) |

跨仓规则归 InKCre Hub。查[发行与安装合同](_shared/20-product-tdd/extension-release-and-installation.md)、[扩展文档托管合同](_shared/20-product-tdd/extension-documentation-hosting.md)或 [共享文档初始化与修改入口](../CONTRIBUTING.md#共享文档)。可执行事实以源码、schema、配置和 CI 为准。

<!-- svc:begin navigation sha256=55c5c21e0087021bc7f81047e2ffe91f889b81829473655d86d78fbe2029d4f2 -->
## SVC CLI

Use `svc --help` and the installed SVC Skills for framework guidance. Project documentation outside this marked block remains Consumer-owned.
<!-- svc:end navigation -->
