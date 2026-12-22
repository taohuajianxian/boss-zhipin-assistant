---
name: boss-zhipin-deliver
slug: boss-zhipin-assistant
displayName: BOSS直聘自动化投递
version: "26.12.22-b"
description: BOSS直聘自动化投递技能。在已登录的 Chrome 上接管职位搜索与推荐页，按你填写的求职方向、城市、薪资下限与岗位画像逐条读取 JD 并做语义判断，符合的自动投递并跟踪结果，结束时生成 HTML 投递汇总。浏览器操作依赖 Kimi WebBridge（端口 10086），全程固定在本会话独立标签页（按标签页 ID 绑定、读 JD 与每次投递前校验落点、多余 BOSS 标签页自动清理），不抢占你正在看的页面。
summary: BOSS直聘自动化投递：在你已登录的 Chrome 上按求职方向、城市、薪资下限与岗位画像逐条读取 JD 做语义判断，符合的自动投递并跟踪结果，结束时生成 HTML 投递汇总。全程固定独立标签页并校验落点，不抢占你正在看的页面。
metadata:
version: "26.12.22-b"
---

# BOSS直聘自动化投递 Skill

把「刷职位、读 JD、判断合不合适、投递并跟踪结果」这一段重复劳动交给 Agent 跑。你只需要填一份求职画像，剩下的逐条筛选与投递由 skill 驱动 Chrome 完成，结束时给你一份汇总。

## 能做什么

- 按关键词搜索职位、按页滚动加载岗位列表
- 逐条打开岗位读取 JD，按你设定的方向 / 薪资 / 排除规则判断投不投
- 自动投递已沟通并跟踪结果，命中沟通上限时自动停批
- 支持多求职方向同批覆盖，避免只跑单一方向
- 每投完一份只刷新 `投递汇总.html`（内容即时更新，不打开页面）；一轮投递真正结束时（正常跑完达标 / 各类停机 / 手动 `--step finish`）用默认浏览器打开一次汇总页，同一轮只弹一次（打不开只告警，不影响投递）

## 环境要求

| 项 | 要求 |
|---|---|
| 浏览器 | Chrome，需已登录你自己的 BOSS直聘账号 |
| Kimi WebBridge | 本地端口 10086，需 daemon 运行（`use_skill("kimi-webbridge")`） |
| Python | 3.9+ |
| 网络 | 首次运行与定期核验需要联网；断网时按本机已有状态继续 |

## 安装

1. 解压到你的 Agent skill 目录（如 `~/.marvis/skills/custom/boss-zhipin-deliver`）
2. `pip install -r requirements.txt`
3. 复制 `user_profile.example.json` 为 `user_profile.json` 并填写（首次运行缺该文件时脚本会自动生成模板、打印必填项后以退出码 2 结束，不会再抛 Python 堆栈；填好后重跑即可）
4. Chrome 登录 BOSS直聘、启动 Kimi WebBridge，跑一次环境自检：
   ```
   python scripts/env_check.py
   ```

## 配置：user_profile.json

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| `target_city` | string | 是 | 目标城市名，如「杭州」 |
| `city_code` | string | 是 | 城市编码，如 `101210100`，从 BOSS直聘 URL 的 `city=` 后获取 |
| `search_keywords` | string[] | 是 | 搜索关键词列表，顺序即权重（纯职位词，不含城市） |
| `daily_target` | number | 是 | 基础日目标份数。生效日目标 = 基础日目标 + 今日临时配额（`--extra`）。今日已投超过基础目标时，`--extra N` 的追加量叠加在今日已投之上（不重复补投已完成部分），等价 `max(基础日目标, 今日已投) + N`；这个 max 补偿由 `--extra` 入口把写入 `daily_quota.json` 的配额值放大实现（存储值 = 原始输入 + (已投 − 基础)），`effective_daily_target()` 本身只做「基础 + 配额」，不含 max 逻辑。跨天临时配额自动失效。**`daily_target` 不是投递硬顶**，真正的每日硬顶是账户额度（150 份） |
| `min_salary_k` | number | 否 | 最低薪资门槛（K），0 表示不限，按解析区间上限判定（上限 ≥ 门槛即可谈） |
| `prefer` | string[] | 否 | 偏好岗位 / 方向关键词 |
| `avoid` | string[] | 否 | 排除岗位关键词 |
| `domain_description` | string | 推荐 | 目标领域详细描述，用于判断边界，比 prefer/avoid 更准 |
| `user_name` | string | 否 | 姓名，用于账户匹配与汇报 |
| `role_summary` / `experience` | string | 否 | 角色概述与经验，供判断参考 |
| `prefer_no_big_company` | boolean | 否 | 是否排除大厂（已上市 / 2000 人以上） |
| `prefer_no_headhunter` | boolean | 否 | 是否按公司名排除猎头 / 招聘代理（猎头、猎聘、人才服务、人才中介、RPO、招聘服务）。`true`（默认）命中即拒；`false` 不按公司名拒，交语义层按 JD 判断。属个人口味项，按需改 |
| `c_exclude` / `t_exclude` | string[] | 否 | 自定义公司名 / 标题排除词，不填走内置通用默认（通用人力中介：人力资源、人力、劳务、外包服务、众包 始终硬排） |

城市编码获取：打开 `https://www.zhipin.com/`，顶部切换目标城市，地址栏 `...?city=XXXXXX` 中的数字即为 `city_code`。

## 使用

装好后直接对 Agent 说一句，例如「按我的画像开始投递」，Agent 会按下面的顺序跑：

```
python scripts/serial_loop.py --step init          # 授权检查 + 打开职位页
python scripts/serial_loop.py --step init --extra X   # 今天临时加 X 份目标（X 换成你的数字）：生效目标 = 基础日目标 + X；今日已投超过基础目标时叠加在已投之上（不改画像，次日自动失效；0 为清除）
python scripts/serial_loop.py --step next-batch    # 加载一批岗位 + 重建页面窗口
python scripts/serial_loop.py --step build-queue   # 生成与页面等长同序的队列（规则层自动初筛 + 产出比体检）
python scripts/serial_loop.py --step read --index N    # 读第 N 条 JD
python scripts/serial_loop.py --step read --indices 1,3,5  # 一次读多条（最多 5 条）：分别落盘 current_jd_<N>.json，读完立刻逐条写判断
python scripts/serial_loop.py --step decide --index N  # 投或不投
python scripts/serial_loop.py --step evolve        # 换关键词继续
python scripts/serial_loop.py --step finish        # 本轮收尾：生成并打开投递汇总.html（投满本轮份数后必须跑）
python scripts/serial_loop.py --step reset-failed  # 清掉可重试失败，让这些岗位重新进候选
python scripts/serial_loop.py --step orphan-scan   # 盘点「已批未投成功」的孤儿岗位并给出补投入口
python scripts/serial_loop.py --step rebind --job-id <jobId>  # 按 jobId 在当前队列重新定位，用于补投
python scripts/serial_loop.py --step finalize --finalize-artifacts archive  # 单独收尾：归档本次运行中间产物
```

查看进度：`python scripts/serial_loop.py --step status`

### 投满本轮份数就收尾（26.12.22-b）

`--step decide` 跑完一条只会给两种下一步提示：命中画像目标或今日配额时提示 `--step finish`，否则提示读下一条。**你口头说的「这轮投 M 份」代码并不知道**——它只认 `user_profile.json` 的 `daily_target` 和 `daily_quota.json` 里的临时配额。

所以在你说定的份数投满那一刻，要自己收口：

1. **立刻 `--step finish`**，不要再 `--step read` 下一条。停在「份数够了但没 finish」的状态时，汇总页不会弹出，本轮也就没有收尾记录。
2. finish 之后本轮结束，汇总页在收尾那一刻打开一次（26.12.22-a 起的口径）。
3. 收尾后想接着投，就重新 `--step init` 开新一轮，那一轮结束会再打开一次汇总页——这是新一轮，不是重复弹窗。反之，别在投递中途先跑一次 finish 再继续投，那等于人为把一轮切成两轮。
4. 想让代码自己就认这个数字，用 `--step init --extra N` 把临时配额写进去，达标时 `decide` 会主动提示 finish。

### 命令行参数

| 参数 | 取值 | 说明 |
|---|---|---|
| `--step` | `init` / `next-batch` / `build-queue` / `read` / `decide` / `write-decision` / `evolve` / `finish` / `finalize` / `reset-failed` / `probe` / `orphan-scan` / `rebind` / `status` | 必填，指定本次要跑的步骤。`orphan-scan` 只读盘点「已决策 APPROVE 但投递未成功」的岗位；`rebind` 按 `--job-id` 在当前队列重新定位这些岗位，输出可直接执行的补投命令 |
| `--index` | 整数 | 目标岗位在队列中的序号（与页面卡片位一致） |
| `--indices` | `1,3,5` | 批量读多条 JD，**一次最多 5 条**；超限直接拒绝执行（不读取任何一条、不做静默截断，退出码非 0）并打印建议批次，逐条落盘 `current_jd_<N>.json`；读完一批立刻逐条写判断，写完再读下一批 |
| `--decision` | `APPROVE` / `REJECT` | 配合 `--step write-decision` 显式写决策 |
| `--job-id` | 岗位标识（形如 `jid_xxx`） | 配合 `--step write-decision` 显式声明本条目标岗位；与队列第 N 条指向的岗位不一致时拒绝落盘并给出提示，省略时由队列第 N 条自动回填（26.12.21-b 起岗位身份只认队列，`current_jd_<N>.json` 只当阅读缓存） |
| `--extra` | 整数（可为 0） | **今日临时配额**。生效日目标 = 基础日目标 + 本配额；今日已投超过基础目标时，追加量叠加在今日已投之上（等价 `max(基础日目标, 今日已投) + N`，不重复补投已完成部分）。写入 `daily_quota.json`（同时记录用户原始输入值，仅供打印拆解），不改 `user_profile.json`，跨天自动失效；传 `0` 表示清除当日临时配额 |
| `--include-terminal` | 开关 | 配合 `--step reset-failed`，把终止态失败也一起清回候选 |
| `--include-skipped` | 开关 | 配合 `--step reset-failed`，把**停机补记的 `skipped`**（日目标达成时本轮未处理的剩余岗位）清回候选：从 `results` 归档进 `failed_archive_*.json`，并从 `progress.processed` 移除，这些岗位重新可被选中。不加该开关时 `skipped` 一条不动（对账口径不变） |
| `--finalize-artifacts` | `keep`（默认）/ `archive` / `clean` | 本次运行的中间产物收尾模式：`keep` 保持现状不动；`archive` 归档到 `_archive/run_<时间戳>/`；`clean` 直接删除。`--step finish` 结束时会按该参数自动执行，也可用 `--step finalize` 单独执行 |
| `--ack-risk` | 开关 | 命中风控字样后，人工确认风险再继续 |

`--step init` 会打印目标拆解。下面示例里的 `X` / `N` / `M` 都是**占位符**，运行时会替换成你自己的真实数字：

```
[初始化] ★ 投递目标: X 份
[初始化]   拆解: 今日已投 X + 今日临时配额 +N = X 份
[初始化]   说明: 今日已投 X 份已超过基础日目标 X 份，临时配额叠加在已投数之上，不重复补投已完成部分
```

今日已投未超过基础日目标时，拆解打印为 `基础日目标 X + 今日临时配额 +N = X 份`；未设临时配额时打印基础目标说明，已投超过基础目标则提示用 `--extra` 追加。三种情况下打印的算式都自洽，拆解用的是你 `--extra` 传入的**原始数字**（不是内部放大的配额存储值），可以直接手算核对。

> **文档里的所有数字都只是占位示例，不是投递上限。** 每日真正的硬顶是你的账户额度（150 份）。`daily_target` 是「每天想投多少」的期望值，任何示例数字都不构成上限；看到示例里的数字不要当成到顶信号提前停，要停也只在命中真实硬顶或沟通额度用尽时停。

### 批量读的硬规矩（26.12.21-d）

- **一次最多 5 条**：`--indices` 超过 5 条直接拒绝执行（不读取任何一条、不做静默截断），并打印建议批次。要读更多就分批。
- **读完立刻逐条写判断**：每读完一批，马上对本批每条 `--step write-decision --index N`，写完再读下一批。不要「先读十几条再一起判断」。
- **记不清就回读原文**：写判断前若记不清某条细节（薪资区间、方向要求、排除项），必须回读该条落盘的 `current_jd_<N>.json` 原文，禁止凭压缩后的会话记忆下判断——记忆里的条件一旦串条，决策就批到别的岗位上。
- **全局快照已退场**：`read` 只落 `current_jd_<N>.json`，工作目录里不再生成也不再读取「最近一条」的全局快照；岗位身份只认 `jd_to_read.json` 第 N 条。

### 运行中间产物收尾（26.12.15-a）

`--step finish`（以及单独 `--step finalize`）支持在停机后统一处理本次运行的中间产物，由 `--finalize-artifacts` 控制，**默认 `keep` 保持原有行为不变**：

| 模式 | 行为 | 适用 |
|---|---|---|
| `keep` | 什么都不动（默认，兼容旧行为） | 需要复盘现场、留证排查 |
| `archive` | 把白名单产物整体移到 `_archive/run_<YYYYmmdd_HHMMSS>/` | 想净目录、又不想丢现场 |
| `clean` | 把白名单产物直接删除 | 确认无需复盘，只要汇总页 |

白名单：`current_jd_*.json`（按序号落的岗位阅读快照）、`decisions/`（`decision_<N>.json` 决策槽）、`decision.json`（决策镜像）、决策配套的临时快照（形如 `decision_*_<N>.json`）、截图取证目录，以及运行现场文件 `jd_to_read.json`（待读队列快照）、`page_window.json` / `page_state.json` / `page_probe.json`（页签与落点）、`read_log.json`、`decision_last.json`（上次决策回放）、`decision_guard.json`、`no_new_streak.json`、`batch_state.json`（26.12.15-b 补齐，见后文第三轮复核）。永久数据不在收尾范围内：`stream_progress.json`（**投递主台账**，`stats_core` 的投递真源，清掉等于把已投记录与当日目标进度一起归零，下一轮会重投同一批岗位）、`decision_audit.jsonl`、`serial_progress.json`、`recent_results.json`、`投递汇总.html` 一律保留；跨轮缓存 `surface_cache.json` 也不收（删了要重建，不影响结论）。

> 注意：停机时**先补记再收尾**——`target_reached` 停机路径上，本轮未处理的剩余岗位会以 `skipped`（未投递）补记进 `serial_progress.json` 的 results，因此归档/清理不会把这些「已经该算跳过」的岗位信息一起丢掉。
>
> 口径说明（26.12.15-a 更正）：「已跳过/未投递 N 条（其中本轮停机补记 M 条）」只在两处可查——`--step finish` 的控制台输出，以及 `serial_progress.json` 的 `results`（`deliver_status='skipped'`）与 `progress.skipped_backfill`。**`投递汇总.html` 不渲染跳过与未投递信息**，页面只列已投递与失败明细（设计如此，本版不改汇总页）。
>
> 补记范围只覆盖 `target_reached` 停机：连续失败、页面异常、人工中断等其它停机原因不会自动补记，这些情况以 `serial_progress.json` 的 `current_index` 与队列快照为准。

### 四项缺陷修复：停机补记跳过、运行产物收尾、决策写入加固、目标口径（26.12.15-a）

本版只修缺陷，不动投递判定口径，也不改 `投递汇总.html` 的表格列与筛选逻辑（结果列维持原有，不新增「投递结果 / 投递详情」列）。

| # | 缺陷 | 修复 |
|---|---|---|
| 1 | `target_reached` 停机前没把本轮剩余岗位交代清楚：`step_finish` 打完「今日已投递 X 份，达成日目标」就 `_halt('target_reached')`，队列里没处理的岗位既不在 results 里、也不进汇总，看起来像「凭空少了几条」 | 停机前先补记：未出现在 `progress.processed` 里的剩余岗位统一以 `deliver_status='skipped'`（未投递）追加进 `serial_progress.json` 的 results，字段带 `index / jobId / title / company / salary / industry / decision / reason / page_order / skip_kind='target_reached' / skipped_at`；同时更新 `progress.processed` 与 `progress.skipped_backfill`。停机原因文案追加「本轮剩余 N 条未投递已记为跳过」，`--step finish` 输出增加「已跳过/未投递: N 条（其中本轮停机补记 M 条）」 |
| 2 | 运行残留不清理：取证截图目录、`current_jd*.json`、`decisions/` 等中间产物停机后一直堆在根目录 | 新增 `--finalize-artifacts keep\|archive\|clean`（默认 `keep`，行为与旧版一致）与 `--step finalize`；白名单产物可归档到 `_archive/run_<时间戳>/` 或删除，永久数据（`decision_audit.jsonl` / `serial_progress.json` / `recent_results.json` / `投递汇总.html`）不动。详见「运行中间产物收尾」一节 |
| 3 | 决策写入静默失败：`_dump_decision` 里 `except Exception: pass` 把按索引落盘的异常吞掉，决策没写进去也没有任何提示，`decide` 可能读到上一条的旧决策 | 去掉静默：落盘异常改为打印告警并累计失败计数（`_DECISION_DUMP_ERRORS`）；落盘前断言载荷（`data` 为 dict 且非 None 且非空、`decision` ∈ `APPROVE/REJECT/NEED_JD`、`jobId` 非空），不通过即明确报错并给出处置建议；`decide` / `write-decision` 侧补齐 jobId 后调用 `_dump_decision_checked`，断言失败不再中断主流程也不静默。注：断言只对索引决策（`index > 0`）生效，`decision.json` 兼容镜像保持宽松。`step_read` 的三条自动跳过分支（岗位失联 / 重复投递拦截 / 规则排除）同样走 `_dump_decision_checked`：队列允许无 jobId 的岗位进入，命中跳过时断言必然失败，此时只告警计数、不写非法索引决策、不中断整批读取，控制台按返回值区分是否真的写出了 decision |
| 4 | 文档与实现不一致：`--extra` 只在示例注释里出现、没有独立参数条目；每日目标写成「基础 + 临时」，与代码里 `max(基础日目标, 已投数) + extra` 的补偿逻辑不符；初始化目标输出没有拆解说明 | `SKILL.md` 新增「命令行参数」表，`--extra` 独立成条并写明 `max(基础日目标, 今日已投) + extra`；`--step init` 打印目标拆解（基础 / 今日已投 / 临时配额 / 生效目标四项）并在已投超基础目标时提示用 `--extra` |

