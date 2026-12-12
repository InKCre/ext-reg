# 静态文档发布协议

作者为一个精确发行选择全局或本渠道文档。历史统一发行的归属不得从后来的分发反推。

## 构建与准入

为每个页面生成实际文件。按快照根目录组织资源，站点不能依赖服务器重写。若构建需要绝对地址，先用 `inkcre-ext docs address` 选取 origin，在打包时沿用该快照 ID。地址在发布时才生效。

[打包与服务端共用的检查](../../toolkit/src/inkcre_extension_toolkit/documentation.py)定义路径、类型与容量限制。请求总量还包括 multipart 边界和元数据，须预留空间并提供请求长度。收紧限制前需评估现有站点。[路由与发布验收](../../scripts/check_documentation.py)覆盖目录、短路径、缺页、并发替换及撤回。

## 用 Toolkit 发布

按 [Toolkit 说明](../../toolkit/README.md)安装 CLI、选择目标和提供凭据。用 `inkcre-ext docs` 下各命令的 `--help` 核对参数。[安装后实测的打包示例](../../scripts/check_packages.py)见 `check_native_toolkit_cli`。

1. 首次发布用 `pack` 保存候选到新目录。修订前用 `show` 核对当前内容，将对应范围的完整带引号 ETag 交给 `pack --if-match`。每次修订另用新快照。准备中的发行用 `show --private` 检查。
2. 用 `publish` 提交保存的候选。若结果未知，保留整个目录，原样重试。遇到冲突先检查当前内容，再决定是否制作新修订。不要自动换用别人的 ETag。
3. 回执证明这次提交曾完成。判断当前页面请重新用 `show` 查询，历史快照的可读性还受所属发行状态约束。

## 直接使用 HTTP

[JSON Schema](../../contracts/documentation.schema.json)和 [OpenAPI](../../contracts/openapi.json)定义请求与响应。跨语言实现须按共享打包程序计算文件清单摘要，不能用压缩包摘要替代。写入前提放在候选数据中。
