# FastAPI Admin 管理后台前端

Vue 3 + TypeScript + Vite + Pinia + Vue Router + Element Plus 实现的管理后台，开发环境默认对接远程后端 `http://8.146.233.132/api/v1`，同时保留本地后端地址的注释配置。

## 环境与启动

- Node.js 20.19+（当前使用 Node 24）
- pnpm 10（已提交 `pnpm-lock.yaml`）
- 远程后端：`http://8.146.233.132/api/v1`（已允许 `http://localhost:5173` 与 `http://127.0.0.1:5173` 跨域）
- 可选本地后端：`http://127.0.0.1:8000/api/v1`

```bash
pnpm install
pnpm dev
```

访问 <http://127.0.0.1:5173>。开发环境读取 `.env.development`，默认直连远程后端；需要本地联调时，在该文件中注释远程地址并取消本地地址的注释，然后重启 `pnpm dev`。

登录账号使用对应后端初始化时创建的超级管理员。远程环境的初始密码保存在服务器的 `/opt/fastapi-admin/deploy/.env.production`（`SEED_ADMIN_PASSWORD`）。

## 环境变量

开发环境默认读取已提交的 `.env.development`；如需临时覆盖，可创建 `.env.local`（不提交）。

| 文件                      | `VITE_API_BASE_URL`            | 说明                                                                         |
| ------------------------- | ------------------------------ | ---------------------------------------------------------------------------- |
| `.env.development`        | `http://8.146.233.132/api/v1`  | 当前启用：开发环境直连远程后端                                               |
| `.env.development` 注释项 | `http://127.0.0.1:8000/api/v1` | 本地后端地址；取消注释并注释远程地址后生效                                   |
| 本地代理模式              | `/api/v1`                      | 走 Vite 的 `/api` 代理到 `127.0.0.1:8000`，`vite.config.ts` 中保留该代理配置 |
| 生产同域模式              | `/api/v1`                      | 前端构建产物与后端由同一个 Nginx 提供时使用                                  |

远程与本地两条地址都保留在 `.env.development` 和 `.env.example` 中，切换时只改注释状态，不需要改业务代码。

## 脚本

| 命令                                | 说明                           |
| ----------------------------------- | ------------------------------ |
| `pnpm dev`                          | 启动开发服务器（5173）         |
| `pnpm type-check`                   | `vue-tsc -b` 类型检查          |
| `pnpm lint`                         | ESLint 检查                    |
| `pnpm format` / `pnpm format:check` | Prettier 格式化 / 检查         |
| `pnpm test`                         | Vitest 单元测试（jsdom）       |
| `pnpm build`                        | 类型检查后构建生产包到 `dist/` |
| `pnpm preview`                      | 本地预览生产构建               |

## 目录结构

```text
frontend/
├── src/
│   ├── main.ts                  # 注册 Pinia、Router、Element Plus（中文）与全局样式
│   ├── App.vue                  # 根路由出口
│   ├── api/
│   │   ├── client.ts            # Axios 实例、信封解包、错误归一化、401 单飞刷新与重试
│   │   ├── auth.ts              # 登录、验证码、当前用户、修改密码、退出登录
│   │   ├── users.ts             # 用户分页、创建、编辑、重置密码、删除
│   │   ├── roles.ts             # 角色分页、选项、创建、编辑、删除
│   │   ├── files.ts             # 文件上传（FormData/进度）、列表、Blob 下载与删除
│   │   ├── logs.ts              # 操作日志、登录日志分页查询
│   │   ├── menus.ts             # 菜单树、当前用户菜单与菜单 CRUD
│   │   ├── departments.ts       # 部门树、扁平选项与部门 CRUD
│   │   ├── configs.ts           # 系统配置 CRUD 与公开配置
│   │   ├── dicts.ts             # 字典类型/字典项 CRUD 与按编码读取
│   │   └── permissions.ts       # 权限项列表
│   ├── types/                   # ApiResponse、User、Role、Permission、File、Log、Config、Dict 等类型及路由 meta 扩展
│   ├── stores/auth.ts           # 当前用户、会话清理、权限判断
│   ├── router/index.ts          # 静态路由、登录/权限守卫、动态菜单加载、标题更新
│   ├── router/dynamic.ts        # 按 /menus/my 安装/移除动态路由，import.meta.glob 解析视图组件
│   ├── layouts/AdminLayout.vue  # 侧边导航、移动端抽屉、顶部用户菜单、内容区
│   ├── components/
│   │   ├── AppSidebar.vue       # 读取菜单 store 渲染侧边导航
│   │   ├── SidebarMenuItem.vue  # 递归渲染目录（el-sub-menu）与菜单（el-menu-item）
│   │   ├── PageHeader.vue       # 页面标题、说明与操作区
│   │   ├── FileUpload.vue       # 可复用上传组件（进度、预检、调用 /files/upload）
│   │   └── ErrorState.vue       # 403/404 通用状态页
│   ├── views/
│   │   ├── login/LoginView.vue
│   │   ├── dashboard/DashboardView.vue
│   │   ├── users/               # 用户列表、用户表单对话框、重置密码对话框
│   │   ├── roles/               # 角色列表、角色表单与权限分组多选
│   │   ├── files/               # 文件管理：上传、筛选分页、预览、下载、删除
│   │   ├── logs/                # 日志管理：操作日志/登录日志两个页签的筛选分页与详情
│   │   ├── menus/               # 菜单管理：树形表格与菜单表单（目录/菜单/按钮）
│   │   ├── departments/         # 组织架构：部门树表格与表单（上级部门、排序、负责人等）
│   │   ├── configs/             # 系统配置：列表、按类型切换的值表单
│   │   ├── dicts/               # 数据字典：类型列表、类型表单、字典项抽屉与表单
│   │   ├── auth/                # 修改密码页（首次登录/密码过期强制跳转）
│   │   ├── profile/ProfileView.vue
│   │   └── error/               # 403、404
│   ├── utils/
│   │   ├── auth-storage.ts      # localStorage 中的 access/refresh token 读写与清理
│   │   ├── permission.ts        # 权限匹配、按资源前缀分组
│   │   ├── datetime.ts          # 将后端 UTC 朴素时间转换为本地时间展示
│   │   └── navigation.ts        # 登录后站内 redirect 合法性校验
│   └── styles/index.css         # 主题变量、通用布局类与 Element Plus 微调
├── tests/                       # utils 与请求层（含 401 刷新）单元测试
├── vite.config.ts               # 别名、代理、Vitest 配置
└── package.json
```