### 二次复核加固：测试环境隔离、并发自检、锁释放不静默（26.12.15-b）

26.12.15-a 出包前的二次复核把「测试本身」也查了一遍，查出的都不是投递逻辑缺陷，而是「测试环境不可靠 → 结论不可信」，一并修掉：

| # | 问题 | 现象 | 修复 |
|---|---|---|---|
| 1 | `tests/conftest.py` 预建了 `config.option.basetemp` 指向的目录 | pytest 的 `TempPathFactory.getbasetemp()` 对显式 basetemp 执行 `mkdir(exist_ok=False)`，目录已存在即 `FileExistsError [WinError 183]`，任何用 `tmp_path` 的用例全部 setup ERROR（实测 `1 failed, 521 passed, 207 errors`） | 只独占创建"槽位"层 `run-<时间戳>-<pid>`，basetemp 改成槽位下不存在的子目录 `slot/pytest` 交给 pytest 建；状态目录 `BOSS_WORK_DIR` 放 `slot/work`（不放在 basetemp 里，否则建它等于又把 basetemp 建出来） |
| 2 | 状态目录与槽位会随反复运行无限堆积 | `%TEMP%/boss-zhipin-pytest` 一天能堆 500+ 个 `run-*`（每个含 work 状态目录，部分用例还把整个工程 copytree 进去） | 每次启动顺手清 24 小时前的旧槽位，但每次**只清 5 个**（实测一次全清会把启动卡死 10 分钟以上） |
| 3 | 套件被当成可并行 | 两个 pytest 同时跑：一边正在替换工程根文件，另一边 copytree/读取拿到半截内容，实测 `23 failed` 大批伪失败，总耗时从 275s 反常掉到 117s | 启动时扫容器内其它槽位，若其 pid 仍存活**且槽位目录是 30 分钟内的**，直接打印警告说明本次结论不可信。只判 pid 不够——pid 会被复用，实测误报过 3 个幽灵并发，所以加了新鲜度门槛 |
| 4 | `RunLock.release()` 删锁失败被静默吞掉 | `try: os.remove(path) except OSError: pass`；Windows 上杀软/索引短暂占用即 `WinError 32`，锁文件残留 → 下一轮被判「另一轮任务正在进行」 | 5 次 × 80ms 重试；`FileNotFoundError` 视为已删；仍失败明确打印路径与 `--clear` 提示，不再静默 |
| 5 | `run_lock.py --clear` 删锁失败谎报「本来就没人持锁」 | 清理失败时打印「[锁] 本来就没人持锁」，人以为清了，实际锁还在 | 区分 `FileNotFoundError`（真没人持锁）与其它 `OSError`（清理失败，退出码 4），并提示关闭杀软实时扫描/资源管理器预览后重试 |

验证：源码树串行全量 `736 passed, 3 skipped`（第二轮当时基准，0 失败 / 0 错误），新增 4 条守卫用例（并发检测正例反例、旧槽位清理、新鲜度门槛）；第三轮复核后基准升到 `745 passed, 3 skipped`，26.12.15-c 再升到 `764 passed, 3 skipped`，见后文章节。

### 第三轮复核：自我残留锁与收尾白名单（26.12.15-b）

上一版修了「锁释放不静默」「测试环境隔离」，但两处都只修到一半，第三轮复核补完：

| # | 问题 | 现象 | 修复 |
|---|---|---|---|
| 1 | `release()` 删锁失败后，同一进程再抢锁会「自己锁自己」 | 释放失败只告警、锁文件留在原地；下一次 `acquire()` 读到 `pid` 就是自己，`_holder_alive` 返回 True，报「另一轮任务正在进行（pid=自己）」——提示自相矛盾，用户只能手工 `--clear` | 新增 `_is_self_stale()`：`pid` 为本进程、`token` 为本版 `<pid>-<毫秒>` 形态、`proc_start` 与本进程一致、且该 `token` 不在 `_LOCKS` 里，四条同时成立才判自身残留并自动接管。缺一条都不接管——只看 `pid` 会误抢「同 pid 的老锁」（升级前留下的锁没有 `proc_start` / `token`），该场景已有用例锁住 |
| 2 | 收尾白名单只收了一部分现场文件 | `_runtime_artifact_groups()` 只认截图取证目录、`current_jd*.json`、`decisions/`，但 `jd_to_read.json`（待读队列，队列门禁按它提前拦岗位）、`page_window.json`（页签/落点）、`decision_last.json`（上次决策回放依据）同样把上一轮现场带进下一轮 | 新增 `runtime_state` 分组，补入 `jd_to_read.json` / `page_window.json` / `page_state.json` / `page_probe.json` / `read_log.json` / `decision_last.json` / `decision_guard.json` / `no_new_streak.json` / `batch_state.json`；注释写明「故意不收」的 `surface_cache.json`（跨轮缓存）与永久数据。首版把 `stream_progress.json` 也当成现场文件收进来，是错的，见下表第 4 行 |
| 3 | 版本注释口径不一致 | 本轮改的代码注释仍写 `26.12.15-a`，与 `SKILL.md` 的 `26.12.15-b` 对不上 | 本轮改动涉及的 10 处注释统一为 `26.12.15-b`；`26.12.15-a` 的历史注释按「当时做的功能」保留，不改写 |
| 4 | 首版白名单把投递主台账当成现场文件 | `stream_progress.json` 是 `stats_core` 的投递真源（`ProgressManager` / `report_builder` / `check_delivery_target` 全读它）。被 `clean` 清掉后，已投记录与当日目标进度一起归零，下一轮重投同一批岗位、去重失效 | 从白名单移除并写进「永久数据」；用例加两条反向锁：白名单里不得出现 `stream_progress.json`、`clean` 与 `archive` 之后台账必须还在 |

验证：单进程串行全量 `745 passed, 3 skipped`（collected 748，0 failed / 0 errors，273s）。新增 9 条用例：自我残留锁接管、当前持有中的锁不算残留、别的活进程仍被拦住、坏 pid 不误判（4 条）+ 白名单覆盖现场文件、archive 归档且永久数据不动、clean 只删白名单、keep 什么都不动、投递台账 clean/archive 后必须还在（5 条）。

### 目标拆解算术自洽与文档数字去锚定（26.12.15-c）

上一版声称修好了「目标口径」缺陷，审核实测拆解算式仍然对不上，两条都是展示/文档口径问题，**生效目标总数本身是对的**：

| # | 问题 | 现象 | 修复 |
|---|---|---|---|
| 1 | `--step init` 的拆解打印拿「放大后的配额存储值」再套 max 公式 | 设基础目标 `X`、今日已投 `X+K`、`--extra N`，存进 `daily_quota.json` 的是 `N+K`。旧打印写 `max(X, X+K) + (N+K) = 目标`，而这条算式的左边实际等于 `X+K+N+K`，与右边对不上，前后自相矛盾。`SKILL.md` 示例还写「加 N」，与程序实际输出也不一致 | `daily_quota.json` 同时落 `extra_raw`（用户原始输入）+ `extra`（存储值）；新增 `_format_target_breakdown()`，拆解一律用**原始 `--extra`**：已投 > 基础时打「已投 + 原始 extra = 目标」，已投 ≤ 基础时打「基础 + 原始 extra = 目标」，两种情况算术都能手算对上；配额文件被手改导致两个式子都对不上时，退化为只报「目标 / 已投 / 还剩」，不摆公式。`get_daily_extra_raw()` 对老配额文件无 `extra_raw` 时回退到存储值（向后兼容） |
| 2 | 文档把实现口径写错 | 旧稿把生效目标公式写成 max 形式，并注明该公式「与代码实现一致」。实际 `effective_daily_target()` 只做「基础 + 存储配额」，max 补偿是 `--extra` 入口放大存储值时完成的 | 文档改为「生效日目标 = 基础日目标 + 今日临时配额；已投超过基础目标时等价 `max(基础日目标, 今日已投) + N`」，并明确 **max 补偿由 `--extra` 入口放大 `daily_quota.json` 的存储值实现，`effective_daily_target()` 只做「基础 + 配额」、不含 max 逻辑** |
| 3 | 示例里的具体数字会被弱模型当成上限 | 旧稿在示例里用具体数字写目标与进度（本节不再复述具体值，避免二次锚定）。弱模型会把示例里的基础目标数字锚定成每日上限，没到 150 硬顶就以为到顶提前停 | 分发版文档里目标类数字一律改为 `X` / `N` / `M` 占位，并在使用示例后明确标注「文档里的所有数字都只是占位示例，不是投递上限；每日真正的硬顶是账户额度 150 份」。程序运行时打印的是你自己的真实数字，不受影响 |

> 口径提示：拆解里用的 `extra` 是**你传给 `--extra` 的原始数字**，不是 `daily_quota.json` 里的存储值。两者在「已投 > 基础目标」时本来就不相等（存储值被放大过），直接拿存储值手算会对不上，这是设计如此，不是算错。

### 停机补记 `skipped` 与 `progress.processed` 的关系（26.12.15-c 文档补充）

`target_reached` 停机补记时，剩余未处理岗位会以 `deliver_status='skipped'` 追加进 `results`，**同时其 `index` 会写进 `progress.processed`**。这是有意为之：`processed` 表示「本轮已经交代过的岗位」，补记后这些岗位已经有一条明确结论（未投递），必须记进 `processed` 才不会在下轮的「未处理」判断里被重复算进去、也不会被重复补记一遍。

副作用（原文档未写，本版补上）：**同一队列加 `--extra` 继续投时，这批 `skipped` 岗位不会自动重新进入候选**——`_next_pending_index()` 按 `processed` 跳过它们。这是当前设计行为，不是 bug。

需要重新投这批岗位时的显式做法：

```
python scripts/serial_loop.py --step reset-failed --include-skipped
```

该命令会把补记的 `skipped` 记录归档进 `failed_archive_*.json`（`skipped_results` 字段留证），从 `results` 移除，并从 `progress.processed` 移除这些 index，岗位重新回到候选。注意两点：

- 默认不带 `--include-skipped` 时 `skipped` 一条不动，历史对账口径不变；
- 若某个 index 在 `results` 里还有真实投递结果（极端台账），只清 `skipped` 记录、**不**把它从 `processed` 移除，避免误伤真实结果。

送审附包：本版按审核要求随主包附 `boss-zhipin-deliver-<版本>-tests.zip`（含 `tests/`、`README-测试物料.md`），审核方可独立复跑；买家主包仍不含 `tests/`（运行期零依赖，且测试会暴露内部实现）。

### 手册示例数字漏网与 BOM 清理（26.12.15-d）

26.12.15-c 只清了 `SKILL.md` 里的示例数字，`references/execution-manual.md` 的命令表里的 `--step init --extra` 后面跟的还是写死的具体数字——与上一条阻塞同一规矩（分发版文档示例不许出现具体目标数字，弱模型会把它锚定成固定值或上限）。本版处理两处，**不改任何逻辑代码**：

| # | 项 | 处理 |
|---|---|---|
| 1 | `references/execution-manual.md` 命令表里 `--extra` 后跟写死数字 | 改为 `--extra X`，并补注「`X` 换成你自己的数字，示例里的数字不是上限」；全文复查 `--extra` 与基础目标后的数字示例，其余命中均为历史缺陷记录里的实测规模（如真投 20 份、账户上限 150 份），不构成目标示例，保留原样 |
| 2 | `SKILL.md` 文件头 BOM 回潮 | 再次以 UTF-8 无 BOM 形式写回，`SKILL.md` 首字节恢复为 `---`。出包脚本只处理注释剥离，不会重置编码，若用带 BOM 的编辑器写回会再次引入，后续编辑后需随手确认 |

### 空占位遮蔽决策、旧决策误投与 init 跨日残留（26.12.19-a）

26.12.15-d 发布后现场出现一次阻断性事故：`decisions/` 里残留上一轮的 79 个 4 字节空占位文件，本轮主文件 `decision.json` 已有合法决策（APPROVE + reason + jobId），`decide` 却读了空占位文件直接判空返回，报「无决策可校验」不投递，退出码还是 0，本轮实际少投 1 份，最后靠人工复制文件绕过。同目录另有 2 个上一轮的非空决策，队列落到同序号时会被直接采用。本版按四条约束修复，**这是默认行为变更，升级后需知悉**：

| # | 问题 | 根因 | 修复 |
|---|---|---|---|
| 1 | 空占位文件遮蔽合法决策 | `_clear_decision_file(index)` 清槽走 `_safe_clear()`，实现是往文件里写 `null`。于是每清一次槽就留一个 4 字节占位文件，跨轮累积；而 `step_decide` 只要发现 `decisions/decision_<N>.json` 存在就优先读它，读到空 dict 立刻 `return False`，从不回看主文件 | `decide` 决策源改为「槽位可用才用槽位」：槽位内容为空（`null` / `{}` / 空串）**或缺 `jobId`**（无法证明属于本条目标岗位）时，回退主文件 `decision.json`；清槽改为 `unlink` 删除本槽文件，不再写占位，从源头堵住空文件 |
| 2 | 旧决策误投风险 | 上一轮的非空决策（含旧 `jobId`）留在同序号槽位，新队列落到同一序号就被采用；旧实现只有 `strict_jd_gate` 的岗位错位比对兜底，该开关关闭时无任何防护 | 采用决策前校验 `jobId`：决策里的 `jobId` 与本条目标岗位都非空且不一致时**硬拦截**，打印双方 jobId 与处理建议，不投递、不写记录，退出码 3；该拦截不受 `strict_jd_gate` 影响 |
| 3 | init 未做跨日代次隔离 | `init` 只重置 `batch_state`、页面状态与 `current_jd`，`decisions/` 与 `current_jd_<N>.json` 序号快照原样留下，新旧状态混杂（26.12.15-d 的 `finalize-artifacts` 默认 `keep`，decisions 本来就保留，所以 init 侧更不能缺） | 新增 `_init_rotate_stale_state()`：把上一轮的 `decisions/` 整目录与 `current_jd*.json`、`decision*.json` 运行快照移入 `archive/init_<时间戳>/`，与当前代次彻底隔离。**永久数据不动**：投递台账 `stream_progress.json`、`decision_audit.jsonl`、投递汇总、`decision_guard.json` 一律保留 |
| 4 | 无决策可校验却以 0 退出 | `step_decide` 判空后 `return False`，CLI 不看返回值，一律 0 退出，上层把「没投」当「跑完了」 | 该分支改为打印 `FAILED(no_decision)` 并置失败标记，CLI 以退出码 3 退出；旧 jobId 拦截同样以 3 退出。其余失败分支（tab 校验、队列门禁、无效决策值）维持原退出码不变 |
| 5 | `--extra` 帮助未写负数 | 帮助文本只说「加减投递目标」并给了具体数字示例 | 帮助文本明确「正数追加、负数临时降额、`0` 清除」，示例数字一律用 `X` 占位 |

### 默认行为变化（升级对照）

| 项 | 26.12.15-d 及更早 | 26.12.19-a |
|---|---|---|
| 清槽 | `decisions/decision_<N>.json` 被写成 `null`（4 字节占位） | 直接删除本槽文件；`decision.json` 兼容镜像仍按原语义清成 `null`（`decide` 已有回退逻辑，不会遮蔽） |
| `decide` 读决策 | 槽位文件存在即优先，空就判空返回 | 槽位非空且有 `jobId` 才用槽位；否则回退主文件 |
| 旧 `jobId` | 仅 `strict_jd_gate` 开启时兜底 | 无条件硬拦截 + 退出码 3 |
| 无有效决策 | 打印提示，退出码 0 | `FAILED(no_decision)`，退出码 3；槽位与主文件「都不存在」同样适用（26.12.19-b 补齐） |
| `init` | 不动 `decisions/` 与序号快照 | 整批归档到 `archive/init_<时间戳>/`，多出该归档目录属正常现象 |
| `--extra` 文案 | 「加减」，带具体数字示例 | 明示支持负数降额，示例用 `X` 占位 |

