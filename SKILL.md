---
name: boss-zhipin-deliver
slug: boss-zhipin-assistant
displayName: BOSS直聘自动化投递
version: "26.12.08-e"
description: BOSS直聘自动化投递技能。在已登录的 Chrome 上接管职位搜索与推荐页，按你填写的求职方向、城市、薪资下限与岗位画像逐条读取 JD 并做语义判断，符合的自动投递并跟踪结果，结束时生成 HTML 投递汇总。浏览器操作依赖 Kimi WebBridge（端口 10086），全程固定在本会话独立标签页（按标签页 ID 绑定、读 JD 与每次投递前校验落点、多余 BOSS 标签页自动清理），不抢占你正在看的页面。
summary: BOSS直聘自动化投递：在你已登录的 Chrome 上按求职方向、城市、薪资下限与岗位画像逐条读取 JD 做语义判断，符合的自动投递并跟踪结果，结束时生成 HTML 投递汇总。全程固定独立标签页并校验落点，不抢占你正在看的页面。
metadata:
  version: "26.12.08-e"
---

# BOSS直聘自动化投递 Skill

把「刷职位、读 JD、判断合不合适、投递并跟踪结果」这一段重复劳动交给 Agent 跑。你只需要填一份求职画像，剩下的逐条筛选与投递由 skill 驱动 Chrome 完成，结束时给你一份汇总。

## 能做什么

