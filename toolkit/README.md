# InKCre Extension Developer Toolkit

`inkcre-extension-toolkit` 为扩展开发者和交付流程提供 `inkcre-ext`。从 [Toolkit 正式发行](https://github.com/InKCre/ext-reg/releases?q=toolkit-v&expanded=true)选择与目标 Registry 兼容的 wheel。下例使用支持 Registry v2 原生发行的正式版本：

```bash
python -m pip install 'inkcre-extension-toolkit[cli] @ https://github.com/InKCre/ext-reg/releases/download/toolkit-v0.5.0/inkcre_extension_toolkit-0.5.0-py3-none-any.whl'
inkcre-ext --help
```

- **发布 Python wheel**。构建 wheel 后，用 `inkcre-ext python wheel finalize` 写入安装元数据。用 `inkcre-ext prepare-release --distribution python` 准备发行，经 Registry 的原生 Python 上传入口交付，再用 `inkcre-ext publish-release --distribution python` 发布精确版本。参照 [Python 扩展完整发布示例](https://github.com/InKCre/docs/blob/main/website/content/en/developer/ecosystem/source-extension.md#deliver-your-integration)和 [OpenAPI](https://github.com/InKCre/ext-reg/blob/main/contracts/openapi.json)。
- **发布 Module Federation Remote**。在目标 Registry 的 Publisher 页面准备、上传 ZIP 并确认发布，也可分别使用 `prepare-release --distribution module_federation`、`upload-module-federation` 和 `publish-release --distribution module_federation`。ZIP 根目录放 `mf-manifest.json`。见 [Publisher workspace](https://github.com/InKCre/ext-reg/blob/main/docs/30-unit-tdd/registry-web.md#publisher-workspace)。
- **发布或修订静态文档**。使用 `inkcre-ext docs` 保存完整候选、提交和查询回执。候选保留精确分发坐标及替换前提，超时后可原样重试。见[静态文档发布协议](https://github.com/InKCre/ext-reg/blob/main/docs/30-unit-tdd/documentation-admission.md#用-toolkit-发布)。
- **为跨仓验收构建静态 Registry**。`inkcre-ext preview build` 从显式 inventory 读取候选 wheel 和 Module Federation 快照，仅生成所提供的发行。该 facade 与每个 Registry PR 的独立服务预览是不同的入口。查看 [inventory schema](https://github.com/InKCre/ext-reg/blob/main/contracts/preview-inventory.schema.json)或运行 `inkcre-ext preview build --help`。

Registry 写入使用获准的 namespace 凭据。CLI 可以从 `INKCRE_EXTENSION_REGISTRY_TOKEN` 读取凭据，用 `--registry-url` 或 `INKCRE_EXTENSION_REGISTRY_URL` 指定目标。精确参数见各子命令的 `--help`。
