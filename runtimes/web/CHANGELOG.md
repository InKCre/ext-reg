# @inkcre/extension-runtime-web

## 0.5.1

### Patch Changes

- 5a80fbf: 并行恢复不同扩展，避免慢扩展拖延其他扩展启动。已选定 Web 分发的扩展减少一次用于旧选择迁移的重复读取。

## 0.5.0

### Minor Changes

- 9b5b6fd: 浏览器扩展宿主支持从已选仓库解析精确发行，并在安装、换版和冷启动恢复时使用该来源。
  支持通过 manifest 或注册全局容器的独立脚本加载 Module Federation 发行。

### Patch Changes

- 2a03bbb: 将浏览器 Extension Runtime 更名为 `@inkcre/extension-runtime-web`，目录、构建及独立发布产物使用 Web App 命名；公开运行时 API 和已发布旧名称产物保持兼容。

  同时将 Runtime 的直接 Zod 依赖升级到 4.6.6，修复超大集合验证导致内存耗尽的问题（GHSA-mrhx-c7xc-m3w5）。

## 0.4.2

### Patch Changes

- 4abbf0c: Peer 管理协议接受宿主声明的分发标识，移除 Python／Module Federation 白名单；Registry 产物校验仍由实际支持的安装器承担。

## 0.4.1

### Patch Changes

- f37c555: 使用正式预构建 Core SDK 0.4 产物进行开发与构建，删除跨仓源码检出和临时 SDK 构建步骤。

## 0.4.0

### Minor Changes

- 采用 Registry v2 原生发行与 Peer 精确参与模型。安装、启用及运行状态改为所选 Peer 的事实，管理能力升级到 v2；需要 @inkcre/core 0.4，旧全局版本 API 不再准入。

## 0.3.0

### Minor Changes

- 04edb93: 支持浏览 Registry Extension catalog，并将部署级安装与 Web Host 执行兼容性校验分离。静态 preview Registry 同步输出 Extension 列表与详情契约。

## 0.2.0

### Minor Changes

- 8ed374d: 新增精确 Peer 的 Extension 管理入口和独立的精确发行文档查询，使用真实 Core 0.3 SDK 合同。

## 0.1.0

### Minor Changes

- f3bfb6b: Establish the client-web Extension Host Runtime as an independent package.
