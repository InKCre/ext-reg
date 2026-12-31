# InKCre 扩展工具

[English](README.md) · **简体中文**

**打包并发布扩展，让 InKCre 能收录新的来源。**

[InKCre](https://github.com/InKCre) 是一个自己部署的资料库，用来搜索存过的文章、邮件、书签和笔记。如果它还不支持你在用的服务，可以自己写一个扩展。这个仓库提供准备发布用的命令行工具 `inkcre-ext`。

1. 了解怎样[编写来源扩展](https://inkcre.dev/developer/ecosystem/source-extension)。
2. 参考一个现成的扩展，比如 [RSS](https://github.com/InKCre/impl-py/tree/main/extensions/rss)。
3. 用[扩展工具包](toolkit/README.md)打包。

**想找扩展来安装？** 不在这里。InKCre 的公共扩展仓库已经关闭，扩展现在由作者在各自的仓库里发布。安装方法见[扩展指南](https://inkcre.dev/guide/extensions)。

## 其他内容

旧扩展仓库的代码仍然保留，供还依赖其格式的人查阅：[发布历史与兼容](docs/30-unit-tdd/registry-control-plane.md)、[OpenAPI](contracts/openapi.json)、[本地开发](docs/40-deployment/local-development.md)。

[文档](docs/index.md) · [参与贡献](CONTRIBUTING.md) · [AGPL-3.0](LICENSE)
