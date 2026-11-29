# 本地开发

Registry 使用 Python 3.13、PDM 和 Node 22 / pnpm。Node 只用于现有设计样式、契约及独立 Web Runtime 包的构建；服务进程只运行 Python。

## 从 Registry 工作树联调 Python Peer

在 Registry 工作树安装锁定的开发依赖后运行：

```sh
pdm run registry:verify-peer ../impl-py
```

选择的 Python 工作树需要提供 `pdm run core:candidate`。两个工作树的已跟踪修改会进入构建，新文件需先暂存。
命令用当前 Registry 服务和 Toolkit 发布该 Python 工作树的 `inkcre/capture` wheel，
把当前 Registry 工作树的 Python Runtime wheel 装进候选 Peer，再访问真实 Registry 进行选择和启用。
成功输出包含 Registry 和 Core 实际使用的镜像及源码版本、两个 wheel 的 SHA-256，
以及 Peer 的重执行、能力开放和冷重启结果。

所有服务使用同一 Docker daemon 上的临时网络和数据库。S3 使用同网络的 Moto，无需端口转发或上线凭据。
结束时清理运行资源，构建出的镜像保留在 Docker daemon 供检查。

仅迭代 Registry 时，可以传入 `--core-receipt /path/to/receipt.json` 复用同一 daemon 上的 Core 镜像。
在 Python 工作树运行 `pdm run core:candidate > receipt.json` 取得该文件。

`--extension local_files` 可验证本地文件扩展的同一条生命周期。此场景覆盖 Registry 扩展名 `inkcre/local-files`、扩展类身份 `local-files` 和 Python 入口点 `local_files` 之间的映射。

候选均已推送时，可以在 Registry 分支手动运行 **Registry checks**，把 Python 候选的完整提交 SHA 填入 `core_revision`。此路径默认使用 Local Files，覆盖包含连字符的扩展名。

## 从 Registry 工作树联调 Web 的 Module Federation

在 TypeScript 工作树安装锁定依赖和 Chromium 后，从 Registry 工作树运行：

```sh
pdm run registry:verify-browser ../impl-ts ../impl-py
pdm run registry:verify-browser ../impl-ts --core-receipt /path/to/core-receipt.json
```

发布器把当前 TypeScript 工作树构建的 GitHub 扩展发布到临时 Registry。浏览器用 Registry 的真实发行 API、manifest 和模块完成启用，随后用候选 Core 中的数据验收扩展。临时 Registry 只开放 loopback，支持本地 Docker 和 SSH Docker context，退出后清理数据库、对象存储和端口转发。

在 **Registry checks** 同时填入 `core_revision` 和 `browser_revision`，可在 CI 指定确切的三个仓库版本。失败时查看日志和 `registry-browser-acceptance` 附件。

## 独立运行 Registry

```bash
python -m pip install -r requirements-pdm.txt
pdm install --frozen-lockfile
pnpm install --frozen-lockfile
```

配置 `DATABASE_URL`、`PUBLIC_ORIGIN`、`S3_ENDPOINT_URL`、`S3_BUCKET` 和标准 AWS 凭据 `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`。启用插件文档托管时，另设 `DOCUMENTATION_ORIGIN_TEMPLATE`，例如本地的 `http://{snapshot}.docs.localhost`；模板必须把 32 位快照标识放在第一个 DNS label，可带固定前后缀，使每份不可变快照拥有独立 origin。数据库必须是 PostgreSQL；远程连接默认验证 TLS，localhost 可以不启用 TLS。`PUBLIC_ORIGIN` 是 HTTPS origin，本地允许 localhost HTTP，不含路径。文档内容 origin 在生产必须使用 HTTPS；本地只允许 `.localhost`。文件配置是 dotenv 数据，不应当作 shell 脚本执行；应用从进程环境读取配置。

生产内容域可以与管理站使用同一可注册域。这样部署时，作者提供的 HTML/JS 可能接收或干扰父域 Cookie；不得在共享父域设置敏感 Cookie。需要浏览器级站点隔离时，应改用独立可注册域，例如 `registry.example.com` 与 `{snapshot}.exampleusercontent.net`。域名应采用 ASCII/Punycode 配置。

```bash
pnpm db:migrate
pdm run python -m inkcre_extension_registry
```

默认监听 8000，平台通过 `PORT` 指定端口。`/`、`/explore/<namespace>/<name>`、`/publish` 和全部 API 使用同一服务。新库显示真实空态；启动和迁移不会创建示例数据。运维可通过 `pdm run python -m inkcre_extension_registry.admin grant <namespace> --label <label>` 从标准输入登记随机 token，通过 `revoke` 按 namespace 和 label 撤销。不要把 token 写进命令行、日志或仓库。

