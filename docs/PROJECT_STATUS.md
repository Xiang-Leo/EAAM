# EAAM 现状与下一步：重新接手从这里开始

> 核对日期：2026-08-28（北京时间）
> 当前分支：`codex/phase0-risk-blocking`；数据接入 `eb61377` / `721fb7f`；正式迁移 `2a8e8b8` / `595736c`
> 修复已提交至 [PR #2](https://github.com/Xiang-Leo/EAAM/pull/2)，尚未合并；生产发布证据见 [运维手册](./PERSISTENCE_RECOVERY.md)。[PR #1](https://github.com/Xiang-Leo/EAAM/pull/1) 为此前已合并的初始 Phase 0。
> 范围：已修复生产持久化，并按用户指定来源和批准规则替换科研数据；账号、上传、任务与审计历史保留，不导入模拟数据。

## 1. 一分钟回顾

EAAM 是东亚古微生物组的样品检索、分类丰度探索、可视化与数据维护平台。

**8 月 27 日真实数据已上线**。`metadata.xlsx` Sheet2 的 118 个样品与 118 份 Kraken 报告已替换生产科研数据：17,782 个分类单元、419,912 条丰度记录。版本 `d3a3a3cdacd3…`，详见 [真实数据与发布记录](./AUTHORITATIVE_DATA.md)。当前 worktree 不含原件；旧生产快照在第 4.3 节单独保留为历史证据。

**8 月 28 日新增正式迁移与容器恢复门禁**：Alembic 基线 `20260828_01`、严格结构核验、只在新副本升级；生产不再启动时自动改表。101 项测试及新增容器 CI 通过，真实库副本原 13 表逐值保持一致。实施与发布证据见 [正式迁移说明](./SCHEMA_MIGRATIONS.md)。

- 已有前后端、样品/Taxon 查询、CSV 导出、管理员上传/导入/审计等原型。
- Phase 0 安全与测试基线已经实施、合并并上线，不需要重新做一遍。
- 生产已有 **118 个样品、17,782 taxa、419,912 条分类丰度**；功能丰度仍为 **0 条**，未用示例 KO/pathway 填充。
- 本地 **50 个样品、100 个 Taxa、2,485 条分类丰度**是 `Mock Data`，不是生产科研数据。
- `samples/` 是 **3 个样品的上传模板**，不是完整 KO/pathway 数据集。
- 已按确认交换全部经纬度、保留原值；两个年代冲突保持规范化年份 NULL；重复参考记录全部保留并标注。坐标精度、年代科学解释仍待核实。
- 2026-08-27 发现的持久化风险与导入部分写入缺陷已修复；后台备份改用一致性快照，在线覆盖恢复已阻断；异机备份仍未配置。

## 2. P0-R1 已修复：生产数据库保全与持久化

### 修复前确认的事实

1. Compose 声明将宿主机 `backend/ancient_calculus.db` 挂载到容器 `/app/ancient_calculus.db`。
2. 宿主机上述文件路径已不存在。
3. 正在运行的后端容器仍能访问该文件，但 `st_nlink=0`，说明它仍持有已取消链接的文件。
4. 容器内 SQLite `PRAGMA quick_check` 为 `ok`，仍能读到 118 个样品；公网 summary 与之相符。
5. 服务器用户目录下独立备份 `backups/eaam-phase0-20260826-2115/ancient_calculus.db` 仍存在，大小 196,608 字节，`quick_check=ok`，也包含 118 个样品。

发现时禁止重启/重建旧容器；现已先保全活跃库，再完成安全重建。不要用本地模拟库覆盖生产。

### 原因判断与处置

上次部署对齐先切到仍追踪数据库的旧 `main`，再快进到删除该文件的合并提交；这一操作序列与当前文件消失、运行容器继续持有旧文件的状态一致。上次验收只检查了 HTTP 和容器运行状态，遗漏了宿主机持久化文件检查。

2026-08-27 经授权完成：

- [x] 从仍运行的数据库使用 SQLite online backup API 生成**新的独立一致性备份**；保留原 8 月 26 日备份。
- [x] 验证 11 张表行数、完整内容摘要、完整性及外键；使用新镜像隔离恢复并读取 118 个样品。
- [x] 数据库及上传迁到 `/home/xiangxiang/eaam-state`；数据库目录整体挂载，主库/WAL/SHM 不再依赖仓库单文件。
- [x] 最终备份落盘后重建生产服务，并再次重建验证；118 个样品和全部表内容保持一致。
- [x] 增加宿主机预检、production 缺失/空/无链接数据库拒绝启动、readiness、Compose healthcheck 和重启策略。

备份：`/home/xiangxiang/backups/eaam-persistence-20260827/initial.db`、`final.db` 与后续发布前快照；原上传目录和旧镜像保留。操作记录见 [持久化修复与运维手册](./PERSISTENCE_RECOVERY.md)。应急代码已提交/推送到 PR #2；服务器旧应急改动保存在具名 Git stash，未丢弃。

## 3. 已实现哪些能力

| 模块 | 已有内容 | 尚不能宣称完成的部分 |
| --- | --- | --- |
| 首页总览 | 真实样品/Taxon/丰度统计；数据版本与 QC；朝代/省份分布；地图 | 坐标合法但精度未核实，地图点不保证为精确发掘位置 |
| 样品浏览 | 数据驱动筛选、分页、详情、真实 Top Taxa、原始元数据证据和冲突提示 | 时间范围/误差尚未结构化；分享筛选条件仍待完善 |
| 分类探索 | Taxon 搜索、集合 Top Taxa、单 Taxon 分组分布；补零统计口径统一 | 缺少运行参数、阴性对照与古 DNA 鉴定证据，不作生物学真实性或致病推断 |
| 导出 | 分类矩阵/长表 CSV；版本与分母响应头；中文下载名；保留测量集合零值行 | 完整查询/软件版本/生成时间复现清单仍待补齐 |
| 管理后台 | 登录、上传/预览/字段映射、元数据及 KO/pathway 导入、任务日志、样品编辑、管理员与审计；导入数据/任务/审计原子提交 | 跨进程任务恢复、权限分层和大文件流程仍需加固 |
| 备份恢复 | 后台/CLI verified online backup 与 schema revision manifest；隔离恢复/重建演练及容器恢复 CI；在线覆盖恢复禁用 | 定时异机备份目的地/保留期仍缺；完整一键维护恢复工具未完成 |
| 功能组学 | FunctionalFeature/FunctionalAbundance 模型、导入逻辑、导入数据删除 | 无研究者 KO/pathway 搜索、比较、详情和导出闭环 |
| AI 查询 | 规则匹配和建议查询计划 | 是占位原型，未接入真正的 LLM 查询执行 |
| 工程基线 | Alembic SQLite 基线、生产版本/结构门禁、101 项测试、前端 lint/build、容器迁移/恢复 CI、依赖审计、readiness | Python 完整锁定/扫描、全 Compose/网关场景、健康告警与结构化观测尚缺 |

技术栈：Next.js 16.3.0 / React 18 / TypeScript / ECharts 6.1.0；FastAPI / SQLAlchemy / pandas；单机 SQLite；Docker Compose + Nginx。尚未完成生产 PostgreSQL 迁移。

主要入口：

- 后端：`backend/app/main.py`、`backend/app/api/routers/`、`backend/app/services/`。
- 前端：`frontend/src/app/`；实际使用的 API 类型在 `frontend/src/types/api.ts`。
- 本批数据工具：`scripts/audit_authoritative_data.py`、`scripts/stage_authoritative_import.py`、`scripts/verify_authoritative_release.py`、`scripts/smoke_authoritative_api.py`；旧转换/import/reset 工具不得直接用于此批生产数据。
- 旧版 `backend/app/models.py`、`schemas.py`、`api/endpoints.py`、`frontend/types/api.ts` 和 `scripts/import_data.py` 仍待治理，避免与现行实现混用。

## 4. 我们到底有哪些数据

### 4.1 正式数据、模拟数据与模板不能混用

| 数据类别 | 位置 | 实测数量 | 用途与限制 |
| --- | --- | --- | --- |
| 权威原件 | 主项目 `data/metadata.xlsx`、`kraken_raw/`、`tsv_long/`；ECS 私有 source 目录 | Sheet2 118 样品、118 报告；17,782 taxa、419,912 丰度 | 正式来源；合并表/矩阵仅校验，不重复导入；原件未修改，不进入公共 Git |
| 本地模拟样品 | `data/raw/samples.csv` | 50 行、12 列；5 个朝代、5 个省份；ID 为 `SAMP_001` 等 | `source=Mock Data`，用于开发、测试、演示 |
| 本地模拟 Kraken2 宽表 | `data/raw/kraken2_raw.tsv` | 100 行、107 列；50 个样品各有 `_all`/`_lvl` 读数列 | 100 个模拟 Taxon，不是正式测序分析结果 |
| 转换后的模拟分类丰度 | `data/processed/taxonomy_abundance_long.csv` | 2,485 行、9 列；覆盖上述 50 个样品和 100 个 Taxa | 开发用长表；不是另一批样品 |
| 本地 SQLite | `backend/ancient_calculus.db`（已忽略） | 50 samples / 100 taxa / 2,485 taxonomy_abundance；只有这 3 张表 | 当前工作区保留的模拟运行库，不随 Git 分发，不是生产备份 |
| 当前生产数据 | `/home/xiangxiang/eaam-state/database/ancient_calculus.db` | 118 samples / 17,782 taxa / 419,912 abundance；118 evidence / 1 release | 已逐条匹配权威来源；许可、参考库/运行参数和科学 QC 仍需补充 |
| 历史生产上传 | 后端上传目录与上传记录 | 2 条 samples 上传记录，合计记录大小 44,622 字节；找到 1 份 22,311 字节、118 行、17 列旧 CSV | 仅保留操作历史，不再作为当前科研来源；第 1 条记录原路径文件未找到 |
| 上传格式示例 | `samples/` | 3 个样品、5 行 KO、5 行 pathway 等 | 模板数据，含示例来源/DOI/链接；不能证明已有正式功能数据 |

`data/samples.csv` 与 `data/raw/samples.csv` SHA-256 完全一致；两处 `kraken2_raw.tsv` 也完全一致，**不能重复计为两套数据**。

旧模拟 CSV/TSV 与 `samples/` 模板受 Git 追踪；新增权威 XLSX/报告/派生矩阵、运行 SQLite/WAL/SHM 和 uploads 均不追踪。新克隆仓库不会自动获得正式数据或生产上传文件。

### 4.2 模板目录具体有什么

| 文件 | 内容 |
| --- | --- |
| `samples/samples_metadata.csv` | 3 行、17 列，样品 ID：`JS_Ming_3`、`HN_WestZhou_2`、`GS_WestZhou_4` |
| `samples/functional_genefamilies_ko_relab_unstratified.tsv` | 5 个 KO 特征 × 3 个样品，共 15 个丰度单元格 |
| `samples/functional_pathabundance_relab_stratified.tsv` | 5 个“pathway × stratification”行 × 3 个样品；只有 3 个不同 pathway ID，不是 5 个独立 pathway |
| `samples/dataset_manifest.csv` | 3 条示例数据集描述；不是已经实现的数据集发布系统 |
| `samples/feature_links.csv` | 5 条示例跳转关系；尚无专门的导入/查询闭环 |

模板中 `display_name`、`publication_title`、`doi`、`notes` 等列不等于现行 Sample 模型均有对应存储字段；不要假设上传后所有列都会保留。现行样品导入会优先把 `source_url` 写入 `source`。

### 4.3 历史生产快照（2026-08-27，真实数据替换之前）

以下数字仅用于追溯当日风险修复，**不是当前线上状态**。旧科研内容已从活动库替换，完整旧库仍可通过独立备份恢复。

| 表/检查 | 结果 |
| --- | --- |
| `samples` | 118 |
| `taxa` / `taxonomy_abundance` | 0 / 0 |
| `functional_features` / `functional_abundance` | 0 / 0 |
| `admin_uploads` / `data_import_jobs` | 2 / 2；均为 samples；两次任务均 failed，各记录 118 个 validation errors |
| `admin_users` / `admin_sessions` / `audit_logs` | 1 / 1 / 5（不导出账号、令牌或审计明细） |
| `backup_jobs` | 0；这不否定应用外独立部署备份的存在 |
| 纬度超出 `[-90, 90]` | 115 个样品；这些行的 longitude 落在纬度合法范围，疑似经纬度颠倒，须核对原文件后修正 |
| 坐标缺失 | 0；“非空”不等于“正确” |
| `estimated_year` 为空 | 生产库 118 行全部为空，但原始上传 118 行均有 BP/BC 年代文本；需确认范围/不确定性口径后再修正 |

两次导入失败但库中已有样品，不能据此声称导入成功或数据已验收。旧 `_upsert_samples()` 校验错误后未回滚、随后提交任务状态的缺陷已在隔离测试复现并修复；当前导入数据、成功任务及审计一次提交，失败时回滚。不能仅凭复现还原 118 行的具体形成过程。源表与库仅年代字段存在差异（在已比较字段中），坐标问题源表同样存在，详见 [元数据审核](./METADATA_AUDIT.md)。

### 4.4 当前尚缺的材料

- 正式 KO gene-family、pathway 丰度矩阵及参考注释版本。
- Kraken2/HUMAnN 参数与参考数据库版本；本批原文件哈希及数据发布版本已实现。
- 古 DNA 质量、污染/阴性对照、损伤特征、测序深度等质量信息。
- 数据公开许可、引用、原始年代解释及敏感遗址坐标公开范围。

“尚未找到”仅指本次核查的仓库与 EAAM 生产库/上传记录；没有搜索用户其他磁盘或其他项目，也不代表这些材料不存在。

## 5. 已经完成的工作与验证

- [x] PRD / Roadmap / Phase 0 报告进入 `docs/` 并受 Git 管理。
- [x] 生产弱口令拒绝启动、最小 CORS、登录限速和失败审计。
- [x] SQLite 主库/WAL/SHM 停止后续 Git 追踪，Docker 构建排除运行数据与环境文件。
- [x] 统一 Python 测试入口，修复同名测试模块/依赖覆盖冲突。
- [x] 前端升级 Next.js/ECharts/ESLint，并建立测试、lint/build、依赖审计 CI。
- [x] PR #1 合并及服务器代码对齐 `main`；部署过前后端镜像并通过 HTTP smoke test。
- [x] 生产持久化与重建恢复验收：8 月 27 日先发现不合格，后完成独立备份、外部目录迁移和两次重建验证。
- [x] 导入原子性及失败/重试回归测试；非法坐标导入/编辑阻断；后台一致性备份与在线恢复禁用。
- [x] 原始上传只读审核与私有逐行差异报告；随后按新指定的权威来源和确认规则进行受控替换。
- [x] 真实数据逐记录验证、字段溯源、统计分母/补零修正、动态筛选及页面/API 验收。
- [x] 正式 SQLite 基线、空库/旧库/真实库副本迁移、原值保全及容器恢复自动演练。
- [ ] Git 历史数据敏感性评估、管理会话加固、异机备份、完整依赖锁定与观测。

本轮实际验证：

- 最新服务器镜像中全套测试：101 passed；1 条 Starlette 依赖弃用警告及 2 条故意构造表达式索引漂移的反射警告；测试使用隔离库，不写生产数据。
- 本地模拟 CSV 内存校验：0 ERROR、1 WARNING（缺少 root/domain/unclassified，顶层总量检查被跳过）；未覆盖生产元数据校验。
- 本地库、容器内生产库和 8 月 26 日独立备份的 `quick_check` 均为 `ok`；这只是数据库结构一致性，不代表业务数据正确。
- 迁移代码 `595736c` 的 [CI](https://github.com/Xiang-Leo/EAAM/actions/runs/33178948620) 已通过，包含后端测试、前端 lint/build 和新增容器迁移/恢复任务；前端源码本轮未修改。
- 新版生产逐条核验 118 样品、17,782 taxa、419,912 丰度通过，公网首页显示相同计数；API 测试覆盖筛选、原始证据、Top Taxa、分布及中文矩阵导出。

## 6. 接下来按什么顺序做

| 顺序 | 工作包 | 完成标准 |
| --- | --- | --- |
| 已完成：P0-R1 | 活跃库保全、外部目录挂载、重建恢复；修复 PR #2 | 验收通过，PR 待审阅合并 |
| 已完成：P0-R2 | 导入原子性与失败/重试测试 | 构造错误时业务数据零变更；同一上传重导入不重复增加；跨上传内容去重仍待数据版本模型 |
| 已完成：P0-R3 本次接入 | 来源确认、受控修正、隔离导入和上线 | 全部坐标互换并保留原值；两条年代冲突未猜测修复；详情可追溯；精度与科学解释仍待补充 |
| Phase 1-A（部分完成） | 已完成 Alembic 基线、隔离升级和恢复演练；优先落地异机备份 | 需用户指定存储目的地及保留期；新 schema 变更按新 revision 与明确升级/恢复测试推进 |
| Phase 1-B（部分完成） | 已完成后端容器迁移/重建/恢复 CI；补充健康告警和结构化日志 | 扩展到完整 Compose/网关故障场景与发布权限门禁 |
| Phase 1-C | Python 依赖锁定及漏洞扫描、旧模块清理、管理服务/页面拆分、日志 | 干净环境可重复构建；单一类型源；关键流程与错误可定位 |
| Phase 2（部分完成） | 已完成本批版本/原值/计数校验与动态 facets；继续补充发布工作流和完整复现导出 | 多数据集生命周期、完整查询/软件版本清单、参数/参考库和科研统计评审 |
| Phase 3 | KO/pathway 研究者 API、Functional Explorer 与导出 | 真实数据完成“搜索→比较→样品→导出”验收 |
| Phase 4 | 可信地图、时间范围、不确定性、统计说明 | 精确/估算/缺失可区分；方法经科研评审 |
| Phase 5（按需） | PostgreSQL、持久任务队列、查询 DSL 与受约束 AI | 由规模、压测与真实任务触发；不是现在优先事项 |

横向未结风险：管理员 token 仍在 localStorage；限速仍为单进程内存实现；旧 Git 提交仍有数据库；后台导入任务不能可靠跨进程重启。它们应保留在工程/安全待办中，不能因 Phase 0 合并而自动关闭。

目前不要优先做：直接接 LLM、让模型生成执行 SQL、增加高级差异分析、直接切 PostgreSQL、把本地模拟库导入生产来填充空页面。

## 7. 需要项目负责人确认的材料

1. 两个西周样品的年代冲突如何科学解释？18 组坐标代表精准遗址还是地区中心？此次只执行了已批准的保守处理。
2. Kraken2 的运行参数、参考数据库版本、阴性对照/损伤/覆盖度，以及真实 KO/pathway 文件在哪里？
3. 哪些数据允许公开，是否包含未发表研究或敏感遗址位置？
4. 当前明确区分未测量与未检出；相对丰度以全部 fragments 为分母。后续跨批次/功能丰度的单位、零值和聚合口径仍须科研评审。
5. 可接受的生产维护窗口、备份保留期、数据丢失/恢复时间目标是什么？

## 8. 安全的重新接手方式

- 先读本文，再读 [PRD](./PRD.md)（需求与痛点）和 [Roadmap](./ROADMAP.md)（完整阶段门槛）。旧 PRD 的 2026-08-08 数字是历史本地样例基线。
- 本地可运行 `make test`；数据开发使用独立临时库。真实原件只读，逐行报告和数据库只放在 Git 外的私有位置。
- `scripts/generate_mock_data.py` 会写数据文件；`scripts/import_data.py` 含 drop/recreate；`scripts/import_to_db.py --reset` 会清库。不要对生产或仅有副本直接运行。
- 当前本地分支的历史 Phase 0 已合入 main；本轮保持分支不变，新代码与文档通过 PR #2 追踪，尚未自动合并。
- 服务器其他项目的资源清理已经另行处理，MAPLE 留待其自身项目部署；不要把那部分工作与 EAAM Phase 1 混在一起。
