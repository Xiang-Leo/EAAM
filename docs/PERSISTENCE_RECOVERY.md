# 生产持久化修复与运维手册

> 日期：2026-08-27（北京时间）
> 结论：P0-R1 数据丢失风险已解除；业务数据未修正、未重新导入。
> 发布状态：修复已提交/推送到 [PR #2](https://github.com/Xiang-Leo/EAAM/pull/2)，尚未合并；服务器已对齐修复分支，运行代码版本与后续验收见第 7 节。

## 1. 事故与处置

旧 Compose 将 Git 工作区内的 `backend/ancient_calculus.db` 单文件挂载到容器。宿主机文件已被删除，但运行容器仍持有无链接 inode（`st_nlink=0`）。因此 HTTP 正常、118 个样品可读，并不代表重建后数据仍在。

处置顺序：

1. 保持原后端运行，从活跃库使用 SQLite online backup API 生成初始一致性备份。
2. 对比全部表的行数及逻辑内容摘要，执行完整性与外键检查。
3. 构建修复镜像，在无网络、无发布端口的临时容器中加载备份副本；确认 readiness 与 summary 正常。
4. 负向测试：已存在的空挂载目录内没有数据库时，production 明确退出，不生成新库。
5. 暂停网站入口，确认没有运行中的导入/备份任务，再生成最终在线备份并可靠导出。
6. 将最终数据库及上传文件迁到 Git 外目录，更新环境配置与 Compose，先预检再重建。
7. 校验数据后再次强制重建前后端，确认全部表内容、上传文件及 HTTP 状态仍一致。

原挂载失效导致 `docker cp` 无法工作，改为从仍运行的容器直接导出已经生成的备份文件，并校验文件 SHA-256。该过程中 Docker 在旧数据库路径生成了一个空目录；它不再被使用，未作为数据库恢复目标，也未删除。

## 2. 当前路径与备份

以下均为 ECS 服务器路径，不是本地工作区文件：

| 用途 | 路径 |
| --- | --- |
| Git 工作区 | `/home/xiangxiang/project/EAAM` |
| `EAAM_STATE_DIR` | `/home/xiangxiang/eaam-state` |
| 活跃数据库 | `/home/xiangxiang/eaam-state/database/ancient_calculus.db` |
| 活跃上传/报告 | `/home/xiangxiang/eaam-state/uploads` |
| 本次独立备份目录 | `/home/xiangxiang/backups/eaam-persistence-20260827` |
| 初始/最终在线备份 | 上述目录下 `initial.db`、`final.db` |
| 隔离恢复副本 | 上述目录下 `restore-check/database/ancient_calculus.db` |
| 旧配置与源码备份 | 上述目录下 `deployment.env`、`compose.before.yml`、`database.before.py`、`main.before.py` |
| 上次部署备份（保留） | `/home/xiangxiang/backups/eaam-phase0-20260826-2115/ancient_calculus.db` |

状态根目录与备份根目录权限为 `0700`，在线备份文件为 `0600`；环境文件含凭据，不上传到 Git、不粘贴到日志。原工作区 `uploads/` 暂留作恢复副本，不再承担线上写入。

备份仍在同一服务器，只能保护误操作/容器重建，不能覆盖整机或磁盘损坏。尚未配置定时或异机备份，需要确定目标位置、保留期和权限。

## 3. 数据验收证据

初始与最终备份均为 196,608 字节，文件 SHA-256 一致：

```text
40e266ec0f74b5015066ae2c914c32c5e1f0d95dad7601baabbcfaf3b0f0d398
```

使用 `scripts/backup_sqlite.py` 的 `inventory()` 计算的逻辑摘要：

```text
19a5db24f847b984eb8318c6a1c543c7e3478167bf8d30b70020e3a07c3db680
```

该算法逐条对 `sqlite3.Connection.iterdump()` 的 UTF-8 内容及其后的换行进行 SHA-256；必须用同一算法比较，不能与其他换行规则的摘要混用。

两次生产重建后的逻辑摘要均与最终备份一致；数据库 `st_nlink=1`，`integrity_check=ok`，`foreign_key_check` 无错误。

| 表 | 行数 |
| --- | ---: |
| samples | 118 |
| taxa | 0 |
| taxonomy_abundance | 0 |
| functional_features | 0 |
| functional_abundance | 0 |
| admin_users | 1 |
| admin_sessions | 1 |
| admin_uploads | 2 |
| data_import_jobs | 2 |
| audit_logs | 5 |
| backup_jobs | 0 |

- 上传目录共 6 个文件（包括报告），迁移前后相对路径及各文件 SHA-256 一致。
- 新镜像隔离恢复：`/health/ready` 为 200；summary 为 118 samples / 0 taxa / 0 abundance。
- 缺失库负向启动：明确抛出错误且没有生成数据库文件。
- 生产后端 health 为 `healthy`，重启策略为 `unless-stopped`，无宿主机 API 端口发布；前端仍只绑定 `127.0.0.1:9039`。
- 公网 `https://eaam.xxlab.xyz` 的 `/`、`/admin`、`/api/summary` 经 curl 实测均为 200，summary 数量正确。服务器 Python urllib 曾获得 403；没有修改网关策略，未将该请求算作成功验收。
- 本地 `make test`：28 passed，6 条既有 `datetime.utcnow()` 弃用警告。未修改前端，本次未重跑完整前端构建/依赖审计。

后端修复镜像：`eaam-backend:persistence-20260827`，部署镜像 ID 为 `sha256:7552cb30c1b29c8f7d077d75969468fd170899c340e4bacc3311bf3d425b3cb5`。
旧后端镜像保留为 `eaam-backend:pre-persistence-20260827`。仅移除了本次隔离恢复测试容器，保留恢复副本；未清理其他项目、旧生产数据或旧镜像。

## 4. 后续每次发布的必要检查

生产 `.env` 需保留现有强密码并配置：

```dotenv
EAAM_STATE_DIR=/home/xiangxiang/eaam-state
```

运行前核对目标主机及路径；以下示例在服务器项目根目录执行：

```bash
# 只读检查：绝对路径、位于所有 Git 工作区之外、目录/文件、核心表、完整性。
python scripts/check_persistence.py --state-dir /home/xiangxiang/eaam-state

# 不输出展开后的凭据。
docker compose config --quiet

# 先完成下节备份，确认恢复副本可读取，再进行发布。
docker compose up -d --build --wait --wait-timeout 90
```

检查失败时停止发布，不运行 `--reset`，不创建空文件，不改为开发模式绕过检查。Compose 会拒绝缺失挂载目录；应用会拒绝缺失、空、已取消链接、无核心表或损坏的 production SQLite 文件。目录是否位于 Git 外由宿主机预检负责，不能省略。

发布后必须检查：

1. 宿主机数据库确实为文件且链接数正常，目录未指向 Git 工作区。
2. Docker 挂载源分别为外部 `database/`、`uploads/`，而不是旧的仓库内单文件。
3. 后端 readiness 健康，网站与关键 API 可用，统计与发布前预期相符。
4. 每次涉及持久化的改动都安排隔离恢复及重建演练，不能用 HTTP 200 替代。

宿主机预检目前是人工发布门禁，尚未纳入容器 CI。`/health` 是存活检查，`/health/ready` 负责持久文件与数据库可查询性，不代表科研数据质量合格。

## 5. 一致性备份与恢复

使用 Python 3.11+；先建立私有、独立的备份目录。下面路径是本次服务器已存在的目录，后续批次应按保留策略选择目录：

```bash
eaam_stamp="$(date +%Y%m%d-%H%M%S)"
python scripts/backup_sqlite.py \
  --source /home/xiangxiang/eaam-state/database/ancient_calculus.db \
  --destination "/home/xiangxiang/backups/eaam-persistence-20260827/backup-${eaam_stamp}.db"
```

脚本使用 SQLite online backup，包含 WAL 中已提交的数据；核对源读快照与备份的全部表行数/内容摘要、完整性、外键，并输出 JSON 验证信息。文件私有创建，目标已存在则拒绝覆盖；不是直接 `cp` 活跃数据库。请将 JSON 验证信息与文件一起安全保存。

此脚本只备份数据库。数据库和上传文件作为一组恢复时，需要暂停导入等写操作，再做最终数据库快照并备份上传目录，校验文件清单。不要认为 `backup_jobs=0` 表示应用外没有备份。

恢复原则：

1. 先验证备份哈希和完整性，保留当前生产库及上传，不直接覆盖唯一副本。
2. 将备份放入另一个独立状态目录，使用匹配版本的镜像隔离启动验证。
3. 对比全部表、样品/丰度数量、上传路径及读取 API；不对隔离副本开放公网。
4. 确认维护窗口并停止写入，停止数据库使用方，切换到已验证的恢复目录，再重新创建容器。
5. 验收失败保留故障现场与两套数据；不得在仍有连接或残留 WAL 时直接复制覆盖主库。

后续加固已将后台与 CLI 统一到 `backend/app/sqlite_backup.py`；后台备份也使用 online backup，生成私有 `.db.manifest.json`，含文件/逻辑摘要、行数、SQLite 版本和 `schema_user_version`。`user_version=0` 不等于已有正式迁移版本体系。

**在线恢复接口现已禁用并返回 409；页面已移除覆盖恢复按钮。** 只能执行上述停写、隔离验证、切换目录的维护恢复流程。完整自动化维护恢复工具仍待实现，不能认为仅 `engine.dispose()` 就停止了其他请求或 worker。

代码回退优先保留新的外部目录挂载，仅切换已保留的镜像并重新验证；不要恢复 `compose.before.yml` 的失效单文件挂载。数据库 schema 变更则必须先评估兼容性，不能只回退镜像。

## 6. 本次未完成与优先级

1. PR #2 已创建、修复代码 CI 已通过，等待审阅合并；服务器旧应急改动已具名 stash 保留。
2. P0-R2 已修复并通过失败、重试、同一上传重复导入及报告/审计/提交前故障测试；历史 failed 任务未篡改为成功。
3. P0-R3 审核已完成，原始年代文本均存在，坐标问题源表同样存在。权威来源与修正口径待确认，报告见 [METADATA_AUDIT.md](./METADATA_AUDIT.md)。
4. 后台一致性备份已接入，在线覆盖恢复已禁用；确定定时异机备份目标、保留期与自动恢复测试，完善停写恢复工具。
5. 正式迁移、容器 CI、Python 依赖锁定/扫描、管理会话加固及 Git 历史数据敏感性审核。
6. 获取并确认与 118 个样品匹配的正式分类/KO/pathway 数据及来源许可，再进入数据版本化与功能探索。

完整项目与数据清单见 [PROJECT_STATUS.md](./PROJECT_STATUS.md)，阶段规划见 [ROADMAP.md](./ROADMAP.md)。

## 7. 后续加固发布记录（2026-08-27）

- 代码提交：`bd98fbd`（持久化）、`9a1f106`（导入事务）、`9620112`（后台备份、恢复阻断、坐标校验与只读审核工具）。均已推送至 PR #2，未自动合并。
- 服务器应急改动先保存为具名 stash：`EAAM pre-integrity-release 20260827`；随后切到 `codex/phase0-risk-blocking` 并快进到已提交的代码。`.env` 和 Git 外的状态/备份目录未被替换；旧上传目录保留。
- 新代码本地 54 项测试通过；前端 lint/build 通过（0 error、25 条既有 warning）。`9620112` 的 [远端 CI](https://github.com/Xiang-Leo/EAAM/actions/runs/33048158383) 全部通过，包括前端依赖审计。
- 在新镜像与生产库独立副本上验证 readiness、118 样品 summary、后台 online backup/manifest 和恢复 409 阻断；不对生产库执行测试导入或后台写操作。
- 生产更新前快照：`pre-integrity-release.db` 与 `final-integrity-release.db`，均位于本手册备份根目录；最终文件 SHA-256 为 `50fef9f5eb1a3cafb8a057e5356303eb929371f704d08ac5ce28309260d394a9`，逻辑摘要仍为第 3 节的 `19a5db…680`。
- 使用代码 `9620112` 构建前后端，短暂停止前端、生成最终在线备份、宿主机预检后重建；发布后 11 张表全部内容与最终快照一致，上传 6 个文件哈希一致。
- 生产仍为 118 样品、0 分类/功能丰度；115 行纬度越界和 118 行数据库年份 NULL 原样保留，未执行科研数据修正。
- 发布后后端 readiness 正常，前后端均运行且保留 `unless-stopped`；公网 `/`、`/admin`、`/api/summary` 均为 200。

本次运行镜像 ID：

```text
backend  sha256:a94176e832e392cfdce91192fa4cde88bb602544f0a9a2169b3c4024a99e290c
frontend sha256:27df595fe7deaf1feca341348d0f4670a92095626cac73763ed196fc5593ee4c
```

更新前镜像保留为 `eaam-backend:pre-integrity-20260827` 与 `eaam-frontend:pre-integrity-20260827`。本次仅自动移除了隔离测试容器，测试数据库/备份/报告保留，未清理其他项目。

下一步需要负责人提供权威元数据/正式丰度文件位置、异机备份目标与保留策略。确认前不向新的存储位置传输科研数据、不自动修正原值；定时异机备份尚未启用。
