# G3 馆际互借小枢纽

馆际互借系统覆盖读者检索与申请、两馆审批与实物交接、借还返馆、候补和站内通知。网页和命令行使用同一套 Python 3.11+ 业务逻辑和 SQLite 数据。

## 团队与交付状态

Group: G3 · Theme: Inter-Library Loan Mini-Hub · Course: TFSE

| 成员代号 | 学号 | 主要维护范围 |
|---|---|---|
| A | 待补 | 申请、馆藏、身份权限、候补 |
| B | 待补 | 发运、签收、站内通知及流转记录 |
| C | 待补 | 本地借还、费用政策、返馆、馆员汇总 |

工程文档、集成测试和代码评审由三人共同维护。A/B/C为成员代号，GitHub账号与成员信息在团队表中统一维护。

工程正文使用英文，使用说明使用中文。阅读顺序见 [项目导航](docs/README.md)。本目录可上传至已有仓库的根目录；保留 `.github`、`.gitignore` 等隐藏项。不要上传本机虚拟环境、运行数据库、日志或缓存。个人作业、历史周报、最终报告和答辩材料的上传位置见 [开始使用](开始使用.md)。

## 启动网页

运行网页只需要 Python 3.11+ 的标准库，无需 Flask、Node.js 或数据库服务器。在本目录打开 PowerShell，首次运行：

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m ill_hub.demo --db demo.local.sqlite3
.\.venv\Scripts\python.exe -m ill_hub.web --db demo.local.sqlite3 --port 8000
```

将 `-3.12` 换成本机安装的 3.11 或更高版本。浏览器访问 [馆际互借网页](http://127.0.0.1:8000)。运行期间保持终端开启，按 Ctrl+C 停止。以后启动只需最后一条命令；初始化命令拒绝覆盖已有数据库。要重做初始演示，指定另一个新数据库文件名，并在启动时使用相同文件名。

macOS/Linux 对应命令：

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m ill_hub.demo --db demo.local.sqlite3
.venv/bin/python -m ill_hub.web --db demo.local.sqlite3 --port 8000
```

| 演示角色 | 用户名 | 密码 |
|---|---|---|
| 系统管理员 | librarian | StaffDemo2026 |
| 出借馆馆员 | lender_demo | LenderDemo2026 |
| 取书馆馆员 | pickup_demo | PickupDemo2026 |
| 申请读者 | reader | ReaderDemo2026 |
| 候补读者 | waitlist_demo | WaitlistDemo2026 |

这些是公开的虚构演示账号。初始化后申请 #1 已批准，复本条码 `ILL-B-001`，尚未发运。管理员可跨馆操作；验证分馆权限时应使用两家分馆馆员账号。完整操作步骤见 [手工验收](docs/manual-acceptance.md)。

新建数据库时，先创建首个馆员账号，再用相同的数据库路径启动网页。馆员登录后可在「馆藏与用户登记」创建读者、图书馆、书目和复本。密码为 8 至 128 个字符，按终端提示输入。需要换端口时，在启动命令后加 `--port 8001`，并打开相应地址。

登记书目时可以填写出版社。已有书目可在「补录出版社」输入或修正出版社，保存后会显示在馆藏书目卡上。

```sh
python -m ill_hub --db ill_hub.sqlite3 init-admin librarian
python -m ill_hub.web --db ill_hub.sqlite3
```

## 使用命令行

在新数据库中创建馆员后，可以通过命令行演示从登记到审批。各编号以命令返回值为准。`help` 列出所有命令。

```sh
python -m ill_hub --db ill_hub.sqlite3 init-admin librarian
python -m ill_hub --db ill_hub.sqlite3 shell
```

```text
login librarian
add_reader reader
add_library 合作馆
add_library 取书馆
add_title 软件工程 Sommerville
add_copy 1 1
add_copy 1 2
add_title 软件测试 张老师
add_copy 2 1 1 unavailable
logout
login reader
search 软件工程
request 1 1 2
join_waitlist 2 1
logout
login librarian
requests requested
approve 1
requests approved
waitlist 2 1
logout
login reader
progress 1
exit
```

## 测试

应用和本地网页服务都使用 Python 标准库。pytest 和 Ruff 用于开发验证。

Windows PowerShell：

```powershell
.\.venv\Scripts\python.exe -m pytest -q
.\.venv\Scripts\python.exe -m ruff check .
.\.venv\Scripts\python.exe scripts/project_metrics.py
```

macOS/Linux：

```sh
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python -m pytest -q
python -m ruff check .
```

## 两馆试运行

试运行使用独立数据库。管理员创建合作馆、取书馆和两馆的馆员账号，各馆员用本馆账号办理实物交接。读者和馆员从同一申请编号查看进度。

