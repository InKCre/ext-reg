# 旧 Registry PR 预览

旧 Registry 的托管 PR 预览已停用，关闭 PR 时也不会再触发云端资源清理。开发和评审使用[本地开发与隔离验收](local-development.md)。

旧资源按 PR 编号命名。Heroku app 和 R2 私有桶使用 `inkcre-ext-reg-pr-<number>`，Neon 分支使用 `preview/ext-reg/pr-<number>`。

如发现遗留资源，由获授权的操作员确认已关闭 PR 的来源和目标均为本仓库，目标分支为 `main`。核对三个提供方中的精确资源后，将 `PULL_NUMBER` 设为已核对的 PR 编号，从本仓库工作树运行以下命令。

```bash
pdm run python scripts/registry_preview.py retire --pull-number "$PULL_NUMBER"
```

清理入口需要安装 Heroku CLI，并通过环境提供 `HEROKU_API_KEY`、`NEON_API_KEY`、`NEON_PROJECT_ID`、`CLOUDFLARE_ACCOUNT_ID` 和 `CLOUDFLARE_PREVIEW_API_TOKEN`。旧桶的对象凭据从对应 app 配置读取。

[历史交付与清理手册](https://github.com/InKCre/ext-reg/blob/9f2840521a2f67f296f80e3198761f5430676c11/docs/40-deployment/pull-request-previews.md)记录了镜像来源校验、隔离资源和预置发行的设计。恢复托管预览前需要恢复配套的资源清理机制。
