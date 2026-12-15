---
'@inkcre/extension-runtime-web': patch
---

并行恢复不同扩展，避免慢扩展拖延其他扩展启动。已选定 Web 分发的扩展减少一次用于旧选择迁移的重复读取。
