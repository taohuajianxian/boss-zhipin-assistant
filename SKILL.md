---
name: boss-zhipin-deliver
slug: boss-zhipin-assistant
displayName: BOSS直聘自动化投递
version: 26.12.05-k
description: BOSS直聘自动化投递技能。在已登录的 Chrome 上接管职位搜索与推荐页，按你填写的求职方向、城市、薪资下限与岗位画像逐条读取 JD 并做语义判断，符合的自动投递并跟踪结果，结束时生成 HTML 投递汇总。浏览器操作依赖 Kimi WebBridge（端口 10086），全程固定在本会话独立标签页（按标签页 ID 绑定、读 JD 与每次投递前校验落点、多余 BOSS 标签页自动清理），不抢占你正在看的页面。
summary: BOSS直聘自动化投递：在你已登录的 Chrome 上按求职方向、城市、薪资下限与岗位画像逐条读取 JD 做语义判断，符合的自动投递并跟踪结果，结束时生成 HTML 投递汇总。全程固定独立标签页并校验落点，不抢占你正在看的页面。
metadata:
  version: "26.12.05-k"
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
| `prefer_no_headhunter` | boolean | 否 | 是否排除猎头岗位 |
| `c_exclude` / `t_exclude` | string[] | 否 | 自定义公司名 / 标题排除词，不填走内置通用默认 |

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
| `next-batch` 与 `evolve` 互锁 | 页面已挖尽但未报穷尽，两命令来回提示空转 | 连续 2 批滚动无新增即记 `no_new_streak.json`，`evolve` 门禁放行；换关键词时计数归零 |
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

### 推荐页穷尽铁律（26.12.02）

推荐页的岗位池是**向下滚动逐批长出来的**，没滑到底就换关键词，等于把后面几十个岗位直接丢掉。因此：

- `--step evolve` 会先读分批状态里的 `exhausted`：**未穷尽直接拒绝换词**，只打印当前滚动进度（已滑 X/80 次、还可滑 Y 次）并提示继续 `--step next-batch`；
- 穷尽条件只有三种：检测到页面底部标记、连续 4 次滚动无新增、累计滚动达到 80 次上限；
- 每次 `next-batch` 都会打印「已滑 X/80 次（还可滑 Y 次）」和「未穷尽：处理完本批必须继续 next-batch」；
- 确实需要强行跳词（调试用）才加 `--force`：`--step evolve --force`，正常流程不要用。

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