| 环节 | 办理角色 | 操作 |
|---|---|---|
| 申请 | 读者 | 检索书目、选择取书馆、提交申请 |
| 审批与发运 | 出借馆馆员 | 审批后选择复本或录入条码，登记发运 |
| 签收与借还 | 取书馆馆员 | 指定馆确认签收，办理借出和本地还书，登记返还 |
| 返馆确认 | 出借馆馆员 | 确认实物回馆，复本恢复可借并通知下一位候补 |
| 异常处理 | 参与馆馆员 | 在申请进度中登记错馆、丢损等情况，填写处理结果后继续交接 |

发运前可撤销，图书到馆后逾期未领可退回。试点策略为到馆后 7 天内取书、借出后 14 天内归还、逾期每天计 0.50 元。未结清逾期费会拦截新借阅，馆员可登记线下结清。馆员工作台按业务阶段、超期未取和逾期未还显示待办，操作记录保留办理人、馆别和时间。借还日期按北京时间计算。馆方可在启用前结合合作协议确认这些参数。

「馆藏与用户登记」支持书目 ISBN、出版年份、版次及复本条码。导入时选择所属馆并上传 UTF-8 CSV。表头中 `title`、`author`、`barcode` 必填，每行对应一册。每个馆内的非空条码必须唯一。相同 ISBN 的书目可合并导入多册，文件任一行有误时整批回滚。

```csv
title,author,publisher,publication_year,edition,isbn,barcode
试点样书,样例作者,样例出版社,2026,第一版,,ILL-0001
```

业务修改由 `ill_hub.circulation.CirculationService` 编排。申请状态、复本位置、借阅、审计和触发的通知一起提交。审批与个人申请由 `ApplicationService` 管理。候补仍按书目和出借馆排队，并在复本回所属馆恢复可借时通知队首。

## 部署与备份

本机演示使用 `ill_hub.web`。学校试点环境可由馆方的 HTTPS 反向代理转发到本机回环地址上的 Waitress。代理保留原始 `Host`。下例的域名和数据库路径由部署人员换成馆方提供的值。当前会话在单进程内有效 8 小时，服务重启后重新登录。

```sh
python -m pip install -r requirements-prod.txt
export ILL_DB_PATH=/srv/ill/pilot.sqlite3
export ILL_PUBLIC_ORIGIN=https://ill.example.edu
python -m ill_hub --db "$ILL_DB_PATH" init-admin pilot-admin
waitress-serve --listen=127.0.0.1:8080 --url-scheme=https --max-request-body-size=262144 --call ill_hub.wsgi:create_app
```

首次启动前创建数据库父目录，并将目录和快照的访问权限授予运行服务的专用账号。部署代理时，为登录增加限速。可以使用同域名 HTTPS 的 `GET /api/session` 检查服务是否响应。站内通知包括审批结果、到馆、候补和到期提醒。运维人员可把 `remind` 加入馆方现有的每日调度，重复运行会去除重复通知。

```sh
python -m ill_hub.operations --db "$ILL_DB_PATH" remind
python -m ill_hub.operations --db "$ILL_DB_PATH" backup /srv/ill/backups/pilot-2026-12-09.sqlite3
python -m ill_hub.operations --db /srv/ill/backups/pilot-2026-12-09.sqlite3 backup /srv/ill/restore-test.sqlite3
python -m ill_hub.operations --db /srv/ill/restore-test.sqlite3 check
```

备份和恢复演练均写入新文件。演练时先启动恢复副本，核对一笔申请的进度、复本和通知，再由负责人员决定是否切换服务。纳入真实读者前，由两馆确认试点参与范围、学生账号来源、数据访问权限和异常联系人。校园统一认证、真实馆藏系统接口、外部邮件或短信需要馆方提供接入方式，当前试点入口使用分馆账号、CSV 和站内通知。

部署依据见 [Waitress 启动参数](https://docs.pylonsproject.org/projects/waitress/en/stable/runner.html) 和 [SQLite 在线备份](https://www.sqlite.org/backup.html)。

## 验收对应

| 验收范围 | pytest 覆盖范围 |
|---|---|
| A 申请管理 | 登录、读者隐私、馆藏导入、审核、候补和旧库数据保留 |
| B、C 运输和借还 | 全流程流转、并发复本保护、重复发运、在途禁借、错馆签收、逾期和异常 |
| 试点入口与维护 | 分馆授权、通知隐私、HTTPS 入口检查、安全会话和备份恢复 |

代码和测试使用 Codex 协助编写。课程依据见 [项目规范](https://github.com/fswarisdar/BJUT_TFSE/blob/main/ProjectTemplate/ProjectSpec.md) 和 [G3 选题说明](https://github.com/fswarisdar/BJUT_TFSE/blob/main/ProjectTemplate/ProjectIdeas_Groups.md)。

继承代码来自组员提供的联调交接包；本次整理增加演示数据生成、验收回归测试、工程文档和CI配置，并修正备份测试的平台权限判断。AI辅助范围与人工复核责任见 [AI声明](docs/ai-declaration.md)，上传与分支流程见 [协作说明](CONTRIBUTING.md)。GitHub远程CI结果以实际Actions运行记录为准。