## 会话与请求机制

1. 登录成功后，`access_token` 与 `refresh_token` 写入 `localStorage`，随后调用 `/auth/me` 加载当前用户及权限码。
2. 路由守卫在进入受保护页面前确认令牌存在；刷新页面后若用户信息为空，会调用 `/auth/me` 恢复会话。
3. 请求拦截器自动附加 `Authorization: Bearer <access_token>`。响应为 401（登录/刷新接口除外）时：
   - 使用 refresh token 调用 `/auth/refresh`；并发出现的多个 401 共用同一个刷新 Promise；
   - 刷新成功则更新令牌并只重试原请求一次；
   - 刷新失败或重试仍为 401，则清理令牌并跳回登录页。
4. 403 表示没有操作权限，仅向用户提示，不会退出登录。
5. 后端业务错误被归一化为 `ApiError`，优先展示后端 `message`；422 校验错误展示第一条字段错误。

> 令牌存储在 `localStorage`，便于纯前后端分离部署；请通过 CSP、依赖审计和 HTTPS 降低 XSS 风险。若安全要求更高，可改为后端下发的 `HttpOnly` Cookie。

## 权限与页面

| 页面 / 操作 | 路由或按钮条件 | 说明                                                                                                                                                                             |
| ----------- | -------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 登录        | 公开           | 已登录时访问登录页会自动回到目标页                                                                                                                                               |
| 工作台      | 登录即可       | 展示当前账号、角色、权限数量与有权限的快捷入口                                                                                                                                   |
| 用户管理    | `user:list`    | 新增 `user:create`；编辑 `user:update`；重置密码 `user:reset_password`；强制下线 `user:force_logout`；导出 `user:export`；导入 `user:import`；删除 `user:delete`                 |
| 角色管理    | `role:list`    | 新增 `role:create`；编辑 `role:update`；删除 `role:delete`                                                                                                                       |
| 文件管理    | `file:list`    | 上传 `file:upload`；预览/下载 `file:read`；删除 `file:delete`                                                                                                                    |
| 日志管理    | `log:list`     | 操作日志与登录日志查询（两个页签，各自筛选分页）                                                                                                                                 |
| 消息通知    | 登录即可       | 顶栏铃铛未读数（30 秒轮询）与通知中心：筛选、标为已读、全部已读、删除；发送通知需 `notification:send`（指定用户依赖 `user:list`）；发送邮件（任意邮箱，异步任务）需 `email:send` |
| 任务管理    | `task:list`    | 异步任务列表/详情（参数、结果、错误）；重试失败任务需 `task:retry`                                                                                                               |
| 运维发布    | `ops:read`     | 流水线运行查看/触发/重跑（GitHub Actions 代理）；部署目标、GitHub 集成、SMTP、CORS 脱敏配置；保存/同步 Secrets 需 `ops:config`，测试连接/应用配置/立即部署需 `ops:run`           |
| 个人中心    | 登录即可       | 展示角色与权限码                                                                                                                                                                 |
| 修改密码    | 登录即可       | 原密码 + 新密码（复杂度校验），成功后后端使旧令牌失效并清理本地会话、跳转登录页用新密码重新登录；强制改密时仅允许访问本页                                                        |

补充规则：

- 用户表单中的角色多选依赖 `role:list`；角色表单中的权限多选依赖 `permission:list`。缺少对应权限时页面会明确提示，并保持已有绑定不被误清空。
- 非超级管理员不能编辑、重置或删除超级管理员账号，也不能修改自己的角色/停用自己；页面会禁用相应操作，后端会再次校验。
- 内置角色不可删除；内置角色编码不可修改；只有超级管理员可以编辑内置角色。
- 修改当前账号资料或其绑定角色的权限后，页面会重新请求 `/auth/me` 刷新菜单与按钮状态。
- 文件下载/预览通过带 `Authorization` 的 Blob 请求获取内容，不使用直链；错误响应若为 JSON Blob 会被请求层还原为 `ApiError`。

## 构建与部署

```bash
pnpm build
```

构建产物在 `dist/`。生产环境可使用如下 Nginx 配置（路径按实际调整）：

```nginx
server {
    listen 80;
    server_name admin.example.com;
    root /var/www/fastapi-admin;
    index index.html;

    # 前端使用 history 路由，未命中的路径回退到 index.html
    location / {
        try_files $uri $uri/ /index.html;
    }

    # 将 API 转发到后端
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

如果前后端分域部署，构建前设置 `VITE_API_BASE_URL=https://api.example.com/api/v1`，并在后端 `CORS_ORIGINS` 中加入前端来源。
