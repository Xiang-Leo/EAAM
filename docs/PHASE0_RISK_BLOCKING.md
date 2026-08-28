# Phase 0 风险阻断报告

> 状态：初始代码已合并；P0-R1 持久化与 P0-R2 导入事务已修复；P0-R3 本批权威数据接入与生产验收通过；新修复在 PR #2，尚未合并
> 实施日期：2026-08-08
> 最近复核：2026-08-28；正式迁移和后端容器恢复 CI 已补齐；完整现状见 [PROJECT_STATUS.md](./PROJECT_STATUS.md)

## 生产持久化阻断项：已修复（2026-08-27）

修复前生产宿主机 `backend/ancient_calculus.db` 已不存在，运行容器仍持有 `/app/ancient_calculus.db`（`st_nlink=0`），所以 HTTP 仍正常、118 条样品仍可读取。该状态与上次切到旧 main 再快进删除数据库文件的操作一致；上次上线验收遗漏了宿主机持久文件检查。

经授权先从仍运行的库生成初始/最终 online backup，验证全部 11 张表行数、内容摘要、完整性/外键及隔离恢复，再迁到 `/home/xiangxiang/eaam-state` 并完成两次生产重建。118 个样品和全部表内容保持不变，上传的 6 个文件哈希一致；8 月 26 日备份保留。新增缺失/空/无链接库启动阻断、宿主机预检、readiness 和 Compose healthcheck/重启策略。修复已提交/推送至 [PR #2](https://github.com/Xiang-Leo/EAAM/pull/2)，发布证据见 [运维手册](./PERSISTENCE_RECOVERY.md)。

后续已复现并修复失败导入的部分写入缺陷，覆盖报告/审计/提交前错误和后台任务。早先只读审核发现源表也存在 115 条越界纬度、库中年份全部为 NULL。之后用户指定权威 XLSX/Kraken 文件并确认规则，已完成安全替换：118 样品、17,782 taxa、419,912 丰度；坐标整列互换并保存原值，两条年代冲突保持 NULL 并标注。功能丰度仍为 0。验收与备份证据见 [真实数据记录](./AUTHORITATIVE_DATA.md)，不将本次数据一致性验收等同于科学真实性认证。

## 已实施

| 风险 | 阻断措施 | 验证方式 |
| --- | --- | --- |
| production 使用默认/弱管理员口令 | `APP_ENV=production` 时密码必须显式设置且至少 12 字符；Compose 未提供密码时直接拒绝解析 | 配置单元测试与正反向进程测试 |
| credentials 与通配 CORS 并用 | 移除代码中的无条件 `*`，只使用环境白名单；credentials 模式禁止 `*` | 配置单元测试 |
| 管理员登录暴力尝试 | 同一用户名与来源在 5 分钟内最多 5 次失败；之后返回 429 与 `Retry-After` | API 测试 |
| 登录失败不可审计 | 失败登录记录用户名、来源、动作与失败状态，不记录口令 | API/数据库测试 |
| 数据库运行文件继续进入版本库 | `.gitignore` 覆盖主库、WAL、SHM；从 Git 索引移除，保留本机文件 | `git check-ignore`、Git 状态与本机文件检查 |
| SQLite 数据进入容器镜像层 | 后端 Docker 构建上下文排除 DB/WAL/SHM、环境文件和上传目录 | `.dockerignore` 静态检查与目标环境镜像构建 |
| Git 操作移除单文件挂载导致数据失去持久化 | 数据库/上传迁出 Git；目录挂载；缺失库拒绝启动；online backup CLI 与宿主机预检 | 28 项测试通过；隔离恢复、缺失库负向启动及两次生产重建保持内容一致 |
| 根目录测试无法一次运行 | 新增 pytest 配置，修复同名测试模块和全局依赖覆盖冲突 | `make test` 一次收集并运行全部测试 |
| 缺少自动发布门禁 | 新增 GitHub Actions 后端测试、前端 lint/build 基线 | PR 与 main CI 均已成功运行（2026-08-26）；容器/恢复门禁仍待补齐 |
| README 与 Compose 不一致 | 修正端口、数据库来源、安全配置、测试命令和 AI 边界 | 文档差异检查 |
| 前端依赖存在已知漏洞 | Next.js 升级到 16.3.0、ECharts 升级到 6.1.0，修复开发依赖传递漏洞，并迁移 ESLint CLI/flat config | 官方 registry 完整 `npm audit` 与 production-only audit 均为 0 vulnerabilities；生产构建通过 |

## 初始代码验证快照（2026-08-08）

- `make test`：16 passed；
- `make verify`：后端测试、前端 lint、TypeScript/生产构建通过；
- 前端完整依赖与 production-only 审计：均为 0 vulnerabilities；
- Python 编译检查：通过；
- 数据校验：0 ERROR、1 WARNING；缺少 root/domain/unclassified 行，因此顶层丰度检查仍被跳过；
- production 默认口令：拒绝；
- credentials + wildcard CORS：拒绝；
- production 强密码 + 空 CORS 白名单：通过；
- 当时本地无 Docker CLI，仅完成 YAML 静态检查；后续目标服务器验证见下节。

## 合并、部署与只读复核（2026-08-26—27）

- [PR #1](https://github.com/Xiang-Leo/EAAM/pull/1) 已合并，main 为 `a74017b`；[main CI](https://github.com/Xiang-Leo/EAAM/actions/runs/32974710071) 已通过。
- 8 月 26 日服务器完成 Compose 配置解析、后端/前端镜像构建、启动和 HTTP smoke test；镜像内无 SQLite 数据；前端仅绑定 loopback 9039，后端未发布公网端口。
- 8 月 27 日本地复跑 `make test`：16 passed，6 条弃用警告；模拟 CSV 校验仍为 0 ERROR、1 WARNING。
- 生产容器、原部署备份和本地模拟库均通过 `quick_check`；生产为 118 样品、0 分类丰度、0 功能丰度，本地为 50/100/2,485 模拟数据。
- 宿主机数据库持久化初次复核失败；随后授权修复并通过备份/挂载/重建验收，见顶部记录。修复后 `make test` 为 28 passed。
- 初始依赖审计结果是历史快照；本轮未重跑漏洞扫描或完整前端构建。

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
3. 后台备份已替换为 online backup 并通过 WAL 用例，在线覆盖恢复接口已禁用；完整停写恢复工具、异机备份与自动演练仍待完成；
4. Git 历史中的数据库副本尚未完成敏感性评估或清理；
5. 后端容器构建、缺库/旧库拒绝、迁移、重建/恢复已纳入 CI；完整 Compose 与网关/发布权限门禁仍待扩展；
6. 本轮代码已提交到 PR #2、CI 通过，尚待合并；独立备份仍在同一服务器，需确定异机备份位置及保留策略；
7. 测试存在 `datetime.utcnow()` 弃用警告；Next.js 16 的严格 lint 还报告既有的 effect、`any` 与 `<img>` 警告。它们不阻断本阶段，但应进入 Phase 1 清理并移除临时 warning 覆盖。
8. 当前环境未安装 `pip-audit`，仅完成 `pip check`；Python 依赖漏洞扫描必须在 Phase 1 纳入 CI。
9. 本批元数据处理规则已确认并执行，但两条年代冲突、坐标精度、分析参数及古 DNA QC 仍待科研核实。旧失败任务保留，历史形成过程不能仅凭复现断定。

最新接入验证：74 项 Python 测试通过；前端 lint/build 通过（0 error、25 条既有 warning）；`721fb7f` 的远端 CI 通过。生产逐记录核验、真实 API/浏览器测试和容器重建前后全表摘要比对通过。旧只读审核见 [METADATA_AUDIT.md](./METADATA_AUDIT.md)，最新科学数据规则见 [AUTHORITATIVE_DATA.md](./AUTHORITATIVE_DATA.md)。

8 月 28 日工程追加：101 项测试通过；Alembic 基线、隔离升级、生产版本/结构门禁和容器恢复 CI 通过，详见 [SCHEMA_MIGRATIONS.md](./SCHEMA_MIGRATIONS.md)。

## 上线前人工门槛

在任何公网部署前必须完成：

1. 设置唯一管理员强密码，运行 `docker compose config --quiet` 确认配置有效，避免把展开的密码输出到日志；
2. 通过 HTTPS 反向代理暴露前端，后端不直接发布公网端口；
3. 在目标环境执行 `make verify` 和 Compose 启动 smoke test；
4. 确认数据库内容的公开范围及 Git 历史处置方案；
5. 完成一次隔离环境备份恢复演练；
6. 确认管理员 token 的临时风险接受人和 HttpOnly cookie 迁移期限。
7. 设置 Git 工作区外的 `EAAM_STATE_DIR`，运行 `scripts/check_persistence.py`，确认目录挂载与重建后内容保持一致。
