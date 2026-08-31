# EAAM Database (East Asian Ancient Microbiome)

## 1. 项目简介
EAAM (East Asian Ancient Microbiome) 研究数据库是一个专为展示和分析**东亚古微生物组（East Asian Ancient Microbiome）**数据而设计的综合性分析平台。项目结合了现代前后端技术与数据处理流水线，旨在让科研人员和考古学家能够直观地在宏观时间尺度（朝代）、地理空间尺度（省份/大区）以及人类行为尺度（生业模式）下，探索古代微生物群落的时空演化。

## 2. MVP 功能
当前版本（MVP，Minimum Viable Product）已实现以下核心功能：
- **数据自动化清洗与导入**：支持将宽表格式的 Kraken2 原始分析结果自动化转化为适合关系型数据库的长表，并进行自动验证与导入。
- **全局大盘监控**：直观展示数据库收录的古代样品数、分类单元数，以及跨朝代、跨地域的宏观分布柱状图。
- **样品追踪与检索**：支持对所有入库样品的四维联合筛选（朝代、省份、性别、生业模式），并可一键钻取具体样品的专属微生物丰度组成。
- **Top Taxa 跨组探索**：允许用户在指定过滤条件下，查看某种级别（如属级、种级）下最具有优势的微生物类群。
- **特定物种深度分布**：提供向导式的查询能力，深入剖析某一特定微生物在各个朝代、地区的组间丰度差异。
- **基于规则引擎的 AI Agent 雏形**：解析自然语言查询意图并自动推断关联的数据端点。

---

## 3. 数据输入格式
真实研究数据以用户指定的 `metadata.xlsx`、`kraken_raw/`、`tsv_long/` 为准，已核验并上线：**118 样品、17,782 taxa、419,912 条分类丰度**。原件不进入 Git，样品处理可追溯；规则、统计摘要与发布记录见 [真实数据说明](docs/AUTHORITATIVE_DATA.md)。不要把下面的模拟文件/旧转换流程直接用于本批正式数据。

仓库用于开发演示的旧输入文件存放在 `data/raw/`：
1. **`samples.csv`**: 样品的 Meta 数据（元数据）。
2. **`kraken2_raw.tsv`**: 生物信息分析流水线产出的 Kraken2 宽表数据。

## 4. `samples.csv` 字段说明
| 字段名 | 说明 |
|---|---|
| `sample_id` | 样品的唯一编号，**必须与 Kraken2 数据中的样本前缀保持一致**（例如：GX_Tang_1）。 |
| `province` | 发掘省份（如：Shaanxi, Henan）。 |
| `region` | 所属大区（如：North, Northwest）。 |
| `dynasty` | 所属历史朝代（如：Tang, Han, Ming）。 |
| `period` | 更详细的历史时期阶段标识。 |
| `estimated_year` | 估算的绝对年代（通常结合碳十四测年数据）。 |
| `sex` | 性别判定（`M`, `F`, `Unknown`）。 |
| `subsistence_pattern`| 人群的生业模式（如：Agriculture 农业, Pastoralism 畜牧业, Foraging 采集）。 |
| `site_name` | 考古遗址名称。 |
| `latitude` / `longitude` | 遗址经纬度坐标。 |
| `source` | 样本来源或参考文献引用。 |

## 5. `kraken2_raw.tsv` 字段说明
Kraken2 产出的宽表。对于每一个样品会有两列，以 `_all` 和 `_lvl` 结尾：
| 字段名 | 说明 |
|---|---|
| `{sample_id}_all` | 该样品在该分类节点（Clade）下及其所有子节点累计比对上的 Reads 绝对数量。 |
| `{sample_id}_lvl` | 该样品**仅**精确比对到该分类节点（Level/Taxon）的 Reads 绝对数量。 |
| `lvl_type` | 分类层级缩写（U: Unclassified, R: Root, D: Domain, P: Phylum, C: Class, O: Order, F: Family, G: Genus, S: Species）。 |
| `taxid` | NCBI 分类数据库的全局唯一 Tax ID。 |
| `name` | 该分类节点的科学名称（Taxon Name）。 |

