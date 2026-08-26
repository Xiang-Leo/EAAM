# Phase 0 风险阻断报告

> 状态：代码实施完成，等待 CI 首次运行与 Docker 环境复验
> 实施日期：2026-08-08

## 已实施

| 风险 | 阻断措施 | 验证方式 |
| --- | --- | --- |
| production 使用默认/弱管理员口令 | `APP_ENV=production` 时密码必须显式设置且至少 12 字符；Compose 未提供密码时直接拒绝解析 | 配置单元测试与正反向进程测试 |
| credentials 与通配 CORS 并用 | 移除代码中的无条件 `*`，只使用环境白名单；credentials 模式禁止 `*` | 配置单元测试 |
| 管理员登录暴力尝试 | 同一用户名与来源在 5 分钟内最多 5 次失败；之后返回 429 与 `Retry-After` | API 测试 |
| 登录失败不可审计 | 失败登录记录用户名、来源、动作与失败状态，不记录口令 | API/数据库测试 |
| 数据库运行文件继续进入版本库 | `.gitignore` 覆盖主库、WAL、SHM；从 Git 索引移除，保留本机文件 | `git check-ignore`、Git 状态与本机文件检查 |
| SQLite 数据进入容器镜像层 | 后端 Docker 构建上下文排除 DB/WAL/SHM、环境文件和上传目录 | `.dockerignore` 静态检查与目标环境镜像构建 |
| 根目录测试无法一次运行 | 新增 pytest 配置，修复同名测试模块和全局依赖覆盖冲突 | `make test` 一次收集并运行全部测试 |
| 缺少自动发布门禁 | 新增 GitHub Actions 后端测试、前端 lint/build 基线 | 工作流静态检查；待远端首次运行 |
| README 与 Compose 不一致 | 修正端口、数据库来源、安全配置、测试命令和 AI 边界 | 文档差异检查 |
| 前端依赖存在已知漏洞 | Next.js 升级到 16.3.0、ECharts 升级到 6.1.0，修复开发依赖传递漏洞，并迁移 ESLint CLI/flat config | 官方 registry 完整 `npm audit` 与 production-only audit 均为 0 vulnerabilities；生产构建通过 |

## 验证快照

- `make test`：16 passed；
- `make verify`：后端测试、前端 lint、TypeScript/生产构建通过；
- 前端完整依赖与 production-only 审计：均为 0 vulnerabilities；
- Python 编译检查：通过；
- 数据校验：0 ERROR、1 WARNING；缺少 root/domain/unclassified 行，因此顶层丰度检查仍被跳过；
- production 默认口令：拒绝；
- credentials + wildcard CORS：拒绝；
- production 强密码 + 空 CORS 白名单：通过；
- Docker Compose：当前执行环境没有 Docker CLI，仅完成 YAML 静态检查，尚需在有 Docker 的环境执行 `docker compose config` 与启动 smoke test。

## 数据库历史处置

本轮仅停止继续追踪以下运行文件，并未删除本机副本：

- `backend/ancient_calculus.db`；
- `backend/ancient_calculus.db-wal`；
- `backend/ancient_calculus.db-shm`；
- `.DS_Store`。

这些文件仍存在于旧 Git 提交。仓库负责人必须先确认其中是否包含真实、受限或未发表数据，再决定是否执行历史重写。历史重写会影响所有协作者，不能由单个开发分支直接执行。

## 尚未解除的风险

1. 登录限速为单进程内存实现，多 worker/多实例部署需要 Redis 或网关级限速；
2. 管理员 Bearer token 仍保存在浏览器 localStorage，存在 XSS 窃取风险；建议迁移到 HttpOnly、Secure、SameSite cookie，并配套 CSRF 防护与会话撤销；
3. SQLite 备份/恢复仍使用普通文件复制，WAL 与并发写入下的一致性需要在 Phase 1 用 SQLite online backup API 和自动恢复测试解决；
4. Git 历史中的数据库副本尚未完成敏感性评估或清理；
5. CI 工作流尚未在远端 runner 上首次执行；
6. 当前环境缺少 Docker，Compose 运行时行为尚未实测；
7. 测试存在 `datetime.utcnow()` 弃用警告；Next.js 16 的严格 lint 还报告既有的 effect、`any` 与 `<img>` 警告。它们不阻断本阶段，但应进入 Phase 1 清理并移除临时 warning 覆盖。
8. 当前环境未安装 `pip-audit`，仅完成 `pip check`；Python 依赖漏洞扫描必须在 Phase 1 纳入 CI。

## 上线前人工门槛

在任何公网部署前必须完成：

1. 设置唯一管理员强密码，运行 `docker compose config` 确认无默认值；
2. 通过 HTTPS 反向代理暴露前端，后端不直接发布公网端口；
3. 在目标环境执行 `make verify` 和 Compose 启动 smoke test；
4. 确认数据库内容的公开范围及 Git 历史处置方案；
5. 完成一次隔离环境备份恢复演练；
6. 确认管理员 token 的临时风险接受人和 HttpOnly cookie 迁移期限。
