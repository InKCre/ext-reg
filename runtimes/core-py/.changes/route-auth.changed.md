扩展 HTTP 认证由路由依赖决定。Runtime 不再维护进程级公开路径表，移除内部 `PublicHTTPRouteClaim` 的申请、查询和释放操作。旧版扩展仍可导入 `PublicHTTPRoute` 并通过 `public_http_routes()` 声明入口，启动时仍逐项检查实际挂载的方法和路径。