---

## 6. 数据处理流程
数据必须经过以下脚本的依次处理才能送入后端数据库使用：

1. **`convert_kraken2_to_long.py` (宽表转长表)**
   ```bash
   python scripts/convert_kraken2_to_long.py
   ```
   **功能**：自动读取 `data/raw/kraken2_raw.tsv`，识别所有的 `_all` 和 `_lvl` 样品列，并将其透视为长表格式（一行代表一个 Sample × Taxon）。自动计算相对丰度（`relative_abundance_all` 和 `relative_abundance_lvl`）。

2. **`validate_data.py` (数据一致性校验)**
   ```bash
   python scripts/validate_data.py --samples data/raw/samples.csv --abundance data/processed/taxonomy_abundance_long.csv
   ```
   **功能**：检查样品字典与丰度表中的 `sample_id` 是否可以无缝对应，同时验证相对丰度是否收敛于 `[0, 1]`。检查结果将输出至 `data/processed/validation_report.txt`。

3. **`import_to_db.py` (入库脚本)**
   ```bash
   python scripts/import_to_db.py
   ```
   **功能**：将验证通过的长表数据与样品 Meta 数据导入本地开发 SQLite 数据库，并在终端显示导入量统计。仓库文件是模拟数据，不要导入生产。`--reset` 会清除原数据，仅可在可丢弃的开发库中明确使用。

---

## 7. 后端启动方式
后端服务采用 Python + FastAPI 构建：
```bash
cd backend
# 激活虚拟环境 (可选)
python -m venv .venv
source .venv/bin/activate
# 安装依赖
pip install -r requirements.txt
# 启动热重载开发服务器
uvicorn app.main:app --reload
```
API 服务将运行在 `http://localhost:8000`。
你可以在 `http://localhost:8000/docs` 访问全自动生成的 Swagger 交互式文档。

## 8. 前端启动方式
前端采用 Next.js 16 + React + Tailwind CSS 构建，需要 Node.js 20.9 或更高版本：
```bash
cd frontend
# 安装 Node.js 依赖
npm install
# 启动本地开发服务器
npm run dev
```
网站将运行在 `http://localhost:3000`。

## 9. Docker 启动方式
生产运行数据必须保存在 Git 工作区之外；升级前先做一致性备份。首次部署流程如下：
```bash
# 根目录下执行。先复制配置并设置唯一的强管理员密码。
cp .env.example .env
# 可用 openssl rand -base64 32 生成密码，再填入 .env 的 ADMIN_PASSWORD。
# 同时设置 EAAM_STATE_DIR，例如 /home/xiangxiang/eaam-state。
# 预先准备其 database/、uploads/ 目录，并将已验证的正式数据库恢复为
# database/ancient_calculus.db；不要把模拟库当作生产数据。
python scripts/check_persistence.py --state-dir /home/xiangxiang/eaam-state
python scripts/check_schema.py --database /home/xiangxiang/eaam-state/database/ancient_calculus.db
docker compose config --quiet
docker compose up -d --build --wait
```
若 `ADMIN_PASSWORD` 为空、仍为 `change-me` 或少于 12 个字符，production 配置会拒绝启动。

执行完毕后：
- 前端页面：`http://localhost:9039`
- 后端 API：默认不发布宿主机端口，只能由前端容器通过 `http://backend:8000` 访问

前端默认通过同源 `/api/*` 访问接口，并由 Next.js 容器代理到后端容器
`http://backend:8000`。默认只绑定宿主机回环地址 `127.0.0.1:9039`。公网部署应在前端
增加 HTTPS 反向代理；确需直接绑定所有网卡时，在 `.env` 中设置
`FRONTEND_BIND_ADDRESS=0.0.0.0`，并同时配置防火墙。不要把内部后端地址写入
`NEXT_PUBLIC_API_BASE_URL`，默认保持该值为空。