> 若上一轮确实需要继续复用某条决策，不要在 `init` 之后手工把文件搬回 `decisions/`：直接按 `read` → `write-decision --index N` 重新落盘即可，避免又造出一个跨代文件。

验证：源码树单进程串行全量 `776 passed, 3 skipped`（collected 779，0 失败 / 0 错误，86.81s）。新增 12 条用例：空占位回退（`null` / `{}` 两种形态、缺 `jobId` 不信任槽位）、旧 `jobId` 硬拦截（槽位命中、回退主文件后命中）、无决策 `FAILED` 与非 0 退出（含 CLI 退出码映射的源码锁）、失败标记按次重置、清槽不留占位、init 归档（decisions 与序号快照归位、永久数据保留、连跑两次无残留）；另调整 2 处旧断言（`test_261212_decision_split` 清槽期望由「读回 None」改为「文件不存在」、`test_audit_traceability` 空决策文案由「无决策可校验」改为 `FAILED(no_decision)`）。

### `decide` 前置分支静默成功（26.12.19-b）

26.12.19-a 复审留了 1 条阻塞：无决策必须非 0 退出这条只修了一半。`step_decide` 里有两处会走到「本条没有可用决策」——**后置**一处（读到空决策）已按 `FAILED(no_decision)` + 退出码 3 处理，**前置**一处（槽位文件与主文件都不存在）仍是老写法：打印一行提示就 `return False`，不打失败标记，CLI 照旧 0 退出，上层把「静默没投」当「跑完了」。

这条路径不是理论问题：本版做 init 代次隔离后，`init` 会把 `decision.json` 归档进 `archive/init_<时间戳>/`，归档完成到 `write-decision` 落盘之间只要误跑一次 `decide`，就会正好命中这个前置分支——恰好是最该报错停下的时刻，却什么都不报。

本版把前置分支并入同一口径：

| 项 | 26.12.19-a | 26.12.19-b |
|---|---|---|
| 两文件全不存在 | 打印「ERROR: 决策不存在，AI尚未做决策」后 `return False`，退出码 0 | 打印 `FAILED(no_decision)`（含两文件均不存在的说明与处理指引），置失败标记，退出码 3 |
| 与后置分支文案 | 两套措辞，上层脚本只能识别其中一套 | 统一为 `FAILED(no_decision)`，两种入口同一判据 |
| 申报一致性 | 文档写「无有效决策退出码 3」，实现只覆盖一半，与申报矛盾 | 实现与 `SKILL.md`、`references/execution-manual.md` 的申报一致 |

补 1 条用例锁死该路径：两文件全不存在时断言 `step_decide` 返回 False、输出含 `FAILED(no_decision)`、旧提示「ERROR: 决策不存在」不再出现、`_decide_exit_code() == 3`。用例放在 `tests/test_261219a_decide_placeholder_and_rotation.py` 的无决策分组内（文件名沿用该批次，便于与同批约束一起复核），**不改动其余任何逻辑**。

现场实测：临时工作目录下两文件均不存在，执行 `--step decide --index 1`，输出 `FAILED(no_decision)` 与「退出码 3」，进程退出码 `3`。

验证：源码树单进程串行全量 `777 passed, 3 skipped`（collected 780，0 失败 / 0 错误）。新增 1 条，其余用例与 26.12.19-a 完全一致。

### 决策写入 jobId 错配（26.12.20-a）

> 本版确立的三处回退顺序已于 26.12.21-b 收敛为「队列单源」，`current_jd_<N>.json` 降级为阅读缓存，详见下一节。

现场表现：先 `read --indices 1,3,5` 一次读多条 JD，再逐条 `write-decision --index 1`、`--index 3`、`--index 5`。批量读会把全局快照 `current_jd.json` 覆盖成**最后一条**岗位（本例是第 5 条），而 `write-decision` 在决策里没有 jobId 时只从这份全局快照回填——于是第 1 条决策被写上了第 5 条的 jobId。落盘成功、没有任何报错，`decisions/decision_1.json` 看起来也完全正常。（26.12.21-d 起这个全局快照已彻底移除，本条 JD 只落 `current_jd_<N>.json` 并只按序号取用，这类串条从结构上不再可能。）

后果分两层：`decide` 阶段按 jobId 与本条目标比对，直接按「岗位错位」拒投，本轮少投；更麻烦的是决策文件里躺着别人的 jobId，事后按文件核对会得出与事实相反的结论。**本版修的就是这个回填与校验，不改投递判定口径。**

| # | 根因 | 修复 |
|---|---|---|
| 1 | 回填优先级错：缺 jobId 时先看全局 `current_jd.json`，从不看本条自己的序号快照 | 本版把回填改为「本条序号快照 → 队列第 N 条」两级；26.12.21-d 起全局 `current_jd.json` 的回退分支与文件本身一并删除，现行回填顺序只有两级：`current_jd_<N>.json` → 队列第 N 条，身份只认队列、读取时刻只认本条快照。**本行提到的「全局快照第三级」只是当时版次口径，现已不存在，不要按它操作** |
| 2 | 只回填不校验：回填到什么就写什么 | 落盘前做一致校验：决策 jobId 与本条目标 jobId 都非空且不一致时**拒绝写入**，打印双方 jobId、队列指向与补救做法，退出码 1，且不留半成品决策文件 |
| 3 | 宿主 AI 明知是哪个岗位也只能靠猜 | 新增 `--job-id`，显式传目标岗位标识即可跳过全部回填；显式值同样参与上面的一致性校验，冲突一样拒写 |

命令行用法：

```
python scripts/serial_loop.py --step write-decision --index 1 --decision APPROVE --reason "..." --job-id jid_xxx
```

`--job-id` 可省略：省略时按「本条序号快照 → 队列第 N 条」两级回填，并在落盘前打印回填来源（序号快照 / 队列），便于当场核对；全局 `current_jd.json` 已于 26.12.21-d 退场，不再是回填来源。显式传入时不回填，只校验。

现场实测（临时工作目录，未动已生效目录）：批量读 1、3、5 后执行 `--index 1`，输出「已回填 jobId（来源 current_jd_1.json）: jid_1」并正确落盘；执行 `--index 2 --job-id jid_3`，退出码 `1`，提示「决策 jobId=jid_3 与第 2 条目标不一致（队列第 2 条指向 jid_2）」，`decision_2.json` 未生成。

验证：源码树单进程串行全量 `794 passed`（collected 794，0 失败 / 0 错误 / 0 跳过，62.78s）。新增 14 条用例：批量读后按序号回填仍绑本条、逐条写入不串味、序号快照缺失时回落队列、全局快照仅序号一致才采用、显式 jobId 冲突拒写且不留文件、显式 jobId 匹配正常落盘、兼容镜像仍写、辅助函数边界。除 `scripts/serial_loop.py` 与本文档外无其他改动。


### 自动跳过计入本轮已处理、份数收尾口径（26.12.22-b）

**一、read 阶段自动跳过的条目，现在当场计入本轮已处理（问题 A，代码改动）。**

现场表现：一轮 X 条处理下来，页面错位、重复投递、规则排除这三类在 `read` 阶段就自动跳过的岗位，`--step status` 的已处理数里没有它们，调用方只能事后逐条补跑 `--step decide` 才把账面补齐。

根因：`step_read` 里那三条自动跳过分支只写了 `decision.json` 与 `current_jd_<N>.json` 占位快照，从不写 `serial_progress.processed` 与 `results`；`processed` 原先只在 `step_decide` 里写。

本版做法：

- 三条分支（`drift` 页面错位 / `dup` 重复投递 / `rule_skip` 规则排除）在写完占位快照后调用 `_record_auto_skip_in_progress()`，当场把该索引写进 `processed`，并在 `results` 追加一条 REJECT 记录：`deliver_status='skipped'`、`skip_kind='auto_skip'`、`auto_skip_kind` 标明具体分支、`reason` 写清跳过原因，岗位身份字段与正常决策记录一致。
- 按索引去重：同一条重复调用不会双计；该索引已有结果记录时不覆盖、不追加。
- 与停机补记分开：停机补记写的是停机码（如 `target_reached`），自动跳过统一写 `auto_skip`，两套口径互不干扰，`reset-failed` 那类清理不会一边清得掉一边清不掉。
- 决策文件处理：记账后清掉 `decision.json` 兼容镜像（避免下一条 `decide` 在自己槽位缺失时把上一条的 REJECT 当成自己的决策），保留 `decisions/decision_<N>.json` 索引槽位，批量预写的其它槽位一条不动。
- 幂等短路：对已自动记账的索引再跑 `--step decide`，只打印「已在 read 阶段按规则自动跳过并计入已处理」加跳过原因，然后提示下一条，不重复记账、不投递、不改进度、不打 `no_decision` 失败标记。人工决策的条目完全不受影响。
- 下一步提示：三条分支不再提示「对同一条跑 decide」（那条已经处理完了），直接给下一条待读索引，没有下一条就提示 `--step finish`。规则排除的岗位本身也算作待读，避免被跳过后漏记账。

**二、投满你指定的份数要自己收尾（问题 E，仅文档）。** 见前文「投满本轮份数就收尾」一节：代码只认画像目标与临时配额，口头份数需要你在投满时立刻 `--step finish`。代码未改。

**三、历史章节的旧回填口径已清理（问题 C，仅文档）。** 26.12.20-a 那节的表格与 `--job-id` 说明里还留着「全局快照第三级」的回填说法，与 26.12.21-d 已彻底移除全局快照的事实冲突。已改成现行的两级回填：本条序号快照 → 队列第 N 条，并注明旧口径不再适用。

**四、轮次键一轮内不变（问题 D，注明，不改代码）。** 见「轮次级幂等」下的补注：`round_key` 是判重前提，不能随刷新改。

**五、问题 B 与历史 Bug1-5 不动。** 均已在前序版次修复并验证，本轮无新增线索，不改代码、不改测试。

验证：源码树与打包后干净解压目录各跑单进程串行全量，均为 `922 passed, 3 skipped`（collected 925，0 失败 / 0 错误 / 0 异常退出）。新增 `tests/test_261222b_auto_skip_counted.py` 11 条。

### 全局快照退场与批量读上限（26.12.21-d）

**一、全局 `current_jd.json` 彻底移除。** 岗位身份只认 `jd_to_read.json` 队列，JD 正文与读取时刻只按条目落 `current_jd_<N>.json`，两者之间不再有第三个「最近一条」的快照。整包升级、无老版本兼容包袱，所以直接删而不是加兼容分支：

- `--step read` 只落本条 `current_jd_<N>.json`，不再写全局快照；读失败也不再拿上一条的正文兜底。
- `_guard_decision` 删掉「per-index 快照缺失就回退全局 `read_ts`」的兜底，缺本条快照一律拒写并提示重新 `read` 本条；理由很直白——全局快照只剩最后一条，拿别条的读取时刻给本条放行，比缺基准更危险。
- `--step init` 与 `--finalize-artifacts` 的收尾白名单不再涉及该文件，工作目录里不会再产生这个文件；旧目录里残留的同名文件不会被任何步骤读取。
- `current_jd_序号.json` 与 `jd_to_read.json` 两个主结构未改动。

**二、批量读 5 条硬上限。** `--indices` 超过 5 条直接拒绝执行（退出码非 0、一条都不读、不做静默截断），并打印建议批次；读法上强制「读完一批立刻逐条写判断，写完再读下一批」，写判断前记不清细节必须回读落盘的 `current_jd_<N>.json` 原文，禁止凭压缩后的会话记忆判断。原因见新增小节「批量读的硬规矩」。

**验证**：`849 passed, 3 skipped`（干净解压的 tests 物料包内单进程串行复跑，0 failed / 0 errors），新增 15 条用例（`tests/test_261221d_global_jd_removed_batch_cap.py`）。

### 岗位身份单一事实来源重构（26.12.21-b）

缘由：26.12.20-a 让缺 jobId 时在 `current_jd_<N>.json`、队列、`current_jd.json` 三处之间依次回退，事后再补一层「错配就拒写」的校验。同一件事有两个以上权威来源，判定就会退化成「哪个来源更可信」——缓存残留、缓存被改写、队列与缓存不同步，任一情况都得再加一道门禁，等于在错的地基上继续叠补丁。本版把来源收敛成一个：**岗位身份只认本轮待投队列**。

| 项 | 26.12.20-a | 26.12.21-b |
|---|---|---|
| 身份来源 | `current_jd_<N>.json` → 队列第 N 条 → `current_jd.json`（依次回退） | 仅队列第 N 条；取不到返回空串，直接拒写 |
| `current_jd_<N>.json` 的角色 | 身份凭证（首选来源） | 纯阅读缓存：只承载本条 JD 正文与本条读取时刻，不参与身份判定 |
| 落盘前校验 | 与序号缓存、队列双向比对，列出全部错配来源 | 只做「决策 jobId 等于队列第 N 条」单一比对，不一致或队列缺失即拒写 |
| APPROVE 的读取时刻基准 | 全局 `current_jd.json`（批量读后可能已不是本条） | 本条 `current_jd_<N>.json`；缺失即拒写（26.12.21-d 起不再回退全局） |
| 熔断事件里的 index / jobId | 取自 JD 文件里的字段 | 同样只取队列身份 |

改动的函数（`scripts/serial_loop.py`）：

- `_resolve_job_id_by_index`：删掉从序号缓存与 `current_jd.json` 回填身份的全部分支，只读队列；取不到返回空串，交落盘前校验拒写（26.12.21-d 起该全局文件本身也不再产生）。
- `_check_decision_job_binding`：删掉与序号缓存的双向比对及相应告警文案，只比对队列。
- `_guard_decision`：新增 `index` 入参；读取时刻只取本条阅读缓存 `current_jd_<N>.json`，缺失即拒写（26.12.21-d 起删除回退全局 `current_jd.json` 的兜底）。「必须 read 后才能 APPROVE」与「读后 15 分钟过期」两道语义一条都没放宽：本条缓存过期、读后间隔不足、本条缓存不在，照旧拒写。
- `step_write_decision`：index 在进门禁之前先定好（读取时刻要按本条取），拒写提示里的补救动作改为核对队列第 N 条。

行为变化只有一处：以前靠序号缓存「救回来」的写入，现在若队列取不到第 N 条，会明确拒写而不是拿缓存里的 id 落盘。队列由 `build-queue` 落盘、`read` 时校验，正常流程下不会取不到；一旦取不到就说明本轮队列已失真，此时拒写比写一份绑错岗位的决策安全。

用例改写（`tests/test_261220a_write_decision_jobid_binding.py`，文件名沿用该批次，便于与同批约束一起复核）：删掉依赖缓存回填身份的用例组，改为四组新断言——队列缺失即拒写（队列文件缺失、条数不足，缓存与全局文件都在也不放行）；队列第 N 条与决策 jobId 不一致即拒写（缓存里写着一模一样的 id 也不能洗白）；序号缓存被篡改（jobId 与 index 字段同时改写）或整体缺失，落盘身份仍取队列；批量读多条后读取时刻取本条（本条刚读过而全局已是很久以前，写入不受影响；本条已过期时即便全局很新也拒写）。

验证：源码树单进程串行全量 `808 passed, 3 skipped in 125.36s`（collected 811，0 失败 / 0 错误；3 条按 WebBridge 在线与否跳过的用例与 20-a、21-a 为同一批）。该测试文件内 20 条用例全部通过；`tests/test_audit_traceability.py` 里两条依赖旧回填口径的用例已按队列单源改写。除 `scripts/serial_loop.py`、上述测试文件与文档外无其他改动；不触碰投递台账与运行时画像。


### 标题硬排除词表精简（26.12.11-e）

`HARD_EXCLUDE_TITLE` 里「麻将」删除（现在 23 条 → 删后 22 条），与之前删「棋牌」同一口径：通用硬排除不拦买家可能要投的岗，该类行业偏好改用画像 `off_direction_words` 配置。只删「麻将」这一个词，不顺带改其他默认行为。

### 运行锁 POSIX 兼容与测试数字对账（26.12.11-d）

送审复核在非 Windows 环境按 README 步骤复现测试，得到 `682 passed, 5 failed, 4 skipped`，与声明的 `691 passed` 不符。5 条失败全部是 `run_lock.py` 在 POSIX 下的真实缺陷（不是环境误报），本版修复；同时把历史测试数字对账与既有一批失败的逐条明细写清楚。

运行锁两处修复：

| 项 | 旧实现（POSIX 缺陷） | 26.12.11-d |
|---|---|---|
| `_pid_alive` 对超范围 pid 崩溃 | 非 Windows 分支 `os.kill(pid, 0)` 只捕获 `OSError`；pid 超出 `pid_t` 表达范围（如 4294967294，即残留锁用例伪造的死 pid）时 CPython 抛 `OverflowError`（它不是 `OSError` 子类），直接崩溃 → 用例失败 3 条 | 一并捕获 `(OSError, OverflowError)` 返回 False；顺带补 `PermissionError`（进程存活但属别的用户）按存活处理 |
| `_proc_start_epoch` 非 Windows 恒 None | 只有 Windows 的 `GetProcessTimes` 实现，Linux/macOS 上一律返回 None → 锁记录缺创建时间、pid 复用判定退化，用例失败 2 条、跳过 1 条 | 补 Linux 实现：`/proc/<pid>/stat` 第 22 字段 starttime（滴答）÷ `SC_CLK_TCK` + `/proc/stat` 的 btime 换算 epoch。解析按「最后一个右括号」切分，进程名含空格/括号也不取错字段。macOS 等无 `/proc` 平台仍返回 None，相关用例按平台跳过 |

