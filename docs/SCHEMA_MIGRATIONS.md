# SQLite 正式迁移与恢复门禁

> 2026-08-28；状态：**已部署生产并通过重建验收**。范围：Alembic 基线、只读启动校验、隔离升级、容器恢复 CI。
> 不迁往 PostgreSQL，不改变科研数据含义，不配置未经确认的异机备份目的地。

## 1. 当前契约

- Alembic 版本：`20260828_01`，冻结 13 张业务表；版本记录单独存入 `alembic_version`，合计 14 张表。
- 基线 SQL 在 `backend/app/schema_v1.sql`，不导入随应用变化的 ORM；测试要求基线与当前模型一致。
- `APP_ENV=production` 启动只校验版本和完整结构，不执行 `create_all`、ALTER 或自动 stamp。缺版本、未来/未知版本、多个版本或结构漂移会拒绝启动；readiness 同时检查版本。
- 开发/测试仍允许 ORM 创建表；生产必须通过迁移工具显式初始化或接管。
- 模型定义与连接引擎分离，导入模型不触发生产配置读取或数据库连接。
- 基线仅验证 SQLite。未知引擎不能套用该迁移链，PostgreSQL 需单独设计与验收。

未来结构变化必须增加新的 revision、对应来源/目标结构契约及升级/恢复测试，并更新工具允许的已知版本路径；不能修改本基线或通过无条件 stamp 绕过漂移检查。

## 2. 允许与拒绝的升级

| 输入 | 行为 |
| --- | --- |
| 显式 `--empty` | 在新文件中执行基线迁移，不导入样品或初始化管理员 |
| 已知 3 表样例库 | 验证原三表结构，补齐空业务表，保留全部原值，然后 stamp |
| 已知 11 表旧库 | 验证结构，增加数据版本/证据空表；仅允许已知缺列 `data_import_jobs.field_mapping` 补为可空 TEXT |
| 当前 13 表未版本化库 | 全面核验后仅登记基线，不重建科研表或改值 |
| 已为本版本 | 核验并生成同内容新副本，不重复登记或插入数据 |
| 未知表、列、类型、约束、索引、触发器、视图、版本 | 拒绝；必须人工复核并编写明确迁移，不能强行 stamp |
| pending/running 导入任务 | 拒绝；先解决任务状态，不自动清理任务 |
| 输出已存在、位于 Git 内，或源文件缺失/是符号链接 | 拒绝；不覆盖、不在源文件上试迁移 |

检查包括列类型/空值/默认值、主键、唯一约束、外键、普通与表达式索引、检查约束以及 SQLite 表属性。接管时允许已批准的补列导致列顺序变化，但不忽略业务字段差异。

## 3. 工具与安全流程

安装后端依赖后，从仓库根运行：

```bash
# 空库初始化：输出文件必须尚不存在；不是恢复生产数据的方法。
python scripts/stage_schema_migration.py --empty \
  --output-db /private/new-empty.db

# 推荐：从一致性备份生成另一个新的候选库。
python scripts/stage_schema_migration.py \
  --source-db /private/verified-before.db \
  --output-db /private/new-migrated.db

# 只读验证，不创建文件、不修正版本。
python scripts/check_schema.py --database /private/new-migrated.db
```

迁移先用 SQLite online backup 复制源快照，包含已提交 WAL；只在私有临时副本中开启显式事务。升级前后按原主键顺序比较**所有原表、所有原列、所有行**的摘要，检查新增表为空、已知补列为 NULL、外键和完整性，最后才发布 0600 的新文件。源数据库不由工具修改。

JSON 输出含源快照摘要、逐表保全证据、目标哈希和 schema revision，应放在 Git 外的私有操作记录中。它不是数据公开许可。

直接执行 `alembic upgrade/stamp/downgrade` 不会读取生产连接串；迁移环境只接受工具提供的隔离连接。基线 `downgrade` 明确拒绝删表：**回退依靠经验证的前版本数据库副本与匹配镜像**，而不是删除业务表。

正式发布顺序：

1. 备份当前库，构建新后端；用备份副本完成迁移、API 和容器验收。
2. 维护窗口停止前后端，生成最终一致性快照；如果内容较演练时发生变化，必须用最终快照重新迁移。
3. 保留旧数据库目录与旧镜像，将新候选库放入新的状态目录；停写后切换整个数据库目录。
4. 重建服务，验证版本、readiness、全部业务表摘要及查询结果，再次重建验证持久化。
5. 若失败，保留失败现场，恢复旧目录与匹配旧镜像；不得在线覆盖主库或舍弃 WAL。

`stage_authoritative_import.py` 已接入相同的隔离版本接管；以后从旧备份重新导入真实数据时，输出也必须满足新版启动契约。

## 4. 自动化门禁