Docker 后端将 `${EAAM_STATE_DIR}/database` 整个目录挂载到 `/app/state`，数据库为
`/app/state/ancient_calculus.db`，WAL/SHM 与主库保存在同一持久目录；上传目录也迁出 Git。
Compose 不自动创建缺失的挂载目录，production 在数据库缺失、为空、损坏、无核心表或
已取消链接时拒绝启动。生产启动还要求已迁移至当前 Alembic 版本且结构匹配，不再自动改表。
`/health/ready` 检查持久文件、迁移版本与数据库查询，前端等待后端健康后启动。
发布前必须运行上述宿主机预检，它还会拒绝将状态目录放在任何 Git 工作区内。
新的空环境需要经过审核的数据库初始化/迁移，不能通过启动应用静默生成空生产库。
首次初始化或升级先通过 [正式迁移流程](docs/SCHEMA_MIGRATIONS.md) 生成新的已验证数据库，再在停写窗口切换；不要对在线库运行 stamp/ALTER。
备份、恢复与验收步骤见 [持久化修复与运维手册](docs/PERSISTENCE_RECOVERY.md)。

### 管理员后台（第一期）

后台入口：

- 页面：`/admin`
- API：`/api/admin/*`

部署前请在 `.env` 中设置管理员账号密码：

```bash
ADMIN_USERNAME=admin
ADMIN_PASSWORD=请替换为唯一且至少12字符的强密码
```

生产环境的 CORS 来源必须通过 JSON 数组显式配置；同源代理部署保持
`CORS_ORIGINS=[]` 即可。例如仅允许独立前端域名时使用
`CORS_ORIGINS=["https://eaam.example.org"]`。系统不允许 credentials 与通配符 `*` 同时启用。

后台第一期支持：

- 管理员登录
- 上传 CSV / TSV
- 触发样品 metadata、KO gene family、pathway 文件导入
- 查看导入任务状态
- 下载导入日志和错误报告

后台第二期支持：

- 查看当前数据库统计
- 创建 SQLite 数据库备份
- 下载数据库备份
- 从备份恢复数据库
- 删除某次 KO / pathway 功能丰度导入的数据

上传文件和导入报告保存在 `${EAAM_STATE_DIR}/uploads`，容器内仍为 `/app/uploads`。
数据库目录挂载保证主库及 WAL/SHM 一起持久化，不再依赖仓库内单个文件的 inode。
后台备份目录为 `${EAAM_STATE_DIR}/uploads/backups`；后台与 CLI 共用 SQLite online backup，
校验全部表内容、完整性和外键。后台同时生成私有 `.db.manifest.json`，记录哈希、行数与版本信息。
**在线恢复接口已禁用（409），页面不提供覆盖恢复按钮。** 恢复必须在维护窗口停写后，
先验证隔离副本，再切换独立状态目录。手册中的 `scripts/backup_sqlite.py` 可用于独立目录备份；
还需建立异机备份，后台本机快照不能覆盖整机故障。
若切换到 PostgreSQL，应改用 `pg_dump` / `pg_restore` 工作流。

### 测试与发布检查

根目录执行：

```bash
# 全部后端与数据脚本测试
make test

# 后端测试 + 前端 lint/build（前端依赖需先 npm ci）
make verify
```

GitHub Actions 会在 push 和 pull request 时执行相同的后端测试及前端 lint/build。

### 数据与 Git 安全

SQLite 主库、WAL/SHM 和环境变量文件均不得提交。当前改动只停止这些文件继续被 Git
追踪，并不会清除历史提交中的副本。若数据库包含真实、受限或未发表数据，仓库维护者
必须另行评估历史重写、访问令牌轮换和仓库重新分发；未经协同不要直接重写共享历史。

后台第三期支持：

- 在网页中编辑样品 metadata
- 上传文件导入前预览表头、样例行和基础校验结果
- 为导入配置关键字段映射，例如把原始 `Gene` 列映射为 `feature_id`
- 创建多个管理员账号
- 查看管理员审计日志

---