- 按关键词搜索职位、按页滚动加载岗位列表
- 逐条打开岗位读取 JD，按你设定的方向 / 薪资 / 排除规则判断投不投
- 自动投递已沟通并跟踪结果，命中沟通上限时自动停批
- 支持多求职方向同批覆盖，避免只跑单一方向
- 结束时生成 `投递汇总.html`，含投递明细与统计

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
| `daily_target` | number | 是 | 每日投递目标份数 |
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
python scripts/serial_loop.py --step init --extra 11   # 今天临时加 11 份目标（不改画像，次日自动失效；0 为清除）
python scripts/serial_loop.py --step next-batch    # 加载一批岗位 + 重建页面窗口
python scripts/serial_loop.py --step build-queue   # 生成与页面等长同序的队列（规则层自动初筛 + 产出比体检）
python scripts/serial_loop.py --step read --index N    # 读第 N 条 JD
python scripts/serial_loop.py --step read --indices 1,3,5  # 一次读多条：分别落盘 current_jd_<N>.json
python scripts/serial_loop.py --step decide --index N  # 投或不投
python scripts/serial_loop.py --step evolve        # 换关键词继续
python scripts/serial_loop.py --step finish        # 生成投递汇总.html
python scripts/serial_loop.py --step reset-failed  # 清掉可重试失败，让这些岗位重新进候选
```

查看进度：`python scripts/serial_loop.py --step status`

### 个人标准与通用默认剥离（26.12.08-e）

送审驳回：分发包里有两处把作者个人测试标准当成所有买家的默认，买家无从关闭。本版把这两处从通用默认里摘出去。

| 项 | 旧（错误做法） | 新 |
|---|---|---|
| 非目标行业硬排 | `job_filter.py` 里 `OFF_DIRECTION_WORDS` 写死 20 个行业词，命中即 REJECT，买家只能忍 | 删除该常量；改读画像字段 `off_direction_words`（选填，代码默认空 = 完全不按行业硬排）。示例清单只放 `user_profile.example.json`，作者自用清单只留在 `user_profile.json`。判定仍查 标题 + 公司名 + 行业 三字段 |
| 6K 隐含薪资底线 | 画像 `min_salary_k=0`（不限）时代码仍按 6K 判「薪资明显偏低」 | 删除 `SALARY_STRUCT_FLOOR_K`；恢复 `-k` 原口径：画像不填门槛 = 真的不限，无任何隐含底线 |
| 2K 薪资余量 | 26.12.08-c 把「上限越线不足 2K 即拒」写死在代码里，对所有买家生效 | 改为画像字段 `salary_headroom_k`（默认 0 = 不启用）；只有画像显式配置时才生效，rule 仍为 `薪资勉强达标` |
| 会所/空间运营放宽 | 只写在 `rules.json` 的 `direction` 段，全工程无人读取，实际不生效 | 从发货 `rules.json` 删除；以后属个人方向偏好的写进买家自己的画像 `core_prefer / generic_prefer`，不落通用规则 |
| 关键规则零触发检查 | `CRITICAL_RULES` 常量含「非目标行业」「薪资明显偏低」 | 改为 `critical_rules(profile)` 动态生成：只有画像配了 `off_direction_words` 才要求「非目标行业」必须触发，避免买家没配时误报异常 |
| run_lock 信号处理 | `_LOCKS` 恒空（`RunLock` 没登记），SIGINT/SIGTERM 下 `_release_all()` 空转；且 handler 里 `raise_signal` 重发信号，绕过 atexit/finally | `RunLock.__init__` 登记进 `_LOCKS`、`release()` 注销；handler 释放锁后不再重发信号，改 `raise SystemExit(128+signum)`，让 atexit / finally 正常执行 |

同步：`job_filter.py` 头部注释、5.5 行业黑名单说明、8.5/8.6 段注释、`profile_loader.py` 未填门槛告警文案均改为新口径（不再提「结构底线兜底」）。

验证（源码树 `python -m pytest tests -q`）：

| 项 | 实测 |
|---|---|
| 全量 | `764 passed`（0 failed）。算式可核对：上一版基线 `711` + 新文件 `tests/test_261208e_struct_cleanup.py` `49` 例 + `tests/test_261208c_level_field_salary.py` 补的 `4` 例 = `764` |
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

验证：新增 20 条回归用例（开 / 关 / 缺键 / 通用中介不受开关影响 / 自定义词仍生效），用例文件 `tests/test_261208d_headhunter_switch.py`；同版另加 `tests/test_261208d_navigate_pool_gate.py`（450 门禁 6 例）。全量 `711 passed`。

### 级别与薪资口径收紧（26.12.08-c）

20 份真投复盘，除城市字段外还暴露两类口径问题：级别/职能错配被投出去，以及低薪岗白读 JD。

| 问题 | 现象 | 修正 |
|---|---|---|
| 级别错配（P1） | 「品牌副总监」「品牌总监」按「品牌」字样放行，实为总监级，与画像经验错配，对方不会回音 | 新增 `LEVEL_MISMATCH`（总监/副总/总经理/合伙人/首席等），命中降 REVIEW 且 `reason` 写明「级别偏高」 |
| 零售现场执行岗（P1） | 「商场营运专员/主管」被当业务运营投出去，实为卖场巡场/督导/店务执行岗 | 新增 `FIELD_EXEC`（商场营运 / 商场运营 / 门店营运 / 现场营运 / 营运专员 / 营运主管 / 营运经理 / 督导 / 巡检 / 店务 / 卖场 / 现场管理 / 楼层管理，共 13 词，代码内清单以此为准），命中降 REVIEW 并标「零售/门店现场执行」 |
| 低薪岗白读 JD（P2） | 7-10K、7-11K、8-11K 这类上限只越过 10K 门槛不足 2K 的岗位，读 JD 后基本否掉 | 新增 `薪资勉强达标`：上限越线 < 2K 判 REJECT；越线 ≥ 2K 仍走 `薪资可谈`。★26.12.08-e 起该 2K 余量改为画像字段 `salary_headroom_k`（默认 0 = 不启用），不再对所有买家生效 |

SKILL.md「决策方式」同步补了 APPROVE 的 3 条硬线（级别不越级、不做零售现场执行、乙方 N ≥ 5 年全案要求拒绝）。

验证：同一批 30 张真实卡片，规则层判定由「PASS 6 / REVIEW 18 / REJECT 6」变为「PASS 6 / REVIEW 15 / REJECT 9」，
多出的 3 条 REJECT 全部是上限勉强过线的低薪岗；全量测试 `678 passed`（新增 16 条本版回归用例，用例文件 `tests/test_261208c_level_field_salary.py`）。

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
| 核验后停错页 | `step verify-chat` 结束后可能停在聊天/详情页，下一轮 read 落点错位 | 新增 `_restore_target_page(attempts=3)`，`finally` 里无条件复归目标列表页 |
| 会话佐证上限不健壮 | 画像里 `chat_verify.limit` 填 0 或负数会被夹成 1，等于把「不限」变成只核 1 条；填非数字直接抛异常 | 改为 try 解析：正数取 min(60, n)，0/负数/非数字一律按「不限」处理 |

验证：源码树全量 `661 passed`；运行副本 `30 passed`；口径一致性 `13 PASS / 0 FAIL / 0 SKIP`（金标准样本 128 条已纳管）。该数另见交付快照 `_bak/deploy_run_20261208_1236/SKILL.md`、`_bak/pre_sync_20261208_1926/SKILL.md` 同文记录。

### 二轮真投修复（26.12.05）

12.05 又真投 25 份（20 + 两次追加），暴露的都是「数字口径」和「流程自锁」问题：

| 问题 | 现象 | 修正 |
|---|---|---|
| 成功口径与页面刷新 | 点了投递但消息列表查不到该会话，曾被当成「幽灵成功」单列 | 成功判定 =「立即沟通」→ 出现弹窗 →「留在此页」已点击；`chat_state=missing` **照常计入成功**，同时记 `unrefreshed`（页面刷新延迟，不需补投、不计失败）；`ghost` 恒为 0，只作兼容字段保留 |
| 达标后仍催补投 | 已补投达标，仍打印「需补投」自相矛盾 | 达标时改说「已由后续投递补足，不影响达标」；仅在未达标时提示补投 |
| finish 与 verify 死循环 | 提示先跑 `verify-chat`，跑完再 finish 又提示同一句 | `finish` 内部先自动补证，成功就不再催；仍缺的是历史批次（无法回溯），文案说明 |
| 单条 read 被门禁误拦 | `strict_jd_gate` 只认 `current_jd_<N>.json`，单条 `read` 不写该文件，旧文件与目标岗位不匹配时被拒投 | 单条 `read` 同步落盘 `current_jd_<N>.json`，与批量读一致 |
| 临时加量语义错 | `--extra 2` 在已投 23 份时仍按「基础 20+2」算，等于没加 | 改为「在当前已投基础上再追加 N」，生效目标 = 已投 + N；投递目标/停机理由/汇总页统一用生效目标 |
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
| 汇总页反复重写 | 每投一份都重写 `投递汇总.html` | 自动重建加 600 秒节流，最终版由 `--step finish` 出；`BOSS_FORCE_SUMMARY=1` 可强制刷新 |

临时加量不再改 `user_profile.json`：`--step init --extra N` 把当天配额写进 `daily_quota.json`，`status` 会标出「临时配额 +N（基础 20）」与清除命令；`status` 的今日数一律取统一台账（与 `投递汇总.html` 同源），不再与授权侧计数混淆。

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
- 滚动预算 `MAX_TOTAL_SCROLLS` 由 80 提到 200（450 张约需 30 次有效滚动，留足强化加载余量）；预算用尽但池未满时返回 `error=scroll_budget_exhausted`，同样不判穷尽；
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
  崩溃/强杀留下的残留锁不必手工清，下次动作类步骤会自动接管（持锁进程已退出、或 pid 已被系统复用给别的进程，都视为残留）；
- 页面对齐以当前 DOM 实卡数为唯一真源（`--step next-batch` 重建窗口），队列与页面等长同序，`read/decide` 的 `--index` 即页面卡片位；
- 跑长任务禁止用管道截断输出（`| Select-Object -First N`、`| head -n N`），管道提前关闭会终止 python 进程；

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
