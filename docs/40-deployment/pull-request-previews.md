# PR 预览

## 找到并验收候选

在同仓 PR 的精确 head 上打开 **ext-reg preview** 状态。交付成功时状态链接指向预览 URL，失败时指向 workflow run。该 run 的 summary 记录预览 URL 与来源 SHA；访问预览的 `/livez` 并比较 `revision` 与要验收的 commit。Fork PR 不交付预览。

在预览目录打开 RSS 详情。如页面提供分发切换，选择 **Python**，再核对播种的 `inkcre/rss` 精确发行、Simple 索引和 wheel，再走完任务要求的用户路径。若测试 Web App 实际安装，把测试部署配置指向该预览 Registry，并检查真实请求目标。能点击回跳或打开确认页只验证导航。需要测试其他未发布候选产物时，按任务选择向隔离预览写入，或使用 [Toolkit 构建静态 facade](../../toolkit/README.md)。记录来源、目标和实际观察，再做结论。

## 资源与交付

PR 预览使用 `Dockerfile` 构建的 CPython 服务镜像，覆盖目录、扩展详情、Publisher、Simple API 和文件分发。每个同仓库 PR 拥有 Heroku Eco app `inkcre-ext-reg-pr-<number>`、同名私有 R2 桶，以及 Neon 分支 `preview/ext-reg/pr-<number>`。模板不区分预览和生产，环境只提供运行配置。

新数据库分支来自专用空分支 `preview-base`，运行当前提交的完整迁移历史。基础分支不承载业务数据，不随生产导入而改变；不复制生产数据或凭据。预览分支首次配置时更换继承的 `registry_owner` 密码。owner 连接只用于交付中的迁移；迁移创建普通 `registry_app` 角色，控制器设置该分支独立的登录密码，应用的 `DATABASE_URL` 只使用此角色。更新保留现有应用密码；owner 与平台控制凭据不写入 Heroku 配置。更新复用现有分支和桶，保留人工验收数据，仅向前迁移。每次更新将分支到期时间延长七天；到期后数据会丢失，需要长期保留时由运维在 Neon 调整期限。

`registry-preview.yml` 仅接受成功的 `Registry checks`，核验精确 PR head 和同仓库身份。无部署凭据的 build runner 构建镜像，再把镜像交给独立 delivery runner。后者检出可信默认分支控制器，队列后重新确认 PR 仍开放且 head 未改变，再配置资源、迁移和部署。`/livez` 返回镜像构建时写入的提交号，部署探测必须匹配本次提交；app 配置不得覆盖镜像版本，避免旧实例因配置重启而被误认为新版本。执行迁移的短期候选容器只获得所属分支的 owner 连接；运行服务获得普通应用连接和对应 R2 桶的对象读写凭据。Heroku、Neon 和 Cloudflare 控制 token 不进入候选容器。

可信控制器使用 Docker / Heroku CLI 交付镜像，使用官方 REST API 配置分支、app 和 R2 凭据。REST 调用只覆盖 CLI 不适合保密结构化配置的部分，数据库业务仍由包内 ORM 命令执行。角色密码使用交付端 psycopg 的 SQL 字面量编码设置；Neon 不接受 libpq 预先散列的密码。psycopg 只属于开发和交付依赖，不进入服务镜像。Neon 分支密码更换与 R2 桶授权分别约束数据库和对象存储的访问范围。

Heroku 始终配置 `web=1:eco` 和 Uvicorn 的 `FORWARDED_ALLOW_IPS=*`，让平台 HTTP 入口传递外部协议。部署 smoke 会检查 `/simple` 的补斜杠跳转仍保持当前 origin 的 HTTPS；转发头不用于 publisher 授权。Eco 的休眠与唤醒由平台管理；健康探测允许启动等待，不在页面中加入环境提示或改变产品流程。

GitHub `preview` 环境需要：

| 配置                                                         | 用途                                               |
| ------------------------------------------------------------ | -------------------------------------------------- |
| `NEON_PROJECT_ID`、`NEON_PREVIEW_PARENT_BRANCH_ID` variables | Registry 专属项目与空基础分支                      |
| `NEON_API_KEY` secret                                        | 仅授权 Registry 项目的分支管理                     |
| `HEROKU_API_KEY` secret                                      | PR app 生命周期及镜像发布                          |
| `CLOUDFLARE_ACCOUNT_ID` variable                             | R2 所在账户                                        |
| `CLOUDFLARE_PREVIEW_API_TOKEN` secret                        | 创建和清理 R2 桶、创建和撤销桶范围的账户 API token |
| `REGISTRY_PREVIEW_PUBLISHER_TOKEN` secret                    | 随机审阅凭据，只登记 `reviewer` namespace          |

Cloudflare 控制 token 的账户级权限只属于可信 runner。应用拿到的 S3 key 来自单个桶的 `Workers R2 Storage Bucket Item Write` token；不要直接把账户管理 token 放入应用。部署保留 `reviewer` namespace 的审阅凭据，并通过 v2 Python 原生 Publisher API 在每个 PR 的隔离库和桶内发布由 [seed 脚本](../../scripts/registry_preview_seed.py)固定的 `inkcre/rss` Release。wheel 从公开生产 Registry 下载，按固定 SHA-256 核验后上传；关联元数据与生产发行的源码提交、构建号一致，不复制生产数据库或凭据。控制器为播种临时授予 `inkcre` namespace 凭据，发布后立即撤销。后续部署核对现有 Release 和 wheel，不覆盖人工审阅数据；固定产物不可用或预览中存在冲突时交付失败，不将空目录或错误产物报告为可用。此固定 Release 用于浏览目录、版本页和经预览 Registry 实际安装的验收，不代表生产目录快照。

关闭 PR 由可信 cleanup 工作流核验同仓库与 closed 状态，先停止 app，再清理桶对象、桶和对象 token，删除数据库分支与 app。清理失败保留可定位的资源信息，重新运行同一 PR 的清理命令；不得通过范围搜索删除其他 PR、基础分支或生产资源。

改动 delivery controller 或 seed 脚本时，要分别确认候选镜像与可信 workflow revision。PR 自动预览使用 [默认分支的 controller](../../.github/workflows/registry-preview.yml)，所以通过 PR 预览只能证明控制器实际采用了该 revision 的行为。候选 controller 的先行验证需要另有获准的隔离运行。预览成功也不自动证明生产交付或其他仓的采用。部署产物、真实 URL 和观察结果记录在活动任务。