## 10. API 列表
所有接口均基于 RESTful 风格挂载于 `/api` 路由组下：
- `GET /api/summary`：获取数据库宏观统计与图表聚合数据。
- `GET /api/samples`：分页获取所有样品列表（支持跨字段组合查询）。
- `GET /api/samples/{sample_id}`：获取单个样品的历史和考古属性。
- `GET /api/samples/{sample_id}/taxa`：查询单个样品内相对丰度排名前 N 的微生物（支持按界门纲目科属种过滤）。
- `GET /api/taxa/search?q={name}`：按名称模糊匹配并搜索分类单元。
- `GET /api/taxa/top`：在大范围样品集合内（如唐代所有的农业人群），挖掘总体平均丰度最高的 Top 微生物群落。
- `GET /api/taxa/{taxid}/distribution`：透视某一种微生物在不同朝代/省份/大区间的分布数据，并携带均值、极值等信息。
- `POST /api/ai/query`：接收自然语言查询，返回基于意图解析的查询计划（Query Plan）。

## 11. 前端页面列表
- **Dashboard (`/`)**: 宏观统计大盘，全方面感知数据库中的数据结构，附带快速探索入口。
- **Samples (`/samples`)**: 支持多条件联查的综合样品浏览器。
- **Sample Detail (`/samples/[sample_id]`)**: 特定样品的详细档案与微生物组成图谱（柱状图交互）。
- **Taxa Explorer (`/taxa`)**: 跨组宏基因组群落探索页面，用于找寻不同人群组合中的优势菌。
- **Taxon Distribution (`/taxa/distribution`)**: 动态交叉透视分析工具，可三步查明任意 Taxon 的跨维度富集差异。
- **AI Query MVP (`/ai-query`)**: 自然语言处理中心（当前处于占位演示阶段）。

---

## 12. 后续扩展计划
EAAM 项目具有极高的扩展性，未来计划支持以下增强功能：
1. **Function Abundance（功能基因丰度）**：在现有物种丰度体系外，增加对古代结石宏基因组的功能潜力分析。
2. **通用的生化注释库**：支持整合 KEGG, eggNOG, HUMAnN 等国际通用数据库的数据比对结果和通路映射。
3. **Map Visualization（地图可视化）**：由于具备 `latitude/longitude` 字段，后续版本将集成 GeoJSON 将样品在地图上进行空间投影分析。
4. **Timeline Visualization（时间轴可视化）**：依托 `estimated_year` 进行时间序列维度的滑动趋势图展示。
5. **受约束的 AI Query**：先建立白名单查询 DSL、评测集与审计机制，再评估接入大模型；模型不得直接生成并执行 SQL，也不应把生成内容当作科研结论。

---

## 13. 常见问题 (FAQ)

### `sample_id` 在 Meta 表和 Kraken2 宽表中不一致怎么办？
**答：** 这是一个极其常见的问题。由于测序上下机的批次原因，生信人员交付的原始 Kraken2 数据列名可能带有后缀（如 `GX_Tang_1_S1_L001_all`）。`convert_kraken2_to_long.py` 的作用是从前缀提取匹配名称，你需要根据具体情况微调 `convert_kraken2_to_long.py` 中的正则表达式和提取逻辑，以确保最后输出长表时的 ID 能够命中 `samples.csv` 中的 `sample_id`。

### 为什么某个样品所有物种的 relative_abundance 总和加起来不等于 1（或 100%）？
**答：**
1. 请检查计算相对丰度时的分母选取。目前系统默认以该样品在 `root` 节点的 reads_all 数值作为总体分母。
2. 有一部分 reads 被标记为 `unclassified`，如果你在下游筛选时剔除了 `Unclassified`，物种层面的累加值自然不会达到 100%。

### Kraken2 表格中 `_all` 和 `_lvl` 的核心区别是什么？
**答：**
- **`_all`（Clade reads）**：指该片段不仅匹配了当前节点，还可能匹配到了该节点的**任何子孙节点**。因此对于门、纲、目这些上级分类单元，`_all` 丰度总是显著高于 `_lvl`。我们在本项目图表中默认呈现 `relative_abundance_all`。
- **`_lvl`（Taxon reads）**：指该片段被 Kraken2 算法**严格判定并止步于**当前的层级，无法进一步细分到更具体的子节点。对于底层的种级（Species），`_all` 与 `_lvl` 往往相等。
