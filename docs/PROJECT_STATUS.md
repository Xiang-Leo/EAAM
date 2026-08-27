# EAAM 现状与下一步：重新接手从这里开始

> 核对日期：2026-08-27（北京时间）
> 当前分支：`codex/phase0-risk-blocking`；修复提交 `bd98fbd`、`9a1f106`、`9620112`
> 修复已提交至 [PR #2](https://github.com/Xiang-Leo/EAAM/pull/2)，尚未合并；生产发布证据见 [运维手册](./PERSISTENCE_RECOVERY.md)。[PR #1](https://github.com/Xiang-Leo/EAAM/pull/1) 为此前已合并的初始 Phase 0。
> 范围：先只读盘点，随后经授权修复生产持久化；保留全部业务数据，不修正坐标/年代、不导入模拟数据。

## 1. 一分钟回顾

EAAM 是东亚古微生物组的样品检索、分类丰度探索、可视化与数据维护平台。

**本日新增：用户已指定并找到正式数据**。主项目目录中的 `metadata.xlsx`、`kraken_raw/` 与 `tsv_long/` 已核验：118 个匹配样品、17,782 个分类单元、419,912 条丰度记录。当前 worktree 不含这些原件。详见 [真实数据盘点与导入方案](./AUTHORITATIVE_DATA.md)；经纬度与年代冲突处理待确认，**尚未替换生产数据库**。下文的生产快照仍是导入前状态。

- 已有前后端、样品/Taxon 查询、CSV 导出、管理员上传/导入/审计等原型。
- Phase 0 安全与测试基线已经实施、合并并上线，不需要重新做一遍。
- 生产只有 **118 个样品的元数据**，分类和功能丰度表均为 **0 条**。
- 本地 **50 个样品、100 个 Taxa、2,485 条分类丰度**是 `Mock Data`，不是生产科研数据。
- `samples/` 是 **3 个样品的上传模板**，不是完整 KO/pathway 数据集。
- 2026-08-27 发现的持久化风险与导入部分写入缺陷已修复；后台备份改用一致性快照，在线覆盖恢复已阻断。元数据完成只读审核，科研修正与异机备份仍需确认。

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
| 首页总览 | 样品、Taxon、丰度统计；朝代/省份分布；地图 | 数据坐标质量尚未通过，地图不能作为可靠遗址位置依据 |
| 样品浏览 | 多维筛选、分页、详情、样品 Top Taxa | 筛选选项仍有硬编码，生产无丰度可展示 |
| 分类探索 | Taxon 搜索、集合 Top Taxa、单 Taxon 分组分布 | 查询代码已存在，不代表正式分类数据已经入库 |
| 导出 | 分类丰度矩阵/长表 CSV | 没有完整数据版本、处理参数和可复现清单 |
| 管理后台 | 登录、上传/预览/字段映射、元数据及 KO/pathway 导入、任务日志、样品编辑、管理员与审计；导入数据/任务/审计原子提交 | 跨进程任务恢复、权限分层和大文件流程仍需加固 |
| 备份恢复 | 后台与 CLI 共用 verified online backup；隔离恢复与重建演练；在线覆盖恢复接口已禁用 | 定时异机备份、自动恢复门禁及完整维护恢复工具未完成 |
| 功能组学 | FunctionalFeature/FunctionalAbundance 模型、导入逻辑、导入数据删除 | 无研究者 KO/pathway 搜索、比较、详情和导出闭环 |
| AI 查询 | 规则匹配和建议查询计划 | 是占位原型，未接入真正的 LLM 查询执行 |
| 工程基线 | `make test`、前端 lint/build、GitHub Actions、前端依赖审计；readiness、Compose healthcheck/重启策略 | 正式迁移、容器/恢复 CI 和完整观测尚缺 |

技术栈：Next.js 16.3.0 / React 18 / TypeScript / ECharts 6.1.0；FastAPI / SQLAlchemy / pandas；单机 SQLite；Docker Compose + Nginx。尚未完成生产 PostgreSQL 迁移。

主要入口：

- 后端：`backend/app/main.py`、`backend/app/api/routers/`、`backend/app/services/`。
- 前端：`frontend/src/app/`；实际使用的 API 类型在 `frontend/src/types/api.ts`。
- 数据工具：`scripts/convert_kraken2_to_long.py`、`scripts/validate_data.py`、`scripts/import_to_db.py`。
- 旧版 `backend/app/models.py`、`schemas.py`、`api/endpoints.py`、`frontend/types/api.ts` 和 `scripts/import_data.py` 仍待治理，避免与现行实现混用。

## 4. 我们到底有哪些数据

### 4.1 三类数据不能混用

| 数据类别 | 位置 | 实测数量 | 用途与限制 |
| --- | --- | --- | --- |
| 本地模拟样品 | `data/raw/samples.csv` | 50 行、12 列；5 个朝代、5 个省份；ID 为 `SAMP_001` 等 | `source=Mock Data`，用于开发、测试、演示 |
| 本地模拟 Kraken2 宽表 | `data/raw/kraken2_raw.tsv` | 100 行、107 列；50 个样品各有 `_all`/`_lvl` 读数列 | 100 个模拟 Taxon，不是正式测序分析结果 |
| 转换后的模拟分类丰度 | `data/processed/taxonomy_abundance_long.csv` | 2,485 行、9 列；覆盖上述 50 个样品和 100 个 Taxa | 开发用长表；不是另一批样品 |
| 本地 SQLite | `backend/ancient_calculus.db`（已忽略） | 50 samples / 100 taxa / 2,485 taxonomy_abundance；只有这 3 张表 | 当前工作区保留的模拟运行库，不随 Git 分发，不是生产备份 |
| 生产元数据 | 正在运行的 EAAM 后端数据库 | 118 samples，12 个朝代，10 个省份；无 `SAMP_` 样品 | 是另一套服务器数据；来源、许可和质量仍需确认，持久化见第 2 节 |
| 生产原始上传 | 后端上传目录与上传记录 | 2 条 samples 上传记录，合计记录大小 44,622 字节；目前找到 1 份 22,311 字节、118 行、17 列元数据文件 | 可按 GB18030 解码，不能当作 UTF-8 直接读取；第 1 条记录原路径及 uploads 内同名文件未找到 |
| 上传格式示例 | `samples/` | 3 个样品、5 行 KO、5 行 pathway 等 | 模板数据，含示例来源/DOI/链接；不能证明已有正式功能数据 |

`data/samples.csv` 与 `data/raw/samples.csv` SHA-256 完全一致；两处 `kraken2_raw.tsv` 也完全一致，**不能重复计为两套数据**。

`data/`、`samples/` 中列出的 CSV/TSV 均受 Git 追踪；运行 SQLite/WAL/SHM 和 uploads 不受 Git 追踪。新克隆仓库不会自动获得本地数据库或生产上传文件。

### 4.2 模板目录具体有什么

| 文件 | 内容 |
| --- | --- |
| `samples/samples_metadata.csv` | 3 行、17 列，样品 ID：`JS_Ming_3`、`HN_WestZhou_2`、`GS_WestZhou_4` |
| `samples/functional_genefamilies_ko_relab_unstratified.tsv` | 5 个 KO 特征 × 3 个样品，共 15 个丰度单元格 |
| `samples/functional_pathabundance_relab_stratified.tsv` | 5 个“pathway × stratification”行 × 3 个样品；只有 3 个不同 pathway ID，不是 5 个独立 pathway |
| `samples/dataset_manifest.csv` | 3 条示例数据集描述；不是已经实现的数据集发布系统 |
| `samples/feature_links.csv` | 5 条示例跳转关系；尚无专门的导入/查询闭环 |

模板中 `display_name`、`publication_title`、`doi`、`notes` 等列不等于现行 Sample 模型均有对应存储字段；不要假设上传后所有列都会保留。现行样品导入会优先把 `source_url` 写入 `source`。

### 4.3 生产数据库快照（2026-08-27）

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

### 4.4 当前尚未找到/确认的数据

- 与生产 118 个样品匹配的正式 Kraken2 分类读数/丰度表。
- 正式 KO gene-family、pathway 丰度矩阵及参考注释版本。
- 可追溯的数据集版本、原文件哈希、Kraken2/HUMAnN 参数与数据库版本。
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
- [x] 原始上传只读审核与私有逐行差异报告；未自动修正科研数据。
- [ ] Git 历史数据敏感性评估、管理会话加固、正式迁移与自动恢复演练。

本轮实际验证：

- 最新 `make test`：54 passed；仍有既有 `datetime.utcnow()` 弃用警告；使用隔离测试库，不写生产数据。
- 本地模拟 CSV 内存校验：0 ERROR、1 WARNING（缺少 root/domain/unclassified，顶层总量检查被跳过）；未覆盖生产元数据校验。
- 本地库、容器内生产库和 8 月 26 日独立备份的 `quick_check` 均为 `ok`；这只是数据库结构一致性，不代表业务数据正确。
- 最新修复 `9620112` 的 [CI](https://github.com/Xiang-Leo/EAAM/actions/runs/33048158383) 已通过后端测试、前端依赖审计、lint/build；本地前端构建也通过（lint 0 error、25 条既有 warning）。
- 修复后宿主机持久文件、容器目录挂载和 readiness 正常；生产全部表内容与最终备份一致，公网 `/api/summary` 返回 118/0/0。

## 6. 接下来按什么顺序做

| 顺序 | 工作包 | 完成标准 |
| --- | --- | --- |
| 已完成：P0-R1 | 活跃库保全、外部目录挂载、重建恢复；修复 PR #2 | 验收通过，PR 待审阅合并 |
| 已完成：P0-R2 | 导入原子性与失败/重试测试 | 构造错误时业务数据零变更；同一上传重导入不重复增加；跨上传内容去重仍待数据版本模型 |
| 待确认：P0-R3 | 已完成原文件/库只读审核和异常坐标写入阻断 | 私有逐行差异报告已生成；权威来源、坐标修正和年代口径待负责人确认 |
| Phase 1-A | Alembic、异机备份和自动恢复 | 后台/CLI 已共用 online backup；继续完善迁移、备份保留策略和停写恢复流程 |
| Phase 1-B | 容器/恢复 CI、健康告警、结构化日志 | readiness、healthcheck/重启策略已完成；将缺失挂载和恢复场景纳入自动发布门禁 |
| Phase 1-C | Python 依赖锁定及漏洞扫描、旧模块清理、管理服务/页面拆分、日志 | 干净环境可重复构建；单一类型源；关键流程与错误可定位 |
| Phase 2 | 正式数据文件确认、版本/来源、校验、动态 facets、可复现导出 | 公开结果能追到源文件/版本；新筛选值无需改前端；科研口径获确认 |
| Phase 3 | KO/pathway 研究者 API、Functional Explorer 与导出 | 真实数据完成“搜索→比较→样品→导出”验收 |
| Phase 4 | 可信地图、时间范围、不确定性、统计说明 | 精确/估算/缺失可区分；方法经科研评审 |
| Phase 5（按需） | PostgreSQL、持久任务队列、查询 DSL 与受约束 AI | 由规模、压测与真实任务触发；不是现在优先事项 |

横向未结风险：管理员 token 仍在 localStorage；限速仍为单进程内存实现；旧 Git 提交仍有数据库；后台导入任务不能可靠跨进程重启。它们应保留在工程/安全待办中，不能因 Phase 0 合并而自动关闭。

目前不要优先做：直接接 LLM、让模型生成执行 SQL、增加高级差异分析、直接切 PostgreSQL、把本地模拟库导入生产来填充空页面。

## 7. 需要项目负责人确认的材料

1. 118 个生产样品的权威元数据来源与正确经纬度/年代列是什么？保留的上传文件是否为最新版？
2. 正式 Kraken2、KO、pathway 文件现在由谁保管、规模多大、样品 ID 能否匹配这 118 个样品？
3. 哪些数据允许公开，是否包含未发表研究或敏感遗址位置？
4. 缺失、未测量、未检出与 0 的定义是什么？`samples/README.md` 的“缺失填 0”只能视为模板说明，不能替代科研口径决策。
5. 可接受的生产维护窗口、备份保留期、数据丢失/恢复时间目标是什么？

## 8. 安全的重新接手方式

- 先读本文，再读 [PRD](./PRD.md)（需求与痛点）和 [Roadmap](./ROADMAP.md)（完整阶段门槛）。旧 PRD 的 2026-08-08 数字是历史本地样例基线。
- 本地可运行 `make test`；数据开发必须使用独立临时库和模拟文件。
- `scripts/generate_mock_data.py` 会写数据文件；`scripts/import_data.py` 含 drop/recreate；`scripts/import_to_db.py --reset` 会清库。不要对生产或仅有副本直接运行。
- 当前本地分支的历史 Phase 0 已合入 main；本轮保持分支不变，新代码与文档通过 PR #2 追踪，尚未自动合并。
- 服务器其他项目的资源清理已经另行处理，MAPLE 留待其自身项目部署；不要把那部分工作与 EAAM Phase 1 混在一起。
