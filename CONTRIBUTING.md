# Contributing

贡献者先安装冻结依赖，再按改动范围运行检查。Python 版本见 [`.python-version`](.python-version)，PDM 及兼容依赖见 [`requirements-pdm.txt`](requirements-pdm.txt)，Node 和 pnpm 版本见 [`package.json`](package.json)。Registry、Toolkit 与 Core Python Runtime 共用 PDM workspace。

核验要求遵循组织[验证与测试政策](https://github.com/InKCre/.github/blob/main/TESTING.md)。

```bash
python -m pip install -r requirements-pdm.txt
pdm install --frozen-lockfile
pnpm install --frozen-lockfile
```

本地、CI 与服务镜像都通过 `requirements-pdm.txt` 安装兼容的 PDM 及其依赖。
运行 PDM 前应先执行这条安装命令，因为项目锁文件不会约束 PDM 自身的下载客户端。

## 共享文档

Shared InKCre product truth and cross-unit contracts are mounted read-only from
`InKCre/docs`. Initialize the pinned reference after cloning:

```bash
git submodule update --init --recursive docs/_shared
```

Do not edit `docs/_shared/**` from this repository. The repo-root
`.agents/skills/edit-svc-shared-docs` wrapper points coding Agents to the
canonical Hub-first edit and isolated ref-bump workflow.

`pnpm check` 的检查与构建清单由 [`package.json`](package.json)定义。可先运行 `pnpm check:static`。全量检查要先配置全新的、一次性的 PostgreSQL 实例，详见[隔离验收数据库](docs/40-deployment/local-development.md#验证)。CI 另行检查已入主线的迁移未被改写，并启动构建好的 CPython 容器验证 HTTP，见 [Registry checks](.github/workflows/ci.yml)。

要更新可执行契约，先修改源模型或路由，再重新生成并核对。

```bash
pnpm contracts:generate
pnpm contracts:check
```

## Pull requests and releases

Pull requests target protected `main`, preserve linear history, and include the
scope, verification evidence, risk, and rollback. CI and previews may publish
ephemeral evidence, but canonical packages and production deployment only come
from an exact successful current-`main` revision. Do not commit credentials,
generated dependency directories, or unrelated changes.

Package release intent uses the ecosystem-native release tool:

- Registry, Toolkit and Core Python Runtime changes use Towncrier. Create one
  fragment in the changed project's `.changes/` directory, for example
  `pdm run towncrier create --config towncrier.toml --dir toolkit 123.added.md`.
  The root `.changes/` belongs to the Registry service; `toolkit/.changes/` and
  `runtimes/core-py/.changes/` belong to those independently versioned packages.
- Web Runtime changes use `pnpm changeset`. Changesets creates the
  protected-main Version PR and updates its version and changelog.

The four versions are independent. A Python Version PR consumes pending
Towncrier fragments and updates only versions, changelogs and the workspace
lock. The Web Version PR consumes Changesets. Registry production deployment
remains separate from package publication even though the service has its own
version and changelog.

When ready to prepare package versions, run **Release Extension packages** on
`main` from Actions, or use `gh workflow run packages-release.yml --ref main`.
It creates or updates the Version PRs for packages with pending fragments. On each
generated PR, a maintainer selects **Approve workflows to run** to start normal
pull-request CI. Review the prepared versions and changelogs and merge once the
required checks pass against current `main`. If `main` advances, run the release
workflow again to refresh the Version PRs.

Each protected-main push publishes prepared package versions. Packages with
pending fragments wait for their Version PR. Existing releases are left unchanged.

Package publication runs static and generated-contract checks, then builds its
own release assets. The Registry database journey remains in repository CI; it
is not a dependency of Toolkit or Runtime publication.

Registry 服务部署、SDK 包发布及 Extension 原生发行各有独立授权。Extension 发布者从 [Toolkit 发布入口](toolkit/README.md)开始。Registry 服务操作见[生产运行手册](docs/40-deployment/production-registry.md)。

只有维护者明确同意在同一 PR 验证跨仓 SDK 候选时，才使用 [CI 中的版本准备例外](.github/workflows/ci.yml)。`coordinated-sdk-version-preparation` label 允许功能与机械版本准备同处一个 PR。版本推进、changelog 一致、对应 fragments 已消费和质量检查仍须通过。本地复现使用 PR 的 base revision 和同一开关，例如在[隔离验收数据库](docs/40-deployment/local-development.md#验证)配置完成后运行以下命令，将 `BASE_SHA` 替换为对应完整提交号。

```bash
BASE_REVISION=BASE_SHA RELEASE_CHECK_ARGS=--allow-feature-version-preparation pnpm check
```

格式与 lint 覆盖正式维护的源码、测试和脚本；`tasks/`、外部维护的 `.agents/` 及共享文档挂载不按本仓库规则重写。Ruff 的范围由 `pyproject.toml` 拥有，Prettier 的范围由 `.prettierignore` 拥有。任务实验若成为正式验证或交付步骤，应迁入 `scripts/` 或 `tests/`。修复格式用 `pnpm format`。