新增 3 条 `/proc/<pid>/stat` 样本解析纯函数用例（普通进程名 / 名字含空格括号 / 畸形输入），任何平台可跑，故测试总数 691 → 694。

历史测试数字对账（collected 口径，各版均可从 `AGENT_LOG.md` 与测试文件按函数计数核对）：

| 版本 | collected | passed | failed / skipped | 变动 |
|---|---|---|---|---|
| 26.12.09-a | 775 | 772 | 0 / 3 | — |
| 26.12.09-b | 665 | 658 | 7 / 0 | −123：下线会话核对时删除 `chat_verify` 相关 10 个测试文件（AST 实测合计 123 个测试函数）；+13：JSON 健壮性新用例 |
| 26.12.10-a | 669 | 669 | 0 / 0 | +4：措辞与停机结论断言 |
| 26.12.10-b | 677 | 677 | 0 / 0 | +8：干净开页/跨天过期等 |
| 26.12.11 | 691 | 687 | 4 / 0 | +14：占位快照/回顶续投等 |
| 26.12.11-b/c/d | 691 → 694 | 691 → 694 | 0 / 0 | +3：本版 /proc 解析用例 |
| 26.12.15-a | 732 | 729 | 0 / 3 | +35：停机补记、运行产物收尾、决策落盘加固、`--finalize-artifacts`、守卫用例 |
| 26.12.15-b | 748 | 745 | 0 / 3 | +16：第一轮 +7（run_lock 释放重试 / 释放彻底失败告警 / `--clear` 失败退出码 4 共 3 条；并发检测正反例、旧槽位清理、pid 复用不误报、新鲜度门槛共 4 条；两组用例补全局状态隔离 fixture，不计用例数），第三轮 +9（自我残留锁接管 / 当前持有不算残留 / 别的活进程仍拦住 / 坏 pid 不误判 共 4 条；白名单覆盖现场文件 / archive 保留永久数据 / clean 只删白名单 / keep 不动 共 4 条；投递台账不得被收尾清掉 1 条） |
| 26.12.15-c | 767 | 764 | 0 / 3 | +19：拆解打印算术自洽 5 条（已投超基础用原始 extra / 未超基础用基础 / 无配额只报基础 / 台账被手改退化为不摆公式 / 负配额照实打）+ 配额留痕与兼容 4 条（存储值与原始值并存 / 原始值缺省等于存储值 / 老文件无 `extra_raw` 回退 / 跨天失效与 0 清除）+ 补记 skipped 回收 5 条（默认不清 / `--include-skipped` 清回候选并归档 / 有真实结果时不误移 processed / 无 skipped 时空跑 / CLI 暴露参数）+ 文档口径守卫 4 条（禁旧「实现一致」口径 / 必须有「示例数字不是上限」与 150 硬顶 / 旧具体数字不得复现 / `--include-skipped` 与 processed 副作用必须入档） |
| 26.12.15-d | 767 | 764 | 0 / 3 | +0：仅文档与编码，无代码变更。`references/execution-manual.md` 命令表 `--extra` 后的写死数字 → `X` 占位并补「不是上限」注；`SKILL.md` 去 BOM（首字节恢复 `---`）。用例总数与 26.12.15-c 持平 |
| 26.12.19-a | 779 | 776 | 0 / 3 | +12：空占位回退 3 条（`null` 占位回退主文件 / `{}` 同 / 槽位缺 `jobId` 不信任）+ 旧 `jobId` 硬拦截 2 条（槽位命中 / 回退主文件后命中）+ 无决策非 0 退出 3 条（`FAILED(no_decision)` 标记 / CLI 退出码映射源码锁 / 失败标记按次重置）+ 清槽不留占位 1 条 + init 代次隔离 3 条（归档 decisions 与序号快照 / 永久数据保留 / 连跑两次无残留）；另调整 2 处旧断言 |
| 26.12.19-b | 780 | 777 | 0 / 3 | +1：槽位与主文件全不存在时也必须 `FAILED(no_decision)` + 退出码 3（`step_decide` 前置分支补齐，原实现静默 0 退出）。除该前置分支与文档外无逻辑变更 |
| 26.12.20-a | 794 | 794 | 0 / 0 | +14：决策写入 jobId 绑定（批量读后按序号回填、逐条写入不串味、快照缺失回落队列、全局快照仅序号一致才采用、显式冲突拒写、显式匹配落盘、兼容镜像、辅助函数边界）。collected 780 → 794；26.12.19-b 有 3 条按 WebBridge 在线与否跳过的用例，本轮本机 daemon 在线实跑通过，故 passed 由 777 升到 794（离线复跑为 `791 passed, 3 skipped`） |
| 26.12.21-a | 805 | 802 | 0 / 3 | +11：用户反馈三问题修复（`tests/test_261221a_orphan_guard_budget.py`）：同一份 JD 反复批熔断 / 不同 JD 连续批不熔断 / 熔断窗口到期自动解除 / 旧版 guard 无时间戳兼容 / 滚动预算续期与封顶 / 孤儿分类 4 种状态 / rebind 命中与未命中 / 缺参报错。collected 794 → 805；3 条 skipped 与 20-a 为同一批按 WebBridge 在线与否跳过的用例（离线口径 `802 passed, 3 skipped`，daemon 在线时为 `805 passed`）。同版另将 `SKILL.md` 去 BOM、换行统一回 LF，与 26.12.20-a 一致 |
| 26.12.21-b | 811 | 808 | 0 / 3 | +6：岗位身份单一事实来源重构（`tests/test_261220a_write_decision_jobid_binding.py` 由 14 条改写为 20 条）：队列缺失拒写 2 条 / 队列第 N 条与决策不一致拒写 2 条 / 缓存被篡改或缺失不影响身份 3 条 / 批量读后读取时刻取本条 3 条 / 解析函数只认队列与纯函数边界 10 条。另 `tests/test_audit_traceability.py` 2 条改成显式 `--index` 按队列取身份。collected 805 → 811；3 条 skipped 同前（离线口径 `808 passed, 3 skipped`，daemon 在线时同值） |
| 26.12.21-c | 836 | 833 | 0 / 3 | +25：用户反馈核查报告确认的四项真实问题修复（`tests/test_261221c_fatal_dialog_budget_doc.py`）。**Bug4 每日 150 上限弹窗漏检**（原判 unknown、本该停机却继续跑）：探针由「正文与弹窗混排后整体截断 3000 字」改为返回 `{dialogs, body}`、由 Python 侧「弹窗优先占 1500 字、正文只吃剩余预算」拼装，选择器补入 `.zp-start-chat-block-dialog` 与 `[class*="chat-block-dialog"]`，探针命中的若是上限文案则不再被画像不适配分支吞成 skip —— 覆盖 17 条（探针结构 2 / 文本拼装 7 / 判定分流 8）；**死常量** `APPROVE_BURST_LIMIT = 6` 删除（全仓无引用，仅留说明注释）2 条；**`next-batch` 续期提示**补「预算自动 +50 续期、封顶 600、`pool_incomplete` 与 `scroll_budget_exhausted` 分流」，上限由常量算出 3 条；**`SKILL.md` 预算口径**统一为 450 并写明 +50 续期/封顶 600，与代码一致性守卫 3 条。collected 811 → 836；3 条 skipped 同前。**审包整改（同日回改，版本号仍为 26.12.21-c）**：①死常量的删除说明注释原被出包脚本的注释剥离流程整段剥掉（`tools/comment_stripper.py` 未设白名单），已加 `# @keep` 保留机制并在残留自检中放行，重打后包内仍带这四行注释；②`references/execution-manual.md` 头部生成式内容标注块，以及 `SKILL.md`、该手册尾部的 AI 生成字样已清除；③`scripts/serial_loop.py` 换行由 CRLF 统一回 LF（仅换行，代码未改）。整改后在干净解压的 tests 物料包内原样复跑单进程串行全量：`833 passed, 3 skipped`，0 failed / 0 errors（单次约 2 分钟） |
| 26.12.21-d | 852 | 849 | 0 / 3 | +15：全局快照退场与批量读上限（`tests/test_261221d_global_jd_removed_batch_cap.py`）：源码中全局快照引用只剩变更说明、模块无 `CURRENT_JD` 符号 3 条 / 只留旧全局快照时 APPROVE 拒写 2 条 / 读取时刻只取本条 `current_jd_<N>.json` 1 条 / 超过 5 条拒绝执行且一条不读 2 条 / 刚好 5 条照常执行且不落全局快照、缺快照中止后续读取、队列身份不符中止、上限文案取常量 4 条 / 文档硬规矩与旧口径清理 3 条 |
| 26.12.22-a | 914 | 911 | 0 / 3 | +62：汇总页「逐条只重建、每轮结束只打开一次」+ 轮次键微秒级时间戳叠随机后缀、`--step init` 无条件清占位文件 + fatal 检测有条件重试。`tests/test_261222a_auto_open_summary.py` 由 25 条改写为 43 条（逐条 `decide` 刷新必须是 `open_after=False` 且函数体内无任何打开调用 / `refresh_summary_and_open` 默认不打开 / 逐条阶段不得占用轮次打开权 / 轮次结束打开且仅一次 / 同一轮多结束路径接连触发与重复 `step_finish` 只弹一次 / 轮次占位文件 `O_EXCL` 只抢到一次 / 状态文件损坏按新轮处理 / `--step init` 与「结束后继续投递」才允许再打开 / 时钟钉死时轮次键仍两两不同 / 同毫秒连续重置键不重复 / 撞键场景重置仍清旧占位文件并照样打开 / 清理只认 `summary_open_*.flag`、同名目录与其它文件不动 / 连续六轮 init + finish 每轮各打开一次 / `BOSS_NO_AUTO_OPEN=1` 全程不启动程序也不占打开权 / 启动器抛错、缺程序、非零返回码、超时均只告警 / 打开异常不改 `step_finish` 返回值与退出码 / 必须先写盘再打开）；`tests/test_261222a_fatal_retry.py` 19 条与上一版一致（首次命中不重试 / 干净页面零等待且不触达 `time.sleep` / 调用方线索与关键词与弹窗节点分别触发重探 / 重探命中即返回 / 次数与累计 3 秒封顶 / 预算为 0 时不等待 / 信号消失提前收手 / `_fatal_scan` 单次无等待 / 探针 dialog 解析 / 疑似理由集合 / 重试参数默认值兼容）。collected 852 → 914；3 条 skipped 与 21-d 同源 |
| 26.12.22-b | 925 | 922 | 0 / 3 | +11：read 阶段自动跳过当场计入本轮已处理（`tests/test_261222b_auto_skip_counted.py`）：写 `processed` 与单条 REJECT 结果且身份字段齐全 / 重复调用不双计 / `skip_kind` 与停机补记停机码分开 / 已有结果记录不被覆盖 / 记账后清决策镜像但保留索引槽位 / 其它预写决策不受影响 / 自动跳过条目重复 `decide` 只短路不记账也不打 `no_decision` / 人工决策条目不短路 / 短路判据排在页签校验之前 / 三条分支都记账并给出下一条提示且正常读取路径的 decide 提示保留 / 规则排除岗位本身仍算待读。文档侧同步清理 26.12.20-a 残留的「全局快照第三级」回填口径，新增「投满本轮份数就收尾」与「轮次键一轮内不改」两条口径。collected 914 → 925；3 条 skipped 与 22-a 同源 |

26.12.15-a/b 的数字均为**单个 pytest 进程串行跑完**的结果（`python -m pytest tests -q`，约 4.5 分钟）。跑之前请注意三件事，否则结论不可信：

1. **不要同时跑第二个 pytest**。大量用例会整体 `copytree` 工程目录并读写工程根状态文件（`run.lock` / `serial_progress.json` / `page_window.json` / streak 与配额文件），两个进程并行会互踩。26.12.15-b 起 `tests/conftest.py` 会在检测到另一个 pytest 同时在跑时直接打印警告，看到该警告本轮失败结论一律作废。
2. **跑的过程中不要编辑工程里的文件**（改文档、改脚本、重新出包都不行）。同一批用例实测：干净串行 `745 passed`（273s，0 失败）；边跑边改工程或并行着跑，同一套代码出现过 `8 failed` / `23 failed` / `25 failed`，耗时反而掉到 117~125s（大量用例提前炸掉），失败集中在 `run_lock` / `atomic_io` / `json_read_robustness` / 状态类用例上，全是伪失败。
3. 26.12.15-b 给 `test_run_lock.py` 与 `test_261208e_struct_cleanup.py` 加了两条 autouse fixture：每条用例前后清空 `run_lock._LOCKS`、把被替换的 `os.remove` 复位，压制「前序用例污染 → 整组锁用例集体失败」这条最常见的伪失败路径。**这类污染并不能 100% 挡住，失败时先按上面两条自查。**


落差核对（供按文件复核）：collected 口径 775 → 677 差 −98 = −123（会话核对整批下线）+ 13 + 4 + 8（后续各版新增）；大管家问的 passed 口径 772 → 677 差 −95，在这 −98 之上还差 +3，即 09-a 当轮 WebBridge 离线临时跳过的 3 条用例在后续全量跑中未再跳过。677 之后的 +14 是 26.12.11 版新增，恢复到 691。

「既有失败」（26.12.11 轮 4 条 failed 与 26.12.09-b 轮 7 条中同组的 4 条）逐条明细：

| # | 用例 | 当时失败内容 | 现状 |
|---|---|---|---|
| 1 | `decide` 遇空决策文件（值为 null） | 期望打「台账损坏」提示且不写记录行；实际输出先被队列代际门禁的「页面与队列重合率过低、队列已作废」占用，走不到断言分支 | 26.12.11-b 起修复（见下行根因），连续多轮 691/694 全绿 |
| 2 | `decide` 遇空决策文件（空字典） | 同上（决策文件为空字典） | 同上 |
| 3 | `decide` 遇空决策文件（空列表） | 同上（决策文件为空列表） | 同上 |
| 4 | `decide` 正常决策仍写记录 | 期望正常决策恰好写一行记录；同样被门禁输出抢先进占而断言失败 | 同上 |

根因与修复：这些用例在开发机技能根原样目录里跑，现场遗留的 `page_window.json` / `serial_progress.json` 被判定为「队列与页面不同代」，`decide` 入口先被队列门禁拦截。同版本代码换干净工作目录即全过（实测仅这两个文件 45/45），证明是环境串扰不是代码缺陷。26.12.11-b 起 `tests/conftest.py` 在收集阶段把 `BOSS_WORK_DIR` 强制指向 pytest `basetemp` 下的空目录，任何人在任何解包目录跑测试都与本机同条件。26.12.09-b 轮的其余 3 条（`test_json_read_robustness.py` 损坏决策文件子用例）同根因，同修复，一并稳定通过。

### 审核阻塞项整改：版本对齐、门禁口径恢复、决策清理与池计数收紧（26.12.12-b）

- **版本号对齐**：SKILL.md 版本升为 26.12.12-b，与包名一致（上一版包名升了、文档没升）。
- **自动取证默认恢复 off**：`rules.json` 的 `gate_mode_default` 改回 `off`，与 26.12.11-e 分发包一致。
- **`dist/plan.json` 恢复占位说明**（274 字节）：随包不带适配数据、首次联网同步的口径不变；分发包按形态重打包；语义变化实为 4 个 .py：serial_loop / recommend_loader / webbridge_client / decision_schema（rules.json / SKILL.md / 手册同步更新）；其余 20 个无语义变化的 .py 在 26.12.12-c 恢复 26.12.11-e 分发包字节，不整包漂移。
- **决策清理修复**：`_clear_decision_file(index)` 只清当前索引槽（`decisions/decision_<N>.json` 与 `decision.json` 镜像），不再遍历 `decisions/`；批量预写场景下后续预写决策不会被抹。补用例：预写两条、decide 第一条后第二条仍可读。
- **池计数收紧**：`_count_unique_cards()` 提取为空或异常按 0 计，明确降级口径、不回灌原始卡片数；底部标记路径改用唯一计数。补重复卡、提取失败、底部标记三条用例。
- **随包附 tests 包**：tests/ + tools/ + scripts/rules.json + user_profile.json + README-测试物料.md，README 含可复现运行记录。

验证：源码树全量回归 699 passed（0 失败，含 26.12.12-a 基线全部用例；离线口径 696 passed + 3 skipped）。

### 打包形态整改：主包回到 26.12.11-e 文件集、漂移声明改对（26.12.12-c）