- 单元/集成：基线与模型一致、空库、3/11/13 表、缺列、幂等重跑、未来/多版本、结构漂移、WAL、源文件保护、异常后不发布、故意篡改值检测、生产启动及 readiness 拒绝未迁移库。
- 容器：构建真正后端镜像，用纯合成样品在临时目录启动；验证缺库/旧库退出、迁移后 readiness、容器重建、online backup 恢复后再次启动。仅绑定随机 loopback 端口，不读取真实库。
- CI 新任务：`Migration and restore container gate`。本地/服务器可运行：

```bash
docker build -t eaam-schema-ci ./backend
python3 scripts/smoke_migration_container.py --image eaam-schema-ci
```

只移除本工具创建的临时容器和测试目录，不清理用户镜像或生产资源。现有完整 Compose/网关故障场景仍需要后续扩展，不将此后端容器测试称为完整发布系统。

## 5. 备份现状与仍需用户决定的部分

2026-08-28 只读核查：现有 EAAM 备份仍在同一 ECS；当前服务器用户没有 crontab。没有因此创建云存储、读取其他项目凭据或配置自动删除。

后台与 CLI 备份 manifest 新增 `schema_revisions`，旧未版本化备份为 `[]`。`PRAGMA user_version=0` 仍是 SQLite 的字段，不代表 Alembic 未登记，应查看 `schema_revisions`。

异机备份至少需要明确：

1. 目的地：另一台服务器及专用目录，或对象存储桶/路径；对应任务授权和正常配置的凭据。
2. 备份范围：数据库、上传/报告、权威源数据，以及配置的安全保管方式；不能只备份 Git 代码。
3. 频率、保留期、加密/访问范围和恢复时间目标。未批准前不自动清理历史副本。

同机备份只覆盖误操作/部署失败；不能覆盖整机或磁盘损坏。异机备份尚未完成，不能关闭该风险。

## 6. 实现依据

采用 Alembic 的共享连接和事务接管方式，参见 [官方 Cookbook](https://alembic.sqlalchemy.org/en/latest/cookbook.html#sharing-a-connection-across-one-or-more-programmatic-migration-commands)。SQLite 后续涉及重建表的 ALTER 需另行评估外键、约束和数据复制，参见 [官方 batch migration 说明](https://alembic.sqlalchemy.org/en/latest/batch.html)；本轮不执行重建科研表的迁移。

## 7. 生产发布证据（2026-08-28）

- 代码 `2a8e8b8`，容器启动就绪等待修复 `595736c`；前端源码/镜像未变。
- 本地与服务器镜像全套 **101 项测试通过**；服务器后端容器缺库/旧库拒绝、迁移、readiness、重建及恢复演练通过。
- [595736c CI](https://github.com/Xiang-Leo/EAAM/actions/runs/33178948620) 的后端、前端和新增容器恢复任务全部通过。首次容器测试暴露启动连接重置，已在有界就绪等待中处理；不是放宽 schema 校验。
- 真实库副本的原 13 表所有行/列完全保留；API smoke 包括真实样品证据、统计、筛选及中文矩阵导出。数据仍为 **118 / 17,782 / 419,912**，科研版本 `d3a3a3cdacd3…` 不变。
- 停止前后端、最终备份后切换整个数据库目录；先启动后端并核验，再重建后端核验，最后恢复前端访问。全表摘要未因启动或重建发生变化。
- 原业务表和 6 条审计均保持不变；只新增一行 `alembic_version`。本次是 schema 接管，不重复生成科研 release 或伪造导入任务。

| 证据 | 值 |
| --- | --- |
| schema revision | `20260828_01` |
| 备份/记录目录 | `/home/xiangxiang/backups/eaam-schema-20260828` |
| 最终旧库 | `final-before.db`，38,359,040 字节 |
| 重建后新库 | `after-recreate.db`，38,367,232 字节 |
| 操作清单 | 同目录 `final-before.manifest.json`、`release.json`（私有，不进 Git） |
| 旧活动目录 | `/home/xiangxiang/eaam-state/database-before-schema-20260828`（保留） |
| 回退镜像 | `eaam-backend:pre-schema-20260828`（保留） |

```text
final-before.db SHA-256:
a108c333be4a56c57f04f2e8b21795ff4231de96390ef0917107d9b9ce10cedc
after-recreate.db SHA-256（与启动后/重建前一致）:
d6424f1c251a19152c3c0265a9c90a146f849706d05b2ca8bdfcea45f17b4de6
新版全部表 logical SHA-256:
1f6f4ae3d77da9d85298a9a15210d2a5766a491704e7a97238e706ac76880856
新版后端镜像:
sha256:ebf439add15e202edd9466274561afe6ff8a1aaf766a0fa33fb285f602d11a23
```

新旧全库摘要不同是因为新增版本表；旧业务表逐值摘要一致。8 月 27 日的科研数据和所有旧备份/镜像均保留，没有清理其他项目。
