# Core Python Extension Host Runtime

## Registration And Active Effects

Python 导入会改变进程内的注册和传递依赖。停用扩展时保留已加载的解释器，使存量资料可以继续读取。每次启动只撤回自己发布的路由、委派和公开声明，不能用启动前的全局快照覆盖后来接入的能力。失败或取消时同样处理。

换版可能影响共享环境，安装前要停止整个 Peer，随后在新进程恢复。同版本重新启用可以复用已加载模块。[模块归属](../../runtimes/core-py/src/inkcre_extension_runtime_core_py/modules.py)与[安装后验收](../../scripts/check_installed_runtime.py)约束加载来源。

## 异步 Host 持久化能力

运行时适配已选 Host 的持久化模型。变更在 Host 的事务内执行，提交后才可返回。旧同步 Host 与异步 Host 的兼容窗口分别判断。

## 兼容 Manager 的启停意图

同步 Host 合同的 `ExtensionManager` 在确认精确安装包可用后保存启用意图，再启动扩展。缺包时仍要求在 Peer 停止后应用环境。停用先保存 false，再关闭运行实例。意图写入失败不触发启停。启动失败保留 true，可重试启用或在下次启动恢复。关闭失败保留 false 和未关闭实例，可再次停用。

`startup` 只恢复当前选择，不重写启用意图。异步发现期间若撤回选择、换版或切换来源，迟到的发现结果不会启动扩展。发布后再次复核，发现意图已变化时撤销本次运行资源。每个扩展的启停在本地串行执行，其他 Peer 的写入以共享存储的读回值为准。旧 Host 的写入接口没有跨 Peer 的条件更新保证。