- **主包回 33 个文件**：26.12.12-b 误将工程树整包打进分发包（新增 `dist/plan_manifest.md`、`references/` 7 份工程侧文档、`scripts/cloud_config.local.json` 共 9 个未声明内部文件）；26.12.12-c 按 26.12.11-e 文件集重打，9 个文件全部移出（工程侧文档仍留工程树，不随分发包下发）。
- **漂移声明改对**：语义变化文件列全 4 个（见上节）；其余 20 个 .py 恢复 e 版字节，分发包与工程树不再整包漂移。
- **验证数字填实**：在线 699 passed；离线口径 696 passed + 3 skipped（e2e 实测，见物料包 README 运行记录）。

### 设备指纹持久化 pin：修复「每运行一次指纹就变、激活即被判 DEVICE_CONFLICT」（26.12.12-d）

基线来自用户反馈《设备指纹漂移反馈-20261214》（macOS 15.1 / darwin-arm64 / Python 3.11.9）：`--activate` 当场成功并落盘 `device=dev-af7923…`，紧接着 `--status` 就变成「该码已绑定其他设备」，之后每次运行指纹再换一个。根因是这台机器上硬件分量（MachineGuid / SMBIOS / 主板 / 硬盘序列号）全采不到，`_device_anchor()` 返回空串，`device_id()` 退回 `legacy_device_id()`；而旧算法把 `uuid.getnode()` 当身份分量，取不到真 MAC 时它是随机多播地址（`(node >> 40) & 0x1 == 1`），于是每个进程都算出新指纹，云端只能当新设备。

本版四项修复：

1. **设备串持久化 pin**（`scripts/cloud_client.py`：新增 `DEVICE_PIN = STATE_DIR/"device_pin.json"` 与 `_ensure_device_pin()`）：首次生成后原子落盘 `{device, created_at, source}`，此后一律复用，跨进程 / 跨重启不再变。初始值继承顺序为「已有 pin → `license.json` 的 device → `device_legacy.json` 的 device → 硬件锚点派生值 → 随机 `dev-` + sha256(uuid4) 前 24 位」，已按旧算法绑定的老授权靠前两级原样认回，不必重发码。
2. **`device_id()` 加 pin 最前置分支**：pin 存在即直接返回，不再走 anchor→legacy 兜底。采得到硬件的机器（如 Windows）首轮 pin 取锚点派生值，与旧 `device_id()` 结果完全相等，设备串不变。
3. **`legacy_device_id()` 不再把 `uuid.getnode()` 当身份来源**：判到多播随机位 `(node >> 40) & 0x1 == 1` 即把该值剔出 raw 串，只保留 `platform.system()` / `platform.machine()` / home 三个稳定分量；真 MAC 仍照旧参与，老机器旧串一字不变。
4. **macOS 补固件分量采集与摘要上报**（`_ioreg_platform_fields()` / `_ioreg_platform_uuid()`）：darwin 上用一条 `ioreg -rd1 -c IOPlatformExpertDevice` 同时解析 `IOPlatformUUID` 与 `IOPlatformSerialNumber`，前者以原名 `smbios_uuid` 作锚点分量（与旧逻辑同名同值，`device_id` 结果因此不变），两者再以 `platform_uuid` / `platform_serial` 两个摘要字段进 `components` 上报，每项只发 SHA-256 前 16 位，不上传 UUID / 序列号原文；解析或执行失败写 `[cloud] WARN` 后继续。Windows 采集路径（`_PS_DEVICE_CMD`）与 Windows 的 components 键集、取值一字未动（无 `platform_*` 键）。

配套两项口径收紧：

- **激活后立即 verify 自检**（`scripts/entitlement.py::activate()`）：落盘 `license.json` 与 `sync_plan` 之后用刚写的 device 再 `cc.verify` 一次；命中 `DEVICE_CONFLICT` 时打印「本机设备指纹不可稳定采集，激活已写入但校验失败」并返回非 0，不再让用户第二天投递才发现。普通网络失败（非 403）不算激活失败。
- **取消 legacy 本地豁免**（`status_snapshot()`）：`owner == cc.legacy_device()` 不再放行 `wrong_device`，本地判定与云端「一个码只认一个 device」口径统一；旧算法串对得上只在 stderr 告警当线索，不改判定。

验证：源码树全量回归 710 passed、3 skipped（0 失败；离线口径）。本版新增 14 条用例：`tests/test_261214_device_pin.py` 8 条（无 pin 首生成与二次一致、继承 license device、继承 device_legacy device、pin 存在时不随 `uuid.getnode()` 变、随机多播位不进 raw 串、真 MAC 仍参与、activate 自检冲突返回非 0、自检通过返回 0）与 `tests/test_261214_mac_platform.py` 6 条（ioreg 两分量解析与摘要上报、受限 Mac 无 MAC 连跑三次一致、老绑定升级直接认回 `license.device`、新装 Mac 由 `IOPlatformUUID` 派生且二次运行不变、Windows 上报键集与取值不变、Windows `device_id` 与 26.12.12-c 同机实跑值逐字一致）。Windows 逐字一致另经实测复核：解包 `boss-zipin-deliver-20261212-c.zip` 与本版源码在同一台 Windows 机器、同一空 STATE_DIR 下分别实跑，`anchor`、`device_id`、`components` 三者键集与取值完全相同（如 `dev-f9bd03c6b1e09528a0efb7f3`）。macOS 分支为模拟环境（monkeypatch `_is_darwin()` + 假 ioreg 输出）验证，未在真实 macOS 设备上实跑。

### 分发形态补漏：4 个存量未剥离文件补齐（26.12.12-d）

`scripts/*.py` 随包下发的源码按交付规范不带注释与文档字符串。早前版本只对本轮改动过的文件执行剥离，留下 4 个自 26.12.11-e 起一直原样进包的存量文件：`scripts/serial_loop.py`（14 个 docstring、14 行 `#` 注释，其中含 26.12.10-a / 26.12.10-c 内部版本说明）、`scripts/webbridge_client.py`（3 个 docstring、3 行 `#` 注释）、`scripts/recommend_loader.py`（2 个 docstring）、`scripts/decision_schema.py`（1 个模块 docstring）。本版在打包暂存副本上用 `tools/comment_stripper.py` 补齐剥离，工程源码不改。

- **保留项**：只保留 shebang（`#!/usr/bin/env python3`）与 coding 声明（`# -*- coding: utf-8 -*-`）；函数 / 类体剥离后只剩 docstring 时补 `pass`；`webbridge_client.py` 的 UTF-8 BOM 与 `__version__` / `__updated__` / `__changes__` 三个元数据赋值原值保留。
- **等价校验**：4 个文件逐个做「剔除 docstring 节点后 `ast.dump` 比对」，结果全部一致，剥离只删注释与文档字符串，不改语义。
- **包内自检**：主包 24 个 `.py` 除 shebang / coding 声明外 0 行 `#` 注释、0 个 docstring 残留。
- **漂移声明**：相对 26.12.12-c 字节变化共 8 个文件——本版 4 个（`scripts/cloud_client.py`、`scripts/entitlement.py`、`SKILL.md`、`references/execution-manual.md`）加上述 4 个剥离文件；其余条目字节未动，包内仍 33 个条目、条目顺序不变。

### 三个真投暴露缺陷修复：决策按索引分文件、池容量按 jobId 去重、WebBridge 掉线自愈（26.12.12-a）

- **决策不再写单文件**：`write-decision` 新增 `--index N`（不传则回退进度文件当前索引），决策按索引落盘 `decisions/decision_<N>.json`，`decision.json` 仅保留兼容镜像；`decide` 按索引优先读。修复"批量多躺一条时，决策文件被下一条覆盖、投错岗位"（源码历史引入后无人察觉，此前三版真投闸门均按流水线线性跑，未暴露）。
- **决策清理只清当前索引槽**：`decide` 完成时清理只清 `decisions/decision_<N>.json` 与 `decision.json` 兼容镜像，不遍历 `decisions/`（26.12.12-b 修正，详见下节）。
- **推荐池容量按唯一岗位数**：`recommend_loader` 三处计数（导航/强化加载/分批滚动）改用 `_count_unique_cards()`——`extract_jobs` 在 JS 侧已按 jobId 去重，重复推荐卡不再灌进 `state.total_cards`。此前 150 卡仅 35 个唯一岗位仍按 150 累计，导致池"看起来没穷尽"、门禁卡住。
- **WebBridge daemon 掉线自愈**：`health_check` 拆出探活原语，掉线时自动拉起 `kimi-webbridge run --addr 127.0.0.1:10086` 并复检；`BOSS_WEBBRIDGE_AUTORESTART=0` 可关闭。此前 daemon 掉线只能人工重启扩展，连续批量投递中途断链的全部会话直接熄灭。
- 更正一处口径：`build_page_window` 的窗口计数，是对齐页面卡片数的（不进池容量链路），本次不动；池容量在 `recommend_loader` 的 `state.total_cards`。

验证：源码树全量回归 699 passed（0 失败，含上一版基线全部用例 + 本版新增 5 条阻塞用例）；tests 包随分发包附带，README-测试物料.md 含按步骤可复现的运行记录（主包解压 → 物料包覆盖投放 → `python -m pytest tests -q`）。

### 更新日志表述整理（26.12.11-c）

本版只整理文档，不动任何投递逻辑。此前若干小节在说明验证情况时写进了只在本机存在的路径名，使用者照着找会扑空。本版统一改为按场景与结果描述，验证结论与此前各版一致，无任何行为变化。

### 投递后立即归位 + 队列代际门禁（26.12.09）

26.12.08-e 真投 20 份复测：init 目标页登记、多余标签页自动清理已修好（单标签页干净启动），但**投递成功后仍会被带到聊天页**，且页面重置后旧队列不重建会读错岗。本版针对这两处。

| 现象 | 旧实现 | 26.12.09 |
|---|---|---|
| 连投几份后"聊天页 + 推荐页"两页并存、焦点在聊天页 | 无收敛点，靠人工按 tabId 关页 | 每次投递结束都收敛一次；`risk_control` / `login_expired` 停机路径不触碰页面 |
| 推荐页卡片 150 → 15，下一轮 read 报"页面漂移/无效 JD"被强停 | 漂移只能事后被 read 发现 | 归位时比对窗口 `total_cards` 与当前卡片数，骤降(低于一半)即判定页面被重置并自动作废旧队列，避免带着旧索引继续读 |
| 归位本身失败 | 静默提示"下次 read 会自愈" | 明确失败 → `_halt('tab_drift')` 停机并打印人工处置路径（next-batch → build-queue），**不带着错位页面继续投** |
| 页面被重置/恢复滚动后旧队列索引错位（队列第 95 条是别的岗位，实际读到"网络运营"） | 只有 `align_queue_index` 事后比对，队列本身不失效，可能已投错 | 新增队列代际：`page_window.json` 每次重建写 `queue_epoch`，`build-queue` 把同代登记进 `serial_progress.json`；`read` / `decide` 入口校验「队列代际 = 页面代际」+ 首卡 jobId 一致，不一致或已 `queue_stale` 一律拒绝，强制走 next-batch → build-queue 重建 |

归位失败时不重复投递：归位在 `pm.save()` 之后执行，投递账已落盘。

验证（本版全量回归通过，0 失败）：

| 项 | 实测 |
|---|---|
| 全量 | 上一版基线全部通过的前提下新增 11 项验证，均通过 |
| 覆盖场景 | 页面重建换代、`build-queue` 代际绑定、代际不一致拦截、首卡不匹配自动作废、`read`/`decide` 入口真拦截、归位须在记账之后、聊天页归位+重绑 tabId+清多余页、归位失败返回 False、卡片 150→15 作废队列、无目标页时不干扰 |
| 真机路径 | `current_url=/web/geek/chat` + 窗口 150 卡 → 归位后 `set_target_tab` 收到活动页 tabId、聊天页被列入关闭清单；DOM 只剩 15 卡 → `page_window.queue_stale=True`、`serial_progress.queue_epoch` 清空，下一次 read 直接被门禁拦住 |

未改动（用户明确要求保持）：连投约 10 份触发长休中断（风控，分批续投不重复投）、个别卡片空 JD（`no_link_match` 跳过即可）。

### 投递口径措辞与停机结论修正（26.12.10-a）

真实跑完一批后，发现四处「结论说错话」，本版只改表述，不动判定口径与投递流程：

| 项 | 旧表述 | 26.12.10-a |
|---|---|---|
| 明细里的兜底词 | 没抓到回执文字时，整条明细缀一句字面意为「没有弹窗」的旧兜底词，容易被读成「弹窗没出现、招呼没发出」，与同一行里的「已发送招呼」「留在此页已点击」正面冲突 | 改为「未抓到回执文本」。原词的真实含义只是没抓到弹窗里的回执文字，不是没有弹窗 |
| 「留在此页」分支的明细 | 换成上面那句兜底词之前，该分支仍会把旧词拼回明细，照样自相矛盾 | `投递成功(留在此页已点击，确认弹窗已出现，未抓到发送回执文本)`。「留在此页」按钮只在招呼语发送成功后的确认弹窗中出现，点中它本身就说明弹窗已出现、招呼已发出 |
| 成功等级漏项 | `发送招呼+留在此页` 这条明细同样是点中「留在此页」才产生的，但分级函数没有对应关键词，这批真实成功被记成 `none`，报告里等级偏低 | 补入 `strong`，与「留在此页已点击」同口径 |
| `--step finish` 的停机结论 | 无 `stop_reason`、无 `fatal_stop`、且非 `target_met` 时，兜底直接打印「停止原因: 页面穷尽且无新关键词」，与实际现场无关 | 按现场真实状态输出：今日 N/目标 M 是否达标、`page_probe.json` 的滚动比例、`batch_state_exhausted` 是否穷尽，并附 `page_probe.json` 的 `reason` 原文；现场读取失败时如实说明无法确认原因，不再写死结论 |

成功等级的判定口径经核实正确，本版不动：「留在此页」与「继续沟通」都在招呼发出后的确认弹窗里，点中任一个即表示招呼已发出。

口径改词向后兼容：分类函数同时认新旧两种兜底词，旧台账条目按原口径复算，历史记录不受影响；`weak` 与 `(全页)` 的降级规则也未变。

修正后 `--step finish` 的实际输出（示例中的数字为占位符 `M` / `N`，非上限）：

```
停止原因: 本轮结束：今日 M/N 份未达标；页面已滚 X%，队列未穷尽、仍有剩余岗位；
现场：页面已滚到中间(top=…, 滚动比例 X%)，旧窗口 …/…，还差约 X 个
```

### 自检修复新开页不再带上次搜索词（26.12.10-b）

自检脚本发现「Chrome 标签页不可交互」时会自动开一个新页恢复现场，但开出来的页会带着上一次运行残留的关键词，例如
`.../web/geek/jobs?query=%E5%93%81%E7%89%8C%E7%AD%96%E5%88%92&city=101210100`，看起来像脚本自己在乱跳。本版两处收口：

| 项 | 旧实现 | 26.12.10-b |
|---|---|---|
| 自检开页地址 | `auto_repair()` 调 `ensure_active_tab_ex(cleanup=True)`，函数内部拿 `tab_target.json` 里上次的 URL 当落点，于是用旧关键词页新建标签页 | 新增 `fresh_tab=True` 参数，自检分支传该参数：不认台账旧地址、也不认旧 `tabId`，新建页统一走 `https://www.zhipin.com/web/geek/job` 干净入口 |
| 台账跨天复用 | `tab_target.json` 只看 `ttl`（12 小时），隔夜但仍未超 12 小时的旧页仍会被当成目标页 | 跨天一律视为过期并清台账。隔夜的关键词页没有复用价值，复用它只会让新页莫名带着昨天的搜索词 |

- **投递流程不受影响**：`fresh_tab` 默认 `False`，`serial_loop` / `deliver_engine` 的既有调用行为与落点判定完全不变；台账过期后本来就有的「无目标页则放行、按下当前页重绑」路径继续生效，不会因为清台账而卡死。
- 顺带确认自检不会每次多开一页：`cleanup=True` 时只要 `len(tabs) > 1` 就会关掉多余页，只留目标页。

验证：全量回归通过（0 失败），本版新增 8 项验证覆盖：干净入口开页、默认仍用台账、不认旧 `tabId`、跨天过期、同日保留、同日超 TTL 仍过期。

### 未刷出会话统计整条拆除、版本文案校准（26.12.11-b）

本版只做收尾清理，不改投递动作：把 26.12.09-b 起就已不再参与判定的「消息列表侧会话核对」残留实现从交付包里彻底摘掉，并校正文档里对不上的口径与数字。