修改模型后运行 `pnpm db:makemigrations`，审查生成的迁移。Tortoise 1.1 的 `CreateModel` 不会把 `Meta.constraints` 写入数据库，因此新表的 CHECK 约束须使用原生 `AddConstraint` 操作显式添加，参照初始迁移；真实 PostgreSQL 的非法数据验收用于防止约束仅存在于模型描述中。`pnpm db:migrate` 只向前执行；上线后只能追加迁移，修复通过后续迁移完成。交付必须以 `MIGRATION_DATABASE_URL` 指定 owner 连接，服务的 `DATABASE_URL` 使用普通 `registry_app`。本地单账号开发仍可省略迁移变量并复用 `DATABASE_URL`。权限迁移创建 NOLOGIN 角色；生产和预览控制器在迁移后通过 `scripts/registry_database.py` 设置独立密码并启用登录。服务不在请求或启动期间迁移。

`pnpm check:static` 检查源码、样式和生成契约，可以在准备数据库前运行。完整门禁和包发布 CI 复用此入口。绑定校验在临时目录运行生成器，`pnpm contracts:generate` 用于有意更新契约时写回工作树。

完整检查需要全新的、一次性的 PostgreSQL 实例：

```bash
REGISTRY_TEST_DATABASE_URL=postgres://registry:registry-check@localhost:5432/registry_check pnpm check
```

CI 创建 PostgreSQL 17 service。本地每次运行都使用新的独立 PostgreSQL 实例或 Neon 测试分支，数据库编码使用 UTF-8。授权迁移会创建实例级角色，因此共享实例里的空数据库也无法隔离这些检查。验收先只读检查公开 schema 和 `registry_app` 角色，然后用含历史发行和文档数据的夹具回放升级。事务、并发上传冲突、Simple 索引、目录回跳、文档生命周期和 HTTP 缓存行为经过真实 ORM、PostgreSQL 和本地 Moto S3。迁移使用 owner，业务验收使用 `registry_app`，并验证创建表、修改业务表、写迁移记录和创建角色均被拒绝。D1 导入验收使用临时 SQLite 快照，比较所有逻辑字段的内容摘要。运行后会保留迁移和角色，供 CI 随后的服务镜像验收使用。再次运行须重建实例。

`pnpm registry:check` 单独执行上述验收，仍需要同一个测试变量。CI 另外拒绝修改或删除已在 base 中存在的迁移，并构建完整服务镜像。测试数据不会写入共享预览。

Registry 通过不可变 Git commit 安装 `InKCre/ui` 的 `@inkcre/ui-web` 公共 Sass 包。修改 `web/registry.scss` 后运行 `pnpm web:build`；生成 CSS 提交到源码，并由 `pnpm web:check` 比对。模板、CSS 和 JavaScript 都随 Python wheel 打包。视觉验收覆盖空态、详情版本选择、Publisher、键盘操作、窄屏和明暗主题。

Toolkit、Core Runtime 与 Web Runtime 保持各自的版本和发布机制。`pnpm build` 构建这些独立产物；Registry 的容器部署不会发布它们，也不会引入单独的前端部署流程。 Web Runtime 的 Core SDK 开发依赖使用官方预构建 GitHub Release tgz，完整性记录在 pnpm 锁文件中；构建无需跨仓检出源码或运行 SDK 准备脚本。

`pnpm packages:check` 在构建后创建独立虚拟环境，安装候选 Registry、Toolkit 和 Python Runtime wheel，再执行 `pip check` 和服务 import。验收用安装后的 Toolkit CLI 生成文档和静态目录，Python Runtime 从该目录的本地 HTTP Simple 索引通过标准 pip 下载并安装精确发行。该检查需要包索引访问并随 `pnpm check` 运行。Registry 的文档 API 要求 Toolkit `>=0.5,<0.6`。Python 改动在所属 project 的 `.changes/` 记录 Towncrier fragment；Web Runtime 使用 `.changeset/`。合并普通改动后，Version PR 才准备版本与 changelog，正式产物只从准备完成的 `main` 发布。

本次独立原生发行与 Peer 参与模型需要先生成候选 SDK 版本才能跨仓验证：Registry 0.3、Toolkit 0.5、Python Runtime 0.2 由既有 `scripts/release.py prepare` 生成，Web Runtime 0.4 由 Changesets 生成，相关 intents 已消费，后续不能再次升版。PR 58 使用维护者授予的 `coordinated-sdk-version-preparation` label 声明同一 PR 内包含功能与机械版本准备。CI 监听 label 添加/移除并从 PR metadata 决定是否传递 `--allow-feature-version-preparation`；日志显示该用途。这个开关只解除行为文件分类限制，仍要求版本/changelog 一致、版本前进、对应 fragments 已消费及全部质量检查。无 label 默认保持原有严格规则。本地完整验收使用 `BASE_REVISION=<base SHA> RELEASE_CHECK_ARGS=--allow-feature-version-preparation pnpm check`。

该候选例外不改变 canonical package 发布触发器、production environment 或 protected-main 权威；Git exact package 与真实 pack 只用于此次有界资格验证。正式包与生产数据库仍按既有发布边界交付。
