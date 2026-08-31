# 真实数据盘点、处理规则与发布记录

> 核对日期：2026-08-27。状态：**用户已确认处理规则；真实数据已替换生产科研数据并上线，逐条核验通过**。
> 本文是数据实测摘要，不是分类结果的生物学真实性认证。

## 1. 唯一权威来源与样品范围

用户指定 `data/metadata.xlsx`、`data/kraken_raw/`、`data/tsv_long/` 为真实数据。
这三项实际位于主项目目录 `/Users/xiangli/Desktop/project/EAAM/data`，不在当前 Codex Git worktree 中。
当前 worktree 与服务器仓库中的 `samples.csv`、`kraken2_raw.tsv` 等仍是旧模拟文件，不能用于此次替换。

| 文件或工作表 | 实测内容 | 本次用途 |
| --- | --- | --- |
| metadata.xlsx / Sheet2 | 118 行、13 列、118 个唯一 sample_id | 正式入库清单及结构化元数据的主来源 |
| metadata.xlsx / Sheet1 | 133 行、7 列、132 个唯一 Name | 补充原始标签、性别判断方法、完整年代描述、地点；按 ID 关联，不按行号关联 |
| metadata.xlsx / Sheet3 | 无样品 ID 的年代辅助列 | 原件保留，不独立关联或作为覆盖依据 |
| kraken_raw/*.report | 118 份、419,912 条样品×分类单元记录 | 分类计数的主来源，保留 clade 与 direct counts |
| kraken_raw/combined.tsv | 17,782 行分类单元、118 组计数列 | 原始报告合并结果；逐项校验通过 |
| tsv_long/combined.tsv | 与上项 SHA-256 完全一致 | 同一份数据的副本，不能重复导入 |
| tsv_long/all_levels_abundance_matrix.csv | 17,782 行 × 118 样品，另有 3 列分类信息 | 实际是 clade **计数宽矩阵**，不是相对丰度，也不是长表 |

Sheet2、报告文件名、合并表样品别名和矩阵列名的样品集合完全相同，没有孤立丰度样品。
Sheet1 比入库清单多 14 个唯一 ID，另有 1 条重复记录；不是 15 个新测序样品。
这些参考记录保留在原件中，不凭空为其生成丰度数据。

## 2. 数据能告诉我们什么

### 样品构成

- 10 个省级地区、6 个大区、12 个历史类别、4 个时期、28 个遗址名称。
- 省级分布：河南 38、山东 21、江苏 14、陕西 13、贵州 10、新疆 8、甘肃 6、广西 5、湖北 2、山西 1。
- 时期：中古 41、上古 35、近古 27、新石器 15。
- 性别：male 43、female 40、unknown 35；不能把 unknown 当作已判定类别。
- 生业：Agriculture 89、hunter gatherer 15、nomadic 6、unknown 8。
- Sheet2 的来源列全部为 `Genomics, Chinese Academy of Sciences (PRJCA059725)`。这是文件中的来源声明，尚未独立核验发布许可、参考库及分析参数。
- 样品分组明显不均衡；现阶段适合描述性筛选、分布展示和探索，不应直接给出因果或显著性结论。

### 测序分类概况

| 指标 | 数量 |
| --- | ---: |
| 总 fragments（报告的计数单位） | 750,219,363 |
| 已分类 fragments（root clade） | 26,149,298 |
| 未分类 fragments | 724,070,065 |
| 汇总已分类比例 | 3.4856% |
| 样品已分类比例中位数 | 3.3341% |
| 样品已分类比例范围 | 0.3318%–14.2223% |
| 单样品总 fragments 范围 | 70,143–19,051,273 |
| 全部分类单元 | 17,782 |
| 种级 S / 属级 G | 11,323 / 2,468 |
| 门 P / 纲 C / 目 O / 科 F | 68 / 136 / 291 / 674 |

报告中的 fragments 可能是单条 reads 或 paired-end read pairs；未拿到运行命令，不能把该总数直接称为独立双端 reads 数。
`reads_all` 是包含子节点的计数，不可跨分类层级累加。原始 rank 如 R2、G1、S1 应保留，不能将所有非标准层级一律压成 domain/species。[Kraken 2 官方格式说明](https://github.com/DerrickWood/kraken2/blob/master/docs/MANUAL.markdown#sample-report-output-format)

按每个样品的 `clade / (root + unclassified)` 计算、对全部 118 样品等权平均，前五个种级标签为：

| 原始分类名称 | 平均占全部 fragments 比例 | 检出样品 |
| --- | ---: | ---: |
| Olsenella sp. oral taxon 807 | 0.6871% | 118/118 |
| Actinomyces sp. oral taxon 414 | 0.5997% | 118/118 |
| Arachnia propionica | 0.3577% | 118/118 |
| Desulfobulbus oralis | 0.3030% | 118/118 |
| Fretibacterium fastidiosum | 0.1105% | 117/118 |

这只是现有分类输出的描述性排名。检出不等于古代来源鉴定、活体定殖、致病或污染结论；还缺少阴性对照、损伤模式、覆盖度、数据库版本及质量控制信息。
未分类比例高也不能单独解释为污染率或测序失败。

## 3. 导入前必须明确的质量问题

### 3.1 整列经纬度表头颠倒——用户已确认互换

Sheet2 的 `latitude` 范围 86.150969–119.946973，`longitude` 范围 23.75056–42.947613；115 个原始 latitude 越界。
另 3 个新疆样品的原始 latitude 数字虽在 ±90 内，也符合整列颠倒模式，不能只交换 115 行。

已按用户确认**整列互换**，同时保存原始值、处理规则与源文件哈希；不修改 XLSX 原件。
互换仅解决列定义，不证明坐标是精准发掘点：118 个样品只有 18 组坐标，少于 28 个遗址名称，位置精度仍需核实。

### 3.2 Sheet1 的重复样品与性别冲突

`SD_Han_13` 在 Sheet1 中出现两次，原始标签、性别判断方法和性别不同；Sheet2 只有一条 female。
已以 Sheet2 的 female 为主保留该样品，标记参考表冲突；两个原始标签都保留在证据中，不任选一个标签覆盖，也不复制为两个样品。

### 3.3 两个样品的年代单位疑点

`HN_WestZhou_2`、`HN_WestZhou_3` 在 Sheet2 写 `1100BP`，Sheet1 描述却为 `1100–771 BC`。
不能把 1100BP 直接改成 1100BC，也不能不加提示地用于西周年代统计。

已保留所有原始年代文本，将这两个样品的规范化时间设为 NULL、标为待确认并排除规范化时间统计；其它 BP 值采用 `1950 − BP`，仅为显示转换，不等于放射性碳校准。
不要把 Sheet2 选定的单点当成原始完整年代范围；Sheet1 中的范围、±误差与考古断代标记应另存。

### 3.4 矩阵有一个名称截断，但计数完全一致

`taxid=1249667`、`rank=S1` 的原名是 `Burkholderia thailandensis USAMRU Malaysia #20`，CSV 中丢失了 `#20`。
按 rank + taxid 对齐后，矩阵的 **2,098,276 个计数全部一致**；合并表的 **4,196,552 个计数全部一致**。
已以原始报告的完整名称入库，矩阵只作校验，避免产生两个“不同菌株”。

### 3.5 旧程序的适配问题与本次修复

- 旧转换脚本把 root 当总量，实际 root 只含已分类部分；若以此作分母，未分类项可大于 100%，也会改变所有图表口径。
- 真实合并表使用 `#S1` 别名映射和 `#perc` 表头；旧脚本默认普通 TSV 表头和样品全名列，不能直接读取。
- 旧 `get_top_taxa` 仅对有记录的样品求均值/中位数，而单 Taxon 分布按所有样品补零；本次已统一为有分类测量的样品集合，未检出补零，无测量不当成零。
- 前端旧 Tang/Henan/M/F 模拟筛选项已替换为数据库返回的动态选项。
- 已增加 `DatasetRelease` / `SampleEvidence`，保存原始编号、性别判定方法、完整年代和修正证据。
- `scripts/import_to_db.py --reset` 会删除全部已注册表，不能用于保留管理员、审计与备份历史的生产替换。

本批使用新的 `stage_authoritative_import.py`，不调用旧模拟数据转换或 reset 流程。

## 4. 确认后的执行顺序与验收门槛

1. 确认第 3 节的字段处理规则；Sheet2 为主表，报告为计数主表，派生表不重复导入。
2. 实现带源文件哈希、严格 ID/计数校验及事务边界的替换导入工具；保留完整原始元数据、QC 和处理规则。
3. 修复总量分母、补零统计、动态筛选、样品详情和数据质量提示；功能丰度保持空，不用示例 KO/pathway 补齐。
4. 为生产库创建并验证一致性备份；以备份建立隔离库。仅替换 samples、taxa、taxonomy_abundance、functional_features、functional_abundance 中的科研内容；账号、会话、上传/任务历史、审计和备份记录保留。
5. 隔离库验收：118 samples、17,782 taxa、419,912 abundance；所有 ID/计数与源报告一致；无外键错误；原始字段可追溯；确认坐标后 118 个坐标合法，年代冲突有提示；搜索、筛选、样品图表、Top Taxa、分组及导出相符。
6. 停止写入、再次备份，按维护发布流程替换生产科研数据并更新镜像；验证公网网站、宿主机持久化和重启后计数，保留回滚库与旧镜像。
7. 更新 PR、部署记录和 Roadmap。未完成上述验收前，不宣称“导入完成”或“项目全部完成”。

## 5. 复核与来源指纹

用户已同意：全部坐标交换、两个年代冲突只保留原文并排除规范化时间统计、`SD_Han_13` 以 Sheet2 为主且保留 Sheet1 双记录。
实现采用新增 `dataset_releases`、`sample_evidence` 表，不改写原始 Excel，不丢失原始编号、性别判定方法或年代描述。

隔离替换工具仅创建一个**新的**数据库文件，不支持原位覆盖。它从指定备份复制，事务内替换科研表，逐条比对源数据，验证账号/任务/备份历史未改变，最后才发布输出文件：

```bash
python scripts/stage_authoritative_import.py \
  --source-dir /private/authoritative-source \
  --base-db /private/verified-backup.db \
  --output-db /private/new-staged-release.db \
  --confirm-approved-rules
python scripts/verify_authoritative_release.py \
  --source-dir /private/authoritative-source \
  --database /private/new-staged-release.db
```

实际部署仍必须停止写入并生成最终备份；不能直接把上述输出覆盖正在运行的 SQLite 文件。
API 新增 `/api/samples/facets`，样品详情新增 `evidence`；总览新增数据版本/QC，CSV 下载头携带版本及分母。
Top Taxa、分组统计和矩阵导出统一以有分类测量的样品为集合，未检出补零，完全无分类数据的样品不冒充零值。

只读核验工具不会连接或修改数据库，不会写入源数据目录：

```bash
python -m pip install -r scripts/requirements-data.txt
python scripts/audit_authoritative_data.py \
  --source-dir /Users/xiangli/Desktop/project/EAAM/data \
  --output /path/outside-git/new-authoritative-audit.json
```

输出文件必须是 Git 与源目录外的新文件，权限 0600；重复运行应换新输出名。
JSON 含逐样品信息、源文件哈希和冲突证据，不应提交到公共 Git 仓库。原始科研文件也暂不加入 Git。

| 来源 | SHA-256 |
| --- | --- |
| metadata.xlsx | `108ece38ceb739dca6586d467644d08e47dc06fbf16856847f48a6f657a0dd04` |
| 两份 combined.tsv | `51e4bf96050de3726a87f5ffb3b55733e6e4a397bcfaa00e5e236069e72a3504` |
| all_levels_abundance_matrix.csv | `2775b2f5a93c278b762e5488adf76196d6a8b544e1291b6d856fa2b2643e8285` |

本次按照表格技能将原始工作簿只读检查与分析结果分离：未修改原始测量或重写 Excel；歧义以问题清单记录，不自动“清洗掉”。

## 6. 已完成的生产发布（2026-08-27）

- 网站：[eaam.xxlab.xyz](https://eaam.xxlab.xyz)；数据版本 `d3a3a3cdacd3a9934f338e381daf9b6e25b025a3d248675f919799aa01417e5b`。
- 实现提交 `eb61377`，源文件审核兼容修复 `721fb7f`；服务器镜像与源码已对齐本次实现，PR #2 未合并。
- 服务器隔离库和生产库均逐项核验通过：118 samples、17,782 taxa、419,912 abundance、118 evidence、1 release，功能表为 0。旧来源科研内容已从活动库替换；旧库保留为回滚副本。
- 账号 1、会话 1、上传记录 2、历史导入任务 2、备份任务 0 保持原内容；原 5 条审计保留，新增 1 条 `dataset.replace` 审计。历史失败任务未伪改为成功。
- 74 项测试通过；前端构建通过；API smoke 覆盖真实筛选、完整分类名称、样品证据、补零均值、分组统计及 35 样品中文条件矩阵导出；浏览器验证首页计数、动态筛选和样品详情。
- 发布后再次强制重建前后端，重建前后全部表的逻辑摘要及独立快照文件摘要相同，持久化验收通过。
- 源文件在 ECS 的 `/home/xiangxiang/eaam-state/source-authoritative-20260827`；原始 Excel、报告和矩阵均未改写。macOS 打包附带的 `._` 资源侧文件不视为 Kraken 报告。

本次备份目录：`/home/xiangxiang/backups/eaam-authoritative-20260827`（Git 外私有目录）。

| 快照 | 样品 / Taxa / 丰度 | SHA-256 |
| --- | --- | --- |
| `final-before.db`（停写后旧库） | 118 / 0 / 0 | `4f3e9b15e3f2566ee9adc1b9e4adbbe6a8932f436818afb85a4ba9727de35316` |
| `after-recreate.db`（新版重建后） | 118 / 17,782 / 419,912 | `a108c333be4a56c57f04f2e8b21795ff4231de96390ef0917107d9b9ce10cedc` |

新版逻辑摘要：`d270b5ec43a4a55900bcf12775cff9c733a8e06d23f037ef559a00548c754659`。
备份与旧数据库目录/镜像均保留；这些副本仍在同一 ECS，**不等于异机灾备**。恢复说明见 [PERSISTENCE_RECOVERY.md](./PERSISTENCE_RECOVERY.md#8-真实数据替换发布2026-08-27)。

## 7. 在网站中查看 Kraken 结果（2026-08-31）

- **Samples → 样品详情 → Microbiome Profile**：查看单个样品的分类组成、clade 计数和相对丰度；通过 Rank 切换属、种等层级。
- **Taxa → Top Taxa Explorer**：按样品条件筛选，查看所选层级的高丰度分类单元及组内统计；默认属级，切换种级后点击 Analyze。
- **Distribution**：选择分类单元，比较其在朝代、地区、生业等分组中的丰度分布。

首页 **View Kraken results** 以独立白底边框卡片展示，桌面宽屏位于 Provinces 右侧，三个入口纵向排列；窄屏随统计卡片换行。首页不再展示整块数据来源/QC 说明，相关记录仍保留在本文和样品证据中。原 **Taxa by Rank** 仅展示各层级分类条目数量，已从首页移除；不删除分类记录，也不改变上述分析的层级筛选或丰度口径。这些页面展示报告解析后的分类结果，不是原始 `.report` 文件浏览器。

## 7. 下一步（按优先级）

1. 审阅合并 PR #2；确定异机备份目标与保留期。8 月 28 日已补齐 Alembic SQLite 基线及后端容器迁移/恢复 CI，详见 [SCHEMA_MIGRATIONS.md](./SCHEMA_MIGRATIONS.md)。
2. 补充 Kraken2 命令、参考库版本、样品 QC/阴性对照与公开许可；确认两条年代和坐标精度。现有结果仅作描述性探索。
3. 补齐随导出文件交付的完整查询参数、软件版本、生成时间与零值说明，完善多数据集发布生命周期。
4. 提供真实 KO/pathway 数据后再建设功能探索闭环；没有数据前保持明确空状态，不填示例。