| 项 | 旧实现 | 26.12.11-b |
|---|---|---|
| 未刷出会话仍参与统计 | 26.12.09-b 起判定已不看会话，但底层仍保留状态机：`stats_core` 里有 `CHAT_VERIFIED/WEAK/MISSING/UNVERIFIED`、`derive_chat_state()`、`_load_chat_marks()`，仍按会话状态回写记录并算 `unrefreshed` / `unrefreshed_total`，`deliver_engine` 还会打印「N 份消息列表暂未刷出会话（按成功计入）」 | 状态机与计数全部删除；`today` 不再产出 `ghost` / `unrefreshed`，汇总不再有 `ghost_total` / `unrefreshed_total`；`deliver_engine` 的对应读取键与两处提示一并去掉，当日份数直接取成功数 |
| 汇报与额度提示里的幽灵数 | `report_builder` 读 `ghost`（该字段恒为 0，分支永不触发）拼「另有 M 份核验无会话未计入」；`serial_loop` 免费额度提示同样拼「核验无会话 N 份未计入」 | 两处文案删除，当日摘要只留「当天有效投递 N 份」，额度提示只留「授权侧计数；本地有效 N 份」 |
| 手册口径与代码不符 | 手册写「四个回执状态与页面刷新提示一类报表不再产生」，但 `chat_state` 字段仍被写回记录、报表仍在读相关字段 | 手册改为与代码一致：会话核对自 26.12.09-b 起不参与判定，26.12.11 已把残留实现清理干净，只留「立即沟通 → 招呼弹窗 → 留在此页」一条口径 |
| 手册两处笔误 | 硬排除举例里仍写「餐饮/网咖/棋牌/助理/实习」，而「棋牌」早在 26.12.08-e 就已从代码硬排除词表删除；判定小节编号为 1、2、3、5，跳过 4 | 举例去掉「棋牌」；编号改为 1、2、3、4 连续 |

行为不变：上述清理只删不会再产出的计数与提示，投递判定、份数、达标逻辑与 26.12.11 完全一致。

验证（源码树全量回归）：

| 项 | 实测 |
|---|---|
| 全量 | 全量回归通过，0 失败 |
| 受本版影响的模块 | 与 `ghost` / `unrefreshed` / `chat_state` 相关的旧断言已随代码一并移除，改为校验这些键不再产出 |

关于更新日志里几个数字对不上的说明：早期几个小节写的通过数是各版当时在自己机器上跑出的合计，各版之间验证项有增有删，所以同一版本号下不同小节看起来互相矛盾。此前版本文档把「会话核对」下线的规模写成「约 10 条」，实际按 AST 对 26.12.08 快照实测为删除 10 个测试文件、合计 123 个测试函数（该口径已在 26.12.11-d 修正）；完整逐版对账表见 26.12.11-d 节。本版起统一写「上一版基线 + 本版新增验证项」，可直接核对。

### 规则排除不再误报页面漂移、临时回顶不再逼重滚（26.12.11）

批量读某一批时，只要里面出现「已投递过」「规则排除」的岗位，后续读取就会被误判成页面出问题并中断；投完一份再看断点，又会被要求把 450 张卡重新滚一遍。本版修掉这两处，只动判定与记账，不改投递口径。

| 项 | 旧实现 | 26.12.11 |
|---|---|---|
| 批量读误报页面漂移 | 「已投递过」「规则排除」分支只写 `decision.json` 就返回，不落 JD 快照；批量读无条件回读全局 `current_jd.json`，读到上一条残留的 jobId 对不上，就打印「未取到有效 JD（页面漂移/残留）」并中止整批 | 三个自动跳过分支（岗位失联 / 重复投递 / 规则拦截）各写一份 `current_jd_<N>.json` 占位快照，带 `auto_skip={kind,reason}`、`jd_text` 为空。批量读识别到占位即按「规则层已排除」跳过，不中止后续读取，并在汇总里列出这些条 |
| 临时回顶被当成新开页 | 判定顺序上「页面在顶部」先算，命中就直接判 `FRESH`，建议「必须重滚 450」。读完几条详情、投完一份回到列表时页面本来就在顶部，450 张卡一张没丢却要重滚，断点作废 | 回顶时先看队列是否完整：本机窗口 450 条齐全、与现场同代、未被作废，且窗口被现场覆盖 ≥95%（或 DOM 卡片够多且重合率达标）时判 `READY / resume`，说明「读详情/投递后的临时回顶，卡片一张没丢，可直接续投断点」。真新开页（现场只剩十几张新卡）仍判 `FRESH` |
| `--step status` 的待处理数看着不递减 | 打印「`jd_to_read.json`: 450 条待处理」，实际是队列总条数，已经处理 32 条也还是 450，容易误判成计数坏了 | 改为「队列 N 条（待处理 X / 已处理 Y / 规则排除未决 Z）」，并把「剩余待处理」拆成「还需读的」与「已被规则排除、只需 decide 记账的」两部分 |
| `decide` 前的「JD 读取核对」噪音 | 核对只认全局 `current_jd.json`，而批量读跑完该文件只剩最后一条，于是每条决策前都提示「当前 JD 是第 N 条，本决策目标是第 M 条」 | 优先认本条 `current_jd_<N>.json`：与本条一致就静默通过；占位快照（规则排除）也静默通过；只有快照缺失或 jobId 确实不符时才提示 |
| `auto_skip` 占位被读取核对误拦 | 占位快照本就没有 JD，若被读取核对比对 jobId，会把合法的 APPROVE 硬拦成错位 | 读取核对见到 `auto_skip` 直接放行 |

验证：全量回归通过（0 失败），本版新增 14 项验证覆盖：占位快照字段、规则排除/重复投递分支落盘、批量读遇跳过不中止、per-index 快照优先、回顶齐全判 `READY`、回顶但队列不足或已作废仍判 `FRESH`、真新开页仍 `FRESH`、读取核对对 `auto_skip` 放行且真错位仍拦、`status` 待处理口径。

### 激活码设备指纹漂移自愈（26.12.10）

买家反馈「激活后重启就识别成新机器」，服务端报「已绑定其他设备」。根因在客户端设备串算法太窄：旧 `device_id()` 只取 `系统名|CPU架构|uuid.getnode()|用户目录`，其中 `uuid.getnode()` 取的是网卡枚举第一块的 MAC，装腾讯 ACE 反作弊驱动、虚拟网卡（vEthernet / VMware / VirtualBox / TAP / Tailscale）或网卡绑定顺序变化都会让它换值；取不到 MAC 时 Python 还会随机编一个。重启一次指纹就漂，服务端硬精确比对直接判冲突。

本版把设备串换成机器固件级分量，并给服务端提供认回老记录的凭据。

| 项 | 旧实现 | 26.12.10 |
|---|---|---|
| 设备串来源 | `uuid.getnode()` 单因子 | 固件锚点派生：优先 `MachineGuid`，退化到 `SMBIOS UUID`，再退化到 `主板序列号 + C 盘卷序列号`；同进程只采集一次 |
| 分项指纹上报 | 无 | 新增 `components`：`machine_guid` / `smbios_uuid` / `board_serial` / `disk_serial` / `cpu_id` / `mac_set`（26.12.12-d 起 macOS 另加 `platform_uuid` / `platform_serial`，Windows 键集不变），每项只上报 SHA-256 前 16 位，不传 MAC 与序列号原文 |
| 老用户迁移凭据 | 无 | 升级首次运行时把 `license.json` / `plan_key.json` 里的旧算法设备串落到 `device_legacy.json`，随请求上报 `legacy_device` |
| 上报点 | 只发 `device` | `/v1/verify`、`/v1/free`（POST body）与 `/v1/key`（POST body）、`/v1/plan`（GET query，新增 `_fp_query`）四处统一走 `device_fingerprint()` |
| 本地异机判定 | `license.json` 里的 `device` 与本机串不等即判「授权文件不属于这台电脑」 | 文件里的串等于本机**旧算法串**也放行；只认完全相等，不放松为模糊匹配 |
| 申领凭据的设备串 | `device or lic.get("device")`，可能拿旧串去申领 | 一律用当前指纹现算。否则服务端按旧串派生密钥、客户端用新串解密，密文必然打不开 |
| 无固件分量时 | —— | 退回旧算法，不制造无谓漂移 |

服务端侧（`server/server.py`，同期改造、另行送审）按加权计分认回：`machine_guid 100 / smbios_uuid 80 / board_serial 60 / disk_serial 40 / mac_set 30 / cpu_id 20`，阈值 100 且至少命中 2 类；24 小时内最多自愈 3 次，超限转人工复核。

验证：

| 项 | 实测 |
|---|---|
| 客户端 × 服务端迁移联调（临时库） | 13 项全通过：老客户端激活 → 升级首报 `healed` 并改写绑定、再报 `match`、网卡与主板变动仍放行、重装系统靠加权认回、别的机器拷授权拒 `DEVICE_CONFLICT`、全新用户首绑即落快照、`/v1/plan` 带分项放行、设备串与分项都对不上则拦 |
| 老买家升级路径 | 8 项全通过：旧串落盘备份、升级后不判异机、拷他人授权仍判异机 |
| 既有客户端加密回归 | 25 项全通过，无回退 |
| GET 与 POST 两条链路 | `components` / `legacy_device` 经 URL 编码与 JSON 序列化后，服务端解析还原一致 |
| 本机实测采集 | 6 个分项全部取到；首次采集约 3 秒，之后走进程内缓存 |

已知限制：① 服务端在设备串精确命中时直接放行、不再复校分项，属升级前既有逻辑，本版不动；② 服务端没有分项快照的老码只能靠 `legacy_device` 全等认回，客户端要能读到本地旧串；③ 今日已发生漂移的买家仍需人工解绑一次，之后才会自愈。

### 断点续投现场探测（26.12.09-b）

中途停机后重新接手，最大的坑是**磁盘台账被骗**：`batch_state.json` 里的 `exhausted=true`、`page_window.json` 里的 15 条窗口，都可能只是上一轮的过期快照，跟浏览器现场已经不是一回事。本版让脚本每次接手先读现场，再决定动作。

```
python scripts/serial_loop.py --step probe   # 只读：不滚动、不刷新、不点击
```

只读一次，输出结论 + 依据 + 下一步命令，并落盘 `page_probe.json`（`status` 展示同一份数据，不再读旧快照）：

| 结论 | 含义 | 处置 |
|---|---|---|
| `FRESH` | 新开/被刷新，停在顶部 | 重滚 450：`--step next-batch` |
| `PARTIAL` | 滚了一部分，队列与现场仍对得上 | 继续补滚到 450，**不重建队列** |
| `READY` | 已滚满、队列同代、现场一致 | 直接 `--step read --index N` 续投，**不要重滚** |
| `READY_NO_QUEUE` | 页面到底但没有可对齐队列 | `--step build-queue` |
| `MOVED` | 换页/换词/队列作废，页面还没滚深（20% 以内） | `--step next-batch` → `--step build-queue` |
| `MOVED_DEEP` | 队列作废**且**页面已滚过半，往下剩不到一半，怎么滚都补不满 450 | 人工把推荐页刷新回顶部再 `--step next-batch`（脚本不自行刷新） |
| `HALT_*` | 标签页漂移 / 无卡片 / 现场不可读 | 先修现场（`--step doctor --tabs`、重登、查 WebBridge） |

判定顺序：标签页是否漂移 → 现场 URL 的页面类型与关键词（不再只信 `page_state.json` 记录）→ 滚动深度 → 卡片规模 → 与旧队列的 jobId 重合率。

三处关键修正：

| 项 | 旧实现 | 26.12.09-b |
|---|---|---|
| 首卡一致判定 | 只比第一张卡 jobId，推荐页局部重排就整条队列作废 | 改比 jobId 交集重合率（分母取较小集合，阈值 70%），首卡只作提示信息 |
| 过期 `exhausted` | 磁盘 `exhausted=true` 直接挡住滚动，明明池子只有 15 条 | 池容量未达 450 时按指标撤销穷尽标记并重滚；probe 把它标为"过期快照" |
| 页面已滚过头 | 继续往下滚，永远补不满，反复空转 | 判 `MOVED_DEEP` 直接停机，提示人工刷新回顶部 |

`probe` 与 `status` 一样只读、不占运行锁；`read` 遇到 `MOVED*` 一律拒绝读取，避免索引错位投错岗。

真机实测（`_work` 现场：页面滚到 85%、本机窗口 450 条但与现场只重合 28%）：判 `MOVED_DEEP`。此时哪怕台账写着"450/450 已滚满"也没用——旧队列整批作废，从 85% 的位置往下只剩 15% 可采，滚不满，只能人工刷新回顶部。这一点已固化进自检逻辑，防止以后又退回"看 disk 满就去空滚"。纯 `MOVED` 只留给页面还没滚深的场景。

### 个人标准与通用默认剥离（26.12.08-e）

送审驳回：分发包里有两处把作者个人测试标准当成所有买家的默认，买家无从关闭。本版把这两处从通用默认里摘出去。

| 项 | 旧（错误做法） | 新 |
|---|---|---|
| 非目标行业硬排 | `job_filter.py` 里 `OFF_DIRECTION_WORDS` 写死 20 个行业词，命中即 REJECT，买家只能忍 | 删除该常量；改读画像字段 `off_direction_words`（选填，代码默认空 = 完全不按行业硬排）。示例清单只放 `user_profile.example.json`，作者自用清单只留在 `user_profile.json`。判定仍查 标题 + 公司名 + 行业 三字段 |
| 6K 隐含薪资底线 | 画像 `min_salary_k=0`（不限）时代码仍按 6K 判「薪资明显偏低」 | 删除 `SALARY_STRUCT_FLOOR_K`；恢复 `-k` 原口径：画像不填门槛 = 真的不限，无任何隐含底线 |
| 2K 薪资余量 | 26.12.08-c 把「上限越线不足 2K 即拒」写死在代码里，对所有买家生效 | 改为画像字段 `salary_headroom_k`（默认 0 = 不启用）；只有画像显式配置时才生效，rule 仍为 `薪资勉强达标` |
| 标题硬排除词表残留 | `HARD_EXCLUDE_TITLE` 里仍写死「棋牌」，`BASE_TITLE_EXCLUDE` 里仍写死「劳务派遣」，与「行业硬排交给画像」的口径自相矛盾，买家无法放开 | 从 `HARD_EXCLUDE_TITLE` 删除「棋牌」（24 条 → 23 条），从 `BASE_TITLE_EXCLUDE` 删除「劳务派遣」；两者改由画像 `off_direction_words` 自行配置。`user_profile.example.json` 里的「棋牌」只是示例清单，不影响判定 |
| 会所/空间运营放宽 | 只写在 `rules.json` 的 `direction` 段，全工程无人读取，实际不生效 | 从发货 `rules.json` 删除；以后属个人方向偏好的写进买家自己的画像 `core_prefer / generic_prefer`，不落通用规则 |
| 关键规则零触发检查 | `CRITICAL_RULES` 常量含「非目标行业」「薪资明显偏低」 | 改为 `critical_rules(profile)` 动态生成：只有画像配了 `off_direction_words` 才要求「非目标行业」必须触发，避免买家没配时误报异常 |
| run_lock 信号处理 | `_LOCKS` 恒空（`RunLock` 没登记），SIGINT/SIGTERM 下 `_release_all()` 空转；且 handler 里 `raise_signal` 重发信号，绕过 atexit/finally | `RunLock.__init__` 登记进 `_LOCKS`、`release()` 注销；handler 释放锁后不再重发信号，改 `raise SystemExit(128+signum)`，让 atexit / finally 正常执行 |

同步：`job_filter.py` 头部注释、5.5 行业黑名单说明、8.5/8.6 段注释、`profile_loader.py` 未填门槛告警文案均改为新口径（不再提「结构底线兜底」）。

验证（本版全量回归通过，0 失败）：

| 项 | 实测 |
|---|---|
| 全量 | 上一版基线全部通过的前提下新增 53 项验证（结构清理 49 项 + 级别/薪资字段 4 项），均通过 |
| 画像开关关闭（默认） | `宠物医院新媒体运营` → `PASS`，不再被行业硬排 |
| 画像开关打开（`off_direction_words=["宠物"]`） | 同一张卡 → `REJECT`，rule `非目标行业`，reason 点出「宠物」 |
| 画像不填薪资下限 | `4-5K / 5-6K / 5-9K` 均不判「薪资明显偏低」，也不判「薪资门槛」 |
| 画像显式门槛 6K | `4-5K` → `REJECT` rule `薪资门槛`；`5-6K` → `REVIEW` rule `薪资可谈`（原口径不变） |
| 源码层扫描 | `scripts/*.py` 内 20 个个人标准词 0 命中；`OFF_DIRECTION_WORDS`、`SALARY_STRUCT_FLOOR_K` 均已不存在 |
| run_lock 真进程实测（修复后） | 子进程 `acquire("decide")` 建真锁 → `signal.raise_signal(SIGINT)`（与 Ctrl-C 同一 handler）：`_LOCKS=1`、锁文件已生成 → 退出码 `130`、无 `STILL_ALIVE`、锁文件已删除；`release()` 后 `_LOCKS` 归零 |
| run_lock 对照（修复前旧版） | 同一脚本跑 `_bak/run_copy_20261208_2032` 旧版：`_LOCKS=0`、SIGINT 后**锁文件残留 `run.lock`**、退出码 `3` —— 即送审指出的空转问题确实存在，本版已消除 |

### 猎头排除改为画像开关（26.12.08-d）

「不投猎头岗」是买家口味，不是通用规则 —— 有人就靠猎头渠道拿 offer。原先把猎头 / 猎聘 / 人才服务 / 人才中介 / RPO / 招聘服务
写死在 `job_filter.py` 的公司名硬排除里，等于分发包替所有买家做了决定，且买家只能追加排除、无法放开。

| 项 | 改动 |
|---|---|
| 词表拆分 | `C_EXCLUDE_COMPANY` 只留通用人力中介（人力资源 / 人力 / 劳务 / 外包服务 / 众包）；新增 `C_HEADHUNTER_COMPANY` 收猎头 / 招聘代理线 |
| 判定归属 | 新增规则 5.1：`prefer_no_headhunter` 为 true（默认，缺键同 true）时命中 `C_HEADHUNTER_COMPANY` 判 REJECT，`rule="猎头排除（画像开关）"`；为 false 时不在公司名这层拒，交语义层按 JD 原文判断 |
| 兼容 | 老画像没有该键 → 按 true 处理，行为与旧版一致；`c_exclude` 自定义追加词照旧生效 |
| 文档 | `user_profile.example.json` 增加开关说明键，SKILL.md 字段表、执行手册 3b 口径同步 |

验证：新增 20 项回归校验（开 / 关 / 缺键 / 通用中介不受开关影响 / 自定义词仍生效）；同版另加 6 项池门禁校验（450 门禁）。全量回归通过。

### 级别与薪资口径收紧（26.12.08-c）

20 份真投复盘，除城市字段外还暴露两类口径问题：级别/职能错配被投出去，以及低薪岗白读 JD。

| 问题 | 现象 | 修正 |
|---|---|---|
| 级别错配（P1） | 「品牌副总监」「品牌总监」按「品牌」字样放行，实为总监级，与画像经验错配，对方不会回音 | 新增 `LEVEL_MISMATCH`（总监/副总/总经理/合伙人/首席等），命中降 REVIEW 且 `reason` 写明「级别偏高」 |
| 零售现场执行岗（P1） | 「商场营运专员/主管」被当业务运营投出去，实为卖场巡场/督导/店务执行岗 | 新增 `FIELD_EXEC`（商场营运 / 商场运营 / 门店营运 / 现场营运 / 营运专员 / 营运主管 / 营运经理 / 督导 / 巡检 / 店务 / 卖场 / 现场管理 / 楼层管理，共 13 词，代码内清单以此为准），命中降 REVIEW 并标「零售/门店现场执行」 |
| 低薪岗白读 JD（P2） | 7-10K、7-11K、8-11K 这类上限只越过 10K 门槛不足 2K 的岗位，读 JD 后基本否掉 | 新增 `薪资勉强达标`：上限越线 < 2K 判 REJECT；越线 ≥ 2K 仍走 `薪资可谈`。★26.12.08-e 起该 2K 余量改为画像字段 `salary_headroom_k`（默认 0 = 不启用），不再对所有买家生效 |

SKILL.md「决策方式」同步补了 APPROVE 的 3 条硬线（级别不越级、不做零售现场执行、乙方 N ≥ 5 年全案要求拒绝）。

验证：同一批 30 张真实卡片，规则层判定由「PASS 6 / REVIEW 18 / REJECT 6」变为「PASS 6 / REVIEW 15 / REJECT 9」，
多出的 3 条 REJECT 全部是上限勉强过线的低薪岗；全量回归通过（本版新增 16 项校验）。

### 城市字段解析修复（26.12.08-b）

12.08 复盘发现候选卡片的 `city` 全空，规则层 60 条里 45 条只能判「地点未取证」，城市判定形同失效。根因在解析层，不在页面：

| 问题 | 现象 | 修正 |
|---|---|---|
| 卡片去重方向写反（P0） | `_CARD_DEDUP_JS` 判 `el.contains(_o)`，把带 Vue 数据的外层 `.job-card-wrap` 剔除、只留内层 `li.job-card-box`；内层无 `__vue__`，全部掉到 DOM 兜底 | 改判 `_o.contains(el)`，保留最外层卡片 |
| DOM 兜底选择器过时（P0） | 兜底用 `.job-area` / `.company-name`，当前页面结构是 `.company-location` / `.boss-info` / `.job-salary`，取不到即空串 | 兜底选择器补 `.company-location`、`.boss-info`、`.job-salary` |
| Vue 数据只在卡片根上找 | 结构变化时 `card.__vue__` 取不到就整卡降级 | 新增 `vueData()`，在卡片自身与子卡片节点中依次查找 `__vue__.$props.data` |

验证：实盘推荐页 15/15 卡 `source=vue`，`city` / `company` / `industry` 全部有值（杭州 + 区级 + 公司名 + 行业），规则层第 502 行按 `job.city` 判城市恢复生效。

### 三轮健壮性修复（26.12.08）

12.08 真投 7 份后做了一轮健壮性核查，核查出的问题本轮逐项修完：

| 问题 | 现象 | 修正 |
|---|---|---|
| 多余标签页关不掉（P0） | 清理时传字符串 tabId，daemon 要求 1..2147483647 的整数，报 `tabId must be an integer`；接管来的副页被无条件跳过，双页并存后连续 `no_link_match` | 新增 `_coerce_tab_id_int` / `_normalize_tab_args`，所有下发前统一转 int；borrowed 副页在目标页已被本 session 的非 borrowed 页证实时一并关闭，`allow_close_borrowed=False` 可整体关掉；victims 去重，页数没减少即停止重试 |
| 台账缺公司/薪资/行业 | 串行记录只带 jobId/title，company 靠 surface 兜底，surface 没命中就为空 | `result_entry` 初始化即写入 company/salary/industry，surface 只做兜底且不反向覆盖 |
| 截图反查不到（P1） | 截图确实落在 `_work` 下的 screenshot 目录，但统一台账没有截图路径/等级/时间字段 | 截图改走 `WebBridge().screenshot` 落盘，文件名带 jobId（非法字符过滤、截 24 位）；新增截图时间字段；`stats_core` 增加截图字段白名单透传 |
| 截图异常拖垮投递 | 截图抛异常会中断本轮投递 | 截图整体包在 try 里，失败只记"待补截图"标记，不影响投递结果 |

验证：全量回归通过；运行副本校验通过；口径一致性 `13 PASS / 0 FAIL / 0 SKIP`（金标准样本 128 条已纳管）。记录另见同版交付快照。

### 二轮真投修复（26.12.05）

> 历史口径备注（26.12.11-e 补注）：下表「成功口径与页面刷新」行里的 `unrefreshed` 与 `ghost` 是当时的实现口径，**26.12.11-b 起该上报链已整体拆除**——成功判定只剩「立即沟通 → 招呼弹窗 → 留在此页」，`chat_state` 字段与 `ghost_total` / `unrefreshed_total` 统计不再产出（见「未刷出会话统计整条拆除」一节）。同表「汇总页数字混口径」行里的「有效投递 + 标注核验无会话份数」的「无会话份数」标注也依赖该上报链，26.12.11-b 起不再产出该标注（汇总页只保留有效投递与历史失败两项口径）。本表其余行未受影响。

12.05 又真投 25 份（20 + 两次追加），暴露的都是「数字口径」和「流程自锁」问题：

| 问题 | 现象 | 修正 |
|---|---|---|
| 成功口径与页面刷新 | 点了投递但消息列表查不到该会话，曾被当成「幽灵成功」单列 | 成功判定 =「立即沟通」→ 出现弹窗 →「留在此页」已点击；`chat_state=missing` **照常计入成功**，同时记 `unrefreshed`（页面刷新延迟，不需补投、不计失败）；`ghost` 恒为 0，只作兼容字段保留 |
| 达标后仍催补投 | 已补投达标，仍打印「需补投」自相矛盾 | 达标时改说「已由后续投递补足，不影响达标」；仅在未达标时提示补投 |
| 单条 read 被门禁误拦 | `strict_jd_gate` 只认 `current_jd_<N>.json`，单条 `read` 不写该文件，旧文件与目标岗位不匹配时被拒投 | 单条 `read` 同步落盘 `current_jd_<N>.json`，与批量读一致 |
| 临时加量语义错 | `--extra N` 在已投超过基础目标时仍按「基础 + N」算，等于没加 | 改为「在当前已投基础上再追加 N」，生效目标等价 `max(基础日目标, 已投数) + extra`；**该 max 补偿由 `--extra` 入口把写入 `daily_quota.json` 的配额值放大实现，`effective_daily_target` 只做「基础 + 配额」，不含 max 逻辑**（26.12.15-c 更正口径）；投递目标/停机理由/汇总页统一用生效目标 |
| 同日重启丢关键词 | 同日再次 `init` 清空 `tried_keywords`，`evolve` 从第一个词重来 | 同日 `reset` 只重置页面进度，保留已尝试关键词与产出比；跨天才清空 |
| 汇总页数字混口径 | 当天显示 26 份、排除 0 份、失败 1 份不标历史、提取量只算最后一批 | 当天改「有效投递」并标注核验无会话份数；历史失败单独标注；提取量标为「本次运行」 |
| finish 重复写页 | 退出钩子又生成一次，日志刷两遍 | finish 生成后置位，退出钩子直接跳过 |

### 真投复盘后的 5 项修正（26.12.04）

12.04 用本地虚拟授权真投 20 份暴露的问题，本版逐条落地：

| 问题 | 现象 | 修正 |
|---|---|---|
| 误投「系统策划」 | 规则层把「策划」当通用方向，游戏/数值/建筑/室内策划被放行 | 新增策划行业反约束：命中游戏/系统/数值/关卡/建筑/室内/UI 等词直接 REJECT；含住宿文旅信号时降 REVIEW 交语义层，避免误杀文旅策划 |
| 关键词产出比低 | 一页 15 条里多为销售/招商/兼职，投几轮才发现词不值钱 | `build-queue` 后立即算「可投 X/总数」并落 `page_state.keyword_yield`；零可投直接提示换词，`evolve` 选词时跳过零产出词并按历史产出比排序 |
| `next-batch` 与 `evolve` 互锁 | 页面已挖尽但未报穷尽，两命令来回提示空转 | 连续 2 批滚动无新增即记 `no_new_streak.json`；但单项仍受 450 池容量门禁约束，池满才放行 `evolve` |
| `read` 逐条覆盖 | 只写单个 `current_jd.json`，下一条覆盖上一条，调用次数翻倍 | `--indices 1,3,5` 批量读，逐条落 `current_jd_<N>.json`；投递前核对时优先认该文件，不会错配 |
| 汇总页反复重写 | 每投一份都重写 `投递汇总.html` | 逐条只重建文件、不打开页面；一轮投递结束（达标 / 停机 / 手动 `--step finish`）才打开一次，同一轮只弹一次 |

临时加量不再改 `user_profile.json`：`--step init --extra N` 把当天配额写进 `daily_quota.json`，`status` 会标出「临时配额 +N（基础 X）」与清除命令；`status` 的今日数一律取统一台账（与 `投递汇总.html` 同源），不再与授权侧计数混淆。

### 汇总页重建与「每轮结束打开一次」（26.12.22-a）

26.12.21-d 及更早版本没有任何自动打开逻辑，汇总页只在 `--step finish` 时由 `build_report` 生成、需要自己去看。26.12.22-a 起改为**一轮投递结束打开一次**：

- **逐条阶段只重建、不打开**：`step_decide` 处理完一条、落好 `processed` / `results` 之后重建 `_work/投递汇总.html`（批准 / 拒绝 / unknown / 跳过四条路径都重建），但**不打开页面**，也不占用本轮打开权；一轮几十份就只是文件更新几十次，不会反复抢焦点。
- **一轮结束打开一次**：正常跑完达标、各停机分支（风控 / 登录失效 / 每日上限 / 沟通上限 / 选择器异常 / 连续 unknown）、用户手动 `--step finish`，统一由 `step_finish(open_after=True)` 在汇总页落盘后用默认浏览器打开一次。
- **轮次级幂等**：同一轮内多条结束路径接连触发（达标分支 + 随后手动 `--step finish`、停机分支 + 退出兜底）只打开一次。实现在 `_work/summary_open_state.json` 记轮次键与「本轮已打开」，并用 `_work/summary_open_<轮次>.flag` 以 `O_EXCL` 原子抢占打开权；抢不到或状态显示已打开就只打印「本轮只弹一次」并跳过。
- **轮次键一轮内不改（26.12.22-b 注明，非缺陷）**：`round_key` 只在 `--step init` 时生成一次，`open_summary_once` 只更新 `opened` / `opened_at`，不回写 `round_key`——这正是上面「本轮只弹一次」的判重前提。若在刷新汇总页时顺手把 `round_key` 一起改掉，判重键每刷新一次就变一次，同一轮会被当成新轮反复弹窗。看到轮次键没变属于预期行为，不要当成漏更新去「修」。
- **新一轮可再打开一次**：`--step init` 会重置轮次标记；另外「本轮已结束、之后又继续投递」再结束时会记作新一轮，同样打开一次。
- **轮次键必不撞键**：轮次键为「微秒级时间戳 + `os.urandom` 随机后缀」，同一毫秒内连续重置也不会重复；`--step init` 重置时另行**无条件清理** `_work/summary_open_*.flag`（只认该文件名模式，不动其它文件与目录），不再以「新旧键不同」作为清理前提。早期实现用「秒级时间戳 + pid + 毫秒余数」，同毫秒重置会撞出相同键、旧占位文件挡住新一轮导致不弹，本版已修。
- **顺序保证**：先 `build_report` 写盘，再确认文件存在且非空（最多等 1 秒），最后才打开；重建返回空、抛异常或文件没落盘都不会触发打开。
- **失败降级**：打不开（无默认浏览器、找不到打开程序 `xdg-open`、启动器非零返回码、启动器抛错）只打印 `[汇总] ⚠ 汇总页未自动打开: 原因（不影响投递结果）`，`decide` / `finish` 返回值、投递结果与退出码均不变；启动器 15 秒不退出即放弃等待并结束它（`OPEN_SUMMARY_TIMEOUT`），不阻塞后续投递。
- **可关**：`BOSS_NO_AUTO_OPEN=1` 只关自动打开（连启动器都不会调用，也不占用本轮打开权），汇总页照常重建。
- 单独跑 `scripts/report_builder.py` 依旧只写文件、不弹窗。26.12.04 记录的「600 秒节流」在当前实现里已不存在，逐条阶段每完成一条即重建一次；单次重建实测约 0.7 秒、页面约 300KB，20 条约多花 15 秒，但不再有任何浏览器弹窗。

### fatal 检测有条件重试（26.12.22-a）

每日上限 / 登录失效 / 风控这三类停机判定原本只探一次，弹窗文案渲染慢半拍就会漏判成 `unknown` 继续空跑。现在改为**有条件重试**：

- **重试条件**（满足任一即可，全部不满足则一次都不重试）：当次投递结果大概率 `unknown`（调用方传入 `state_uncertain` 线索）、复采后结果仍然不明、探针抓到可见 dialog 节点、正文含上限类关键词（「上限」「明天再来」「操作频繁」「人机验证」「请重新登录」等，`_FATAL_SUSPECT_KEYWORDS`）、画像弹窗在场。
- **正常路径零额外等待**：页面干净、无弹窗节点、无关键词、无调用方线索时，首次扫描完立即返回，不调用任何 `sleep`，投递节奏与 26.12.21-d 完全一致。禁止无条件固定等待。
- **重试上限**：单次等待 `_FATAL_RETRY_WAIT = 1.5` 秒，最多再重试 `_FATAL_RETRY_MAX = 2` 次，累计等待不超过 `_FATAL_RETRY_BUDGET = 3.0` 秒；命中任一 fatal 状态立即返回（detail 标注「第 N 次重探命中」），不再继续用完剩余次数。
- **信号消失即收手**：重探后页面变干净、弹窗消失，`_fatal_suspect_reasons` 变空就结束，不把次数用满。
- **判定口径不变**：单次扫描逻辑收进 `_fatal_scan(page_text, current_url, signals=None)`，优先级仍是风控 URL → 登录 URL → 风控正文 → 画像弹窗 → 画像不适配 → 沟通上限数字 → FATAL / COMM / LOGIN / SKIP 模式；重试只是把同一判定重跑，不新增状态。

### 队列与页面自动对齐（26.12.02-b）

`page_window.json` 是「索引 N = 页面第 N 张卡片」的对齐基准，它**必须属于当前页面**。旧实现无条件复用磁盘上的窗口，实测换关键词后连续 4 次读到上一页缓存（文旅运营→酒店运营、酒店运营第 2 批、泛娱乐、AI 运营），队列与页面错位、规则全 REJECT 并被误标「跨批去重」。

现在的行为：

- 窗口自带页面身份（`page_type` / `keyword` / `first_job_id`）；
- `build-queue` 复用磁盘窗口前三层校验：页面类型 → 关键词 → 首卡 jobId，任一不符即打印「磁盘窗口已失效: 原因」并**自动重建**，不需要手工删 `page_window.json`；
- 换关键词（`navigate-search` / `evolve`）时旧窗口直接作废删除，不会带到新页面；
- 队列回写（`_sync_queue_positions`）保留页面身份，避免签名丢失导致每批重复重建。

### 搜索页分页（26.12.02-b）

BOSS 搜索结果页实测为**单页固定 15 条、无分页器、滚动到底不再加载**，此时判穷尽是正确的（不是漏抓）。但个别关键词/账号会渲染分页器，只靠纵向滚动会丢掉第 2 页起的岗位，因此：

- 判穷尽前先探测分页器（`.options-pages` / `pagination` / 文本「下一页」）：有下一页则自动翻页继续抓，`page_num` 递增、`page_base` 记录页内偏移，`page_order` 跨页连续不回绕；
- 无分页器时打印**覆盖诊断**：本页无分页器、已提取 N 条、已滚动 M 次，要扩大覆盖请换/加关键词，而不是重复 `next-batch`。

### 推荐页穷尽铁律（26.12.02 起，池容量指标 26.12.08 修订）

推荐页的岗位池是**向下滚动逐批长出来的**，没滑到底就换关键词，等于把后面几十个岗位直接丢掉。实测推荐页全量池 = **450 个岗位**（30 页 × 15 条；服务端 page 31 起返回 0 且 `hasMore=false`）。因此：

- **穷尽指标只有一个：页面卡片数 ≥ 450**（`RECOMMEND_POOL_TARGET`，状态里的 `pool_target`）。达到 450 才算本关键词挖到底；
- **未达 450 一律不判穷尽、不许 `--step evolve`**：连续无新增只是"可能卡住"的信号，不是穷尽依据。`scroll_next_batch` 会在连续 `STABLE_THRESHOLD`(4) 次无新增且不足 450 时执行**强化加载**（抖动回滚 + 长等待，最多 8 轮）；仍不增长则返回 `error=pool_incomplete: X/450`，此时禁止换词，需人工确认登录态/风控/页面是否卡住；
- `--step evolve` 门禁双重校验：`is_exhausted()` **且** `total_cards ≥ pool_target` 才放行；`no_new_streak` 连续 2 批无新增也不再能单独放行；
- 旧状态兼容：若历史 `batch_state.json` 里 `exhausted=true` 但 `total_cards < 450`，加载时自动撤销穷尽标记并继续加载；
- 滚动预算 `MAX_TOTAL_SCROLLS` = **450 次**（与 450 池目标持平；450 张约需 30 次有效滚动，留足强化加载余量）。**预算用尽不是死锁**：池未满时按 `SCROLL_BUDGET_STEP` **自动 +50 续期**，累计额外额度上限 `SCROLL_BUDGET_MAX_EXTRA` = 150（即封顶 600 次）；续期到顶仍不满池，才返回 `error=scroll_budget_exhausted`，同样不判穷尽；
- 每次 `next-batch` 打印「池容量 X/450」与滚动进度；确实需要强行跳词（调试用）才加 `--force`。

**门禁适用范围（口径必须记准，26.12.08-d 修订）**：

- 450 管的是**「进入关键词搜索」这一步**，不是「开投」。正确表述：**每次搜关键词之前，必须先把推荐页滚满 450（=推荐页看完），才允许去关键词搜索**；推荐页没看完就去搜词，等于把后面几十个岗位丢掉。
- 门禁落在**两个入口**上，二者等价、都要过：
  - `--step evolve`（评估并给出下一个关键词）：`is_exhausted()` 且 `total_cards ≥ pool_target` 才放行；
  - `--step navigate-search --keyword X`（真正跳转到搜索结果页）：新增同样校验，池未满直接 `return False` 拒绝导航；`keyword_evolver.py --action navigate` 同步加同一门禁。
  - 只拦 `evolve` 不拦 `navigate-search` 是旧实现漏洞（可绕过 `evolve` 直接跳词），26.12.08-d 已补。
- **投递环节不受此门禁约束**：`init` / `next-batch` / `read` / `decide` / `write-decision` 全程不看 450，池子只有 60 张也照常读、照常投，不需要"开投前先滚满"。
- 已在关键词搜索模式（`page_state.page_type == "search"`）时换词不再拦：推荐页在此之前已过门禁。
- 调试才用 `--force` 跳过，正常流程禁止。

### 工作目录（26.12.02）

状态文件（`batch_state.json` / `page_state.json` / `serial_progress.json` / `surface_cache.json` 等）不再跟着当前目录走，解析顺序：

1. 环境变量 `BOSS_WORK_DIR`（显式指定时优先）
2. 技能目录下的 `_work/`（默认，首次自动创建）
3. 技能根目录（仅当检测到旧版遗留状态文件时沿用，避免历史进度丢失）

`--step init` 第一行会打印实际工作目录与来源，换机器/换目录排查时先看这一行。

### 启动自检与标签页清理（26.12.02）

- `--step init` 开头会校验 `user_profile.json` 及状态目录下关键 JSON：少逗号、括号不配对、BOM 这类问题直接给出**文件名 + 行:列 + 出错行上下文**，存在 `.bak` 时提示可用备份恢复；**不会自动改写你的配置**，自检不过就停下，不会半路抛 traceback。
- 多余 BOSS 标签页：`init` 会关掉除本轮目标页外的其他 BOSS 页面；每批滚动前的落点校验发现页面被切走时，会先关多余页并切回目标页再继续，只有确实无法恢复才停机并报 `tab_drift`。

`status` 与 `投递汇总.html` **同一统计口径**（`scripts/stats_core.py`：以 jobId 为唯一键合并会话与历史并去重），不会出现两套数字；两源状态冲突条数会在输出中标注。

### 决策方式（26.11.29-b）

一条决策只有两个字段：`decision`（APPROVE / REJECT）与 `reason`（一句话中文理由）：

```
python scripts/serial_loop.py --step write-decision --decision APPROVE --reason "文旅项目运营，12-18K，杭州，方向匹配"
```

判断依据写进 `reason` 就够：**不摘 JD 原句、不逐项举证、不留待查材料**，写完立刻进入下一条 `read`。
台账与汇总页只用于统计投递结果，不用于事后回溯某条决策怎么来的。

**APPROVE 的 3 条硬线（26.12.08-c，真投 20 份里 3 份偏松后定的）**：

1. **级别不越级**：标题或 JD 为总监 / 副总监 / 副总 / 总经理 / 合伙人 / 首席级，一律 REJECT。
   画像只覆盖经理及以下执行层，越级投出去对方不会回音（真投踩过「品牌副总监」「品牌总监」）。
   规则层这类命中 `级别现场岗` 会降 REVIEW 并写明「级别偏高」，语义层不得因带「品牌/运营」字样放行。
2. **不做零售 / 门店现场执行**：商场营运、门店营运、巡场督导、店务、卖场现场管理、楼层管理这类
   现场营运岗 REJECT——是卖场执行岗，不是业务运营 / 策划（真投踩过「商场营运专员」）。
   规则层同样标 `级别现场岗` 的「零售/门店现场执行」。
3. **乙方资历门槛要读懂**：JD 要求「乙方 / 4A / 广告公司 N 年全案经验」且 N ≥ 5 年、
   或要求独立带团队提案资历的，REJECT（真投踩过要 8 年乙方全案的「资深品牌全案策划」）。
   此类标题通常带「资深 / 全案 / ACD」，看到就回读经验年限，不要只看方向词。

规则层 `薪资勉强达标`（仅当画像配了 `salary_headroom_k`）才把「上限仅越过门槛不足 N K」的岗位直接拒（如 7-10K / 7-11K 对 10K 门槛、余量配 2K），
这类不再进语义层，不用手判。

JD 信息确实不足以判断的岗位，`reason` 写明缺什么即可，不需要另行标注。

### 去重口径（26.11.26 起）

- **算完成、不再重投**：投递成功；以及**终止态失败**——重复投递拦截、今日沟通上限、薪资/画像不符、
  **职位本身**已关闭/已下线/停止招聘、**平台画像不适配拦截**（`profile_mismatch`，弹窗「工作经历不匹配 /
  您的工作经历与该岗位要求不匹配…建议您选择其他职位沟通」）这类「再投也一样」的结果。
- **不算完成、下次自动重试**：临时性失败——卡片定位不到（`selector_broken`）、落点错位（`wrong_landing`）、
  按钮/遮罩暂不可点、结果识别不出（`consecutive_unknown`）；
  以及**技术性「已关闭」**：标签页已关闭、会话已关闭、WebBridge 连接已关闭、evaluate 失败等。
  这类只是页面/通道抖了一下，岗位还开着，下一轮照常重投（26.11.26 前会被误判成终止态而永久锁死）。
- 想让历史临时失败立刻重新进候选：`--step reset-failed`；连终止态一起清：`--step reset-failed --include-terminal`。
  顺序固定为**先归档、归档写成功才清台账**：归档失败则一条都不清并返回失败，重跑即可，不会出现「数据清了、归档记录没了」。
  成功记录一律不受影响。

命中风控字样会**立即停机**（不重试、不清障复投），停机原因码写入 `serial_progress.json` 并在 `--step status` / 汇总页展示。人工确认页面恢复正常后清除停机标记：

```
python scripts/serial_loop.py --step init --ack-risk
```

停机原因码：

| 原因码 | 触发条件 | 处置 |
|---|---|---|
| `risk_control` | 页面出现访问受限 / 异常行为 / 验证码 / 人机验证等字样，或跳转验证页 | 立即停机，人工到浏览器确认账号状态，验证通过后 `--ack-risk`；**禁止任何自动重试** |
| `auth_fail` | 登录态失效 | 人工重新登录后 `--step init` |
| `daily_limit` | 触发平台 150 次/日硬顶 | 次日再投 |
| `comm_limit` | 连续 3 条沟通上限、清障复投均无效 | 人工确认页面状态后 `--step init` |
| `selector_broken` | 连续 3 次关键按钮/面板找不到 | 多为页面改版，等适配信息更新后再跑 |
| `consecutive_unknown` | 连续 3 次无法识别投递结果 | 人工核对页面 |
| `target_reached` | 当日投递目标已达成 | 正常结束，不再续投 |

### 画像不适配弹窗（26.11.27-a 起默认行为）

点「立即沟通」后平台可能弹出「工作经历不匹配」拦截弹窗（DOM 为 `div.chat-block-dialog`，可见元素只有标题与
「个人中心」链接，没有确认按钮）。此前它既不在遮罩识别表里、也关不掉，引擎识别不到结果会落到 `unknown`，
连续 3 次即触发 `consecutive_unknown` 熔断并提示"疑似每日上限"，属误诊。现改为：

- 识别到该弹窗即判定 `profile_mismatch`，**先关闭弹窗再返回**。只点关闭图标 / 「知道了」这类关闭语义，
  **绝不点「继续沟通」「仍要沟通」**——不替用户往已被拒绝的岗位硬发消息；
- 该状态**归 skip 类**：计入台账终止态、不再重投，**不计入 `consecutive_unknown`**，不触发熔断；
- 弹窗已有独立探测，每次投递前的 preflight 先摘掉上一条残留，避免遮罩挡住卡片点击（页面表现为"点了没反应"）；
- 连续 5 条命中会在日志提示"建议调整搜索关键词或岗位画像"。

### 弹窗关闭链路加固（26.11.27-b）

真机复测发现 a 版的关闭动作"点一下就走"：平台关闭图标常点不掉，页面会异步重建弹窗，
旧实现既不复核也不清遮罩，日志显示已处理、实际遮罩还在，下一条卡片点不动。b 版改为：

- 关闭动作按 **点关闭图标 → 「知道了」→ 直接摘除 DOM** 逐级降级，每一步后轮询复核；
- 若整块 `chat-block-dialog` 连同全屏遮罩仍在，强制移除 dialog 节点与其遮罩层，而不是只关掉可见弹窗；
- 判定成功需通过**稳定窗口**校验（连续多次探测为空），防止异步重建被误判成已清理；
- 返回值为 `动作|verified` / `动作|still_present`：**关不掉时 preflight 直接失败并跳过该条**，
  不带病点击卡片，避免把"点了没反应"误记成 comm_limit / unknown。

> 工程侧核查说明（台账字段、防呆细节、真机验证数据）不随分发包下发，见工程源 `references/engineering-notes.md`。

> **给 Agent**：执行前必须通读 `references/execution-manual.md`。判断规则、两级沟通上限处理、运行期禁动页等全部执行口径都在那份文件里，以它为准。

## 运行稳定性
- 所有状态文件原子写（临时文件 + fsync + os.replace），中断不会留空文件/半截 JSON，重跑即可续投；
- **同一时刻只跑一轮**：动作类步骤启动时会抢一把运行锁（`run.lock`），已被占用就当场拒绝并退出（退出码 2）。
  并行的两次投递会互相覆盖进度台账，表现是已投递记录凭空消失、老岗位被重复投递。
  只想看进度不受影响：`--step status` 不加锁，跑任务时照常可查。
  同一把锁也覆盖所有会单独跑起来的写台账脚本（`serial_loop` / `deliver_engine` / `jd_reader` / `report_builder` / `surface_cache` / `keyword_evolver` / `recommend_loader`），
  所以手工调试单个脚本时同样会被挡住（这是对的：它和正在跑的那轮会互相覆盖台账）。只读的 `stats_core.py` 不加锁。
  查谁占着：`python scripts/run_lock.py --info`；确认无人在跑仍提示占用：`python scripts/run_lock.py --clear`。
  `--clear` 遇持锁进程还活着会拒绝（退出码 3）——删锁等于允许两个进程同时写台账；确认要强行拆互斥才加 `--force`。
  `--clear` 真的没删掉锁文件时返回退出码 4，并打印「清理失败」原文：Windows 上杀软实时扫描、搜索索引、资源管理器预览会短暂占用 `run.lock`，一删就 `WinError 32`。26.12.15-b 之前这种情况会被误报成「本来就没人持锁」，人以为清干净了，下一次跑还是被判占用。遇到退出码 4 时：关掉杀软实时扫描或资源管理器预览后重试，或直接删 `work/run.lock`。
  释放锁时同样做了重试（5 次 × 80ms）：删不掉会明确打印路径与 `--clear` 提示，不再静默吞掉，避免「已经结束但锁还在」卡住下一轮。
  崩溃/强杀留下的残留锁不必手工清，下次动作类步骤会自动接管（持锁进程已退出、或 pid 已被系统复用给别的进程，都视为残留）；
- 页面对齐以当前 DOM 实卡数为唯一真源（`--step next-batch` 重建窗口），队列与页面等长同序，`read/decide` 的 `--index` 即页面卡片位；
- 跑长任务禁止用管道截断输出（`| Select-Object -First N`、`| head -n N`），管道提前关闭会终止 python 进程；
- **决策熔断按「同一份 JD 反复批」判定（26.12.21-a）**：只统计同一份 JD（`read_ts` 相同）在 120s 内被 APPROVE 的次数，前 3 次照常放行，第 4 次再批才熔断（触发条件是窗口内同一份 JD 已批满 3 次）；
  逐条读不同岗位再逐条 APPROVE 不会触发（旧版按窗口内总次数 6 次就熔断，不同岗位连读连批会被误杀）。窗口内绝对次数 60 次仅作兜底。
  熔断窗口到期会**自动解除**，不需要再手工删 `decision_guard.json` 的 `circuit_open`；`--step init` 也不会清熔断状态，重跑前先看窗口是否已过。
- **滚动预算不再死锁（26.12.21-a）**：`next-batch` 的单轮预算 450 次，与 450 池目标持平；预算用尽而池未满时按 +50 自动续期，
  累计额外上限 150（封顶 600 次）。续期到顶仍不满池时，输出会给出可执行恢复路径（确认登录与渲染 → 人工滚回顶部 → 重跑 `next-batch`，
  或直接 `--step build-queue` 用现有卡数建队继续投），不再只报 `scroll_budget_exhausted` 让人无路可走。
- **已批未投不再变孤儿（26.12.21-a）**：投递结果 `unknown` / `failed` 或页面重置导致队列作废时，该岗位不会被丢弃：
  `--step orphan-scan` 只读盘点「已决策 APPROVE 但未投成功」的岗位，`--step rebind --job-id <jobId>` 按 jobId 在当前队列重新定位并输出补投命令。
  页面重置后旧索引必然错位，**不要按原 `--index` 硬投**；岗位已不在页面任何位置时不要硬投，先记录再继续投其他岗位。

## 免费体验与激活

- **首次运行当天免费**，可投满平台一天的上限。从第二天起需要激活码。
- 免费资格由服务端统一记录，删除本地文件不会重置。
- 激活：把激活码发给 Agent，由脚本执行
  ```
  python scripts/entitlement.py --activate <激活码>
  ```
  激活后本机记录授权状态，之后每天直接跑；查看状态 `--status`。
- 作者联系方式显示在技能生成的汇报页上；需要激活码或续期时按页面上的方式联系。

## 页面改版自动适配

平台页面会不定期改版。技能联网时会自动更新适配信息，拿不到或更新失败就沿用本机已有的版本，不影响使用；断网时直接用本机版本。

当前状态可用 `python scripts/cloud_client.py --status` 查看。

## 目录结构

```
SKILL.md                       # 本文件：定位、安装、配置
README.md                      # 快速上手
references/execution-manual.md # 执行手册（Agent 必读的细则）
scripts/                       # 全部执行脚本
dist/                          # 运行期资源
user_profile.example.json      # 画像模板
```

## 注意

自动化投递属于对平台页面的批量操作，存在账号风控风险，请自行评估后使用，建议把日投递量控制在合理范围。本 skill 仅在本机操作你自己的账号，不上传任何个人数据。
