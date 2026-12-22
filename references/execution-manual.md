# 执行手册（Agent 必读）

> 本文件是 `SKILL.md` 的执行细则。凡是运行本 skill，**必须先完整读一遍本文件**，
> 再按下面步骤执行。`SKILL.md` 只讲「是什么、怎么装、怎么配」，执行口径一律以本文件为准。

---

## 一、运行前提

| 依赖 | 要求 |
|---|---|
| Kimi WebBridge | 端口 10086，daemon 需运行；所有浏览器操作走 `use_skill("kimi-webbridge")`，禁止 CDP 直连 |
| Chrome | 需已登录 BOSS直聘（本人账号） |
| Python | 3.9+，依赖见 `requirements.txt` |
| 工作目录 | 默认用当前会话 output 目录，可用环境变量 `BOSS_WORK_DIR` 覆盖 |

首次使用先跑环境自检：

```
python <SKILL_DIR>/scripts/env_check.py
```

自检含账户匹配检查（`user_profile.json` 里的姓名/城市 vs 实际登录账号）。

---

## 二、核心原则

1. **执行脚本**：一律用 `python_executor` 运行 `<SKILL_DIR>/scripts/` 下的 .py 文件。
2. **脚本即权威**：所有页面导航必须经本 skill 的 CLI 步骤执行（`--step init`、`--step navigate-search <kw>`），**严禁 Agent 自行构造 URL 后用 `window.location` 或 evaluate 绕过**。URL 常量只以脚本为准，凭记忆或猜测的 URL 一律不可信。
3. **AI 决策**：岗位 APPROVE / REJECT 必须由 Agent 依据 `user_profile.json` 语义判断，不得硬编码匹配。
4. **知识来源只认云端适配数据**：页面选择器、点击动作一律取自云端同步的适配数据（本机缓存），不要手写选择器或临时拼接脚本塞进 evaluate。随包不带适配数据，首次运行先联网同步。
5. **运行期严禁动页**：`init → next-batch → read → decide → evolve` 全流程严禁页面切换、刷新、导航、切标签页。推荐列表一旦被重排，`read` 就找不到已缓存卡片。read 失败 = 立即停止并提示用户，**绝不自行刷新/切页/滚动重试**；恢复只能经用户确认后重跑 `--step init`。
6. **独立标签页 + 落点校验**：全程固定在本会话自己打开的 BOSS 标签页，绝不借用用户当前查看的页面。首次进入（`--step init`）与换关键词（`--step navigate-search`）后，脚本会清理多余的 BOSS 标签页并把当前页（连同 `session`）登记为目标页，认页时校验 `session` 是否与本轮一致（不一致视为无目标页，重新登记，不会被别的进程/安装副本写脏的台账带偏）；此后每次投递前都以「目标页 URL + 活动页 URL」比对，落点不符**直接停机**（`wrong_landing`），不会将就着在错页上投。标签页管理是脚本内部行为，Agent 侧仍禁止手动动页。
7. **激活必须走 CLI**：用户把激活码发到对话后，必须执行 `python scripts/entitlement.py --activate <CODE>`，**严禁只口头回复「已激活」**；授权判定只认脚本落盘的 `license.json`。

---

## 三、CLI 步骤总览

| 步骤 | 命令 | 作用 |
|---|---|---|
| init | `serial_loop.py --step init` | 授权门禁检查、检查 WebBridge、导航推荐页、重置状态；**并按代次隔离**：上一轮残留的 `decisions/` 与 `current_jd_<N>.json` 序号快照整批移入 `archive/init_<时间戳>/`，避免新队列命中同序号的旧决策。投递台账、历史记录、汇总等永久数据不动 |
| init --extra | `serial_loop.py --step init --extra X` | 只给今天临时加减投递目标（写 `daily_quota.json`，次日自动失效）。`X` 用正数表示追加份数，**用负数表示临时降额**（`-X`，从当日目标里扣掉 X 份），传 `0` 表示清除临时额度；**不改 `user_profile.json`**。`X` 换成你自己的数字，示例里的数字不是上限 |
| next-batch | `serial_loop.py --step next-batch` | 滚动加载一批约 50 条岗位，追加到缓存 |
| build-queue | `serial_loop.py --step build-queue` | 生成与当前页面等长同序的 `jd_to_read.json`（规则层自动初筛 + 索引对齐 + 关键词产出比体检） |
| read | `serial_loop.py --step read --index N` | 读取第 N 条 JD 到本条 `current_jd_<N>.json`（26.12.21-d 起全局快照已移除） |
| read 批量 | `serial_loop.py --step read --indices 1,3,5` | 一次读多条，逐条落盘 `current_jd_<N>.json`（投递前核对优先认该文件，避免被下一条覆盖）；**一次最多 5 条**，超限直接拒绝执行并提示分批 |
| decide | `serial_loop.py --step decide --index N` | 执行上一步决策：投递并检查目标。无可校验决策（含槽位文件与主文件都不存在、或两者都为空）、或决策的 `jobId` 与本条目标岗位不一致时**以退出码 3 失败退出**、不投递，上层不得当作已完成 |
| write-decision | `serial_loop.py --step write-decision --index N --decision APPROVE --reason "理由" [--job-id jid_xxx]` | 按索引落盘决策到 `decisions/decision_<N>.json`（`--index` 不传则回退进度文件当前索引；批量预写须显式 `--index N`）。`--job-id` 可省略，省略时由本轮待投队列第 N 条回填并在落盘前打印回填来源；决策 jobId 与队列第 N 条不一致或队列取不到第 N 条时拒绝落盘 |
| evolve | `serial_loop.py --step evolve` | 评估结果，取下一个搜索关键词 |
| navigate-search | `serial_loop.py --step navigate-search --keyword "词"` | 按关键词搜索导航 |
| finish | `serial_loop.py --step finish` | 生成投递汇总 HTML（强制）并用默认浏览器打开（26.12.22-a 起；一轮只在结束时打开一次，同一轮不重复弹；打不开只告警） |
| status | `serial_loop.py --step status` | 查看当前进度 |
| probe | `serial_loop.py --step probe` | **只读**探测断点现场（不滚动/不刷新/不点击），判定页面处于新开未滚 / 滚到一半 / 已滚满可续投 / 换页换词作废 / 已滚过但本机没数据，并给出下一步命令 |
| reset-failed | `serial_loop.py --step reset-failed [--include-terminal]` | 归档并清除失败记录（默认只清可重试失败），让这些岗位重新进候选；**先归档、归档写成功才动台账**，归档失败则一条不清并返回失败（重跑即可收敛）；成功记录不动 |
| ack-risk | `serial_loop.py --step init --ack-risk` | 人工确认风控页/限流已解除，清除停机标记后重新 init |
| orphan-scan | `serial_loop.py --step orphan-scan` | **只读**盘点「已批未投成功」的孤儿岗位（决策为 APPROVE，但投递状态为空 / `unknown` / `failed` / `comm_limit` / `profile_mismatch` / `selector_broken`；`skipped` 不算），逐条打印原索引、jobId、状态、决策时间，并标注是否还能在当前队列按 jobId 定位；同时给出当前队列条数、`queue_epoch` 与是否作废。**不写任何文件、不动台账** |
| rebind | `serial_loop.py --step rebind --job-id <jobId>` | 按 jobId 在当前队列重新定位（也接受 `--index N` 反查 jobId），校验 jobId 一致后打印新的索引与可直接执行的补投三连（`read` → `write-decision --job-id` → `decide`）。定位不到时返回非 0：页面重置后旧索引必然错位，**不得按原索引硬投**，先 `--step next-batch` 把池子滚回原位再 rebind；岗位已不在页面任何位置时不要硬投，用 `--step orphan-scan` 记下后继续投别的岗位 |

**已批未投的孤儿岗位处理（26.12.21-a）**：投递结果为 `unknown` / `failed`，或页面重置导致队列作废时，该岗位不会从台账里消失，但它的 `decision_<N>.json` 原索引已经失真。恢复顺序固定为 `orphan-scan` 盘点 → `rebind --job-id` 定位新索引 → `read --index 新索引` → `write-decision --index 新索引 --job-id <同 jobId>` → `decide --index 新索引`。每一步都带 jobId 校验，任何一步报 jobId 与目标不符都立即停下重查，不允许跳步硬投。

**岗位身份与阅读缓存的分工（26.12.21-b，26.12.21-d 收口）**：`jd_to_read.json`（本轮待投队列）是岗位身份的唯一权威——第 N 条是谁，只看队列第 N 条的 `jobId`。`current_jd_<N>.json` 是唯一的阅读缓存：保存本条 JD 正文与本条读取时刻，供判断与投前核对使用，**不参与身份判定**。26.12.21-d 起「最近一条」的全局快照已彻底移除，不再有任何三位一体的回退链。由此有三条操作后果：①APPROVE 的读取时刻只按本条 `current_jd_<N>.json` 取，本条缓存缺失即拒写，不再回退任何全局快照；②队列取不到第 N 条时写决策会直接拒写，此时不要改缓存去绕，先用 `--step build-queue` 或 `--step next-batch` 把队列摆正再写；③批量读与写判断必须交错进行，见下一条硬规矩。

**批量读的硬规矩（26.12.21-d）**

1. **一次最多 5 条**：`--indices` 超过 5 条直接拒绝执行，不读取任何一条、不做静默截断，并打印建议批次；要读更多就分多次调用。
2. **读完一批立刻逐条写判断**：每批读完后马上 `--step write-decision --index N` 把本批每条写完，写完再读下一批。禁止「先读一大批再统一判断」。
3. **记不清就回读原文**：写判断前若记不清某条的薪资区间、方向要求或排除项，必须回读该条落盘的 `current_jd_<N>.json` 原文（也可 `--step read --index N` 重读），禁止凭压缩后的会话记忆下判断——记忆里的条件一旦串条，决策就会批到别的岗位上。
4. **没有全局快照可依赖**：`read` 不再产生也不再读取「最近一条」的全局快照，按序号取 `current_jd_<N>.json` 是唯一路径。



状态文件（位于 WORK_DIR）：`page_state.json`、`batch_state.json`、`surface_cache.json`、`page_window.json`（含 `queue_epoch` 队列代际）、`page_probe.json`（最近一次现场探测结果，由 probe / read / next-batch 写入）、`jd_to_read.json`（岗位身份唯一权威）、`current_jd_<N>.json`（第 N 条 JD 的阅读缓存，含本条读取时刻；26.12.21-d 起不存在全局快照）、`decision.json`、`stream_progress.json`、`no_new_streak.json`（连续 2 批滚动无新增计数，换词即归零）、`daily_quota.json`（当天临时配额，次日失效）。

授权状态目录默认 `~/.boss_zhipin_deliver/`（可用 `BOSS_LICENSE_DIR` 覆盖）：`license.json`、`plan.json`、`usage.json`、`sync.json`。

---

## 四、执行流程

### 步骤 0：确定 WORK_DIR

使用当前会话 output 目录，或设置 `BOSS_WORK_DIR`。

### 步骤 1：初始化

```
python <SKILL_DIR>/scripts/serial_loop.py --step init
```

脚本先做授权门禁检查（免费首日或已激活均放行），再检查 WebBridge、导航推荐页、重置状态文件。
门禁未放行时 init 会停止并打印联系方式，**Agent 不得绕过 init 自行导航或改状态文件来跳过**。

> **URL 陷阱（必须遵守）**：`/web/geek/recommend` 是已沟通/已投递历史页，不是推荐页。页面标题为「BOSS直聘」且含「已投递」「沟通过」字样即为错页。正确的职位搜索页是 `https://www.zhipin.com/web/geek/job`（实际跳转后为 `/web/geek/jobs`，标题为「{城市名}招聘」）。导航后必须 snapshot 验页：标题不含目标城市名 = 错页，立即修正。

WebBridge 不可达时，先 `use_skill("kimi-webbridge")` 确保 daemon 运行。

### 步骤 1.5：确认投递方向（必须执行）

读取 `user_profile.json`，向用户展示以下筛选规则并等待确认，才能进入步骤 2：

- 用户姓名 `user_name`
- 目标城市 `target_city`（编码 `city_code`）
- 最低薪资 `min_salary_k`（单位 K，0 表示不限）
- 日投递目标 `daily_target`
- 目标领域描述 `domain_description`（未填则展示 prefer/avoid）
- 偏好岗位 `prefer` / 排除岗位 `avoid`
- 是否排除大厂 `prefer_no_big_company`、是否排除猎头 `prefer_no_headhunter`
- 搜索关键词 `search_keywords`（前 10 个）

展示后询问：用默认规则，还是需要调整？确认后进入步骤 2。

### 步骤 2：中层循环 — 滚动加载 + 队列生成

**2a. 滚动加载**

```
python <SKILL_DIR>/scripts/serial_loop.py --step next-batch
```

加载一批岗位追加到 `surface_cache.json`，**同时重建当前页面窗口 `page_window.json`**（取尾部 `total_cards` 条 = 页面真实卡片顺序）。输出末尾会提示下一步运行 build-queue。

**2b. 生成对齐队列（强制）**

```
python <SKILL_DIR>/scripts/serial_loop.py --step build-queue
```

生成与页面**等长同序**的 `jd_to_read.json`：index N 严格等于页面第 N 张卡片，`page_order` 取自页面窗口。规则层（`scripts/job_filter.py`）自动初筛，输出三态：

- **PASS**：命中画像核心方向（住宿/文旅/OTA/民宿/景区/电商/AI 工具等），优先 read → approve；
- **REVIEW**：规则无法断言（薪资下限低但上限达标、泛方向岗位、面议薪资、与画像无显性交集），交语义层判断；
- **REJECT**：硬排除并标记 `skip=true` 占位（餐饮/网咖/助理/实习、行业黑名单、中介/匿名/培训机构、低价值岗、薪资上限低于门槛），read 时自动跳过、不消耗读取动作。

**硬性约束**：

- 禁止手工编写 `jd_to_read.json`；
- 禁止在逐条 read 期间再调 next-batch —— 一旦页面滚动，索引与卡片的对应关系立即失效，会出现"读到的 JD 与队列标题不符"；
- 队列穷尽后才进入步骤 4 evolve。

### 步骤 3：内层循环 — 逐条读 JD + 决策 + 投递

按 `page_order` 顺序，对 `jd_to_read.json` 中每条岗位：

**3a. 读取 JD**

```
python <SKILL_DIR>/scripts/serial_loop.py --step read --index N
```

结果写入本条 `current_jd_<N>.json`（26.12.21-d 起不再产生全局快照）。

read 阶段有两类**不读 JD 的自动跳过**（均直接写 `decision.json=REJECT`，索引占位保持不变）：

- **规则排除**：该条 `skip=true`；
- **重复投递拦截**：该 `jobId` 已在累计台账 `delivery_unified.json` 中**投递成功**，或属于**终止态失败**（重复投递拦截、今日沟通上限、薪资/画像不符、职位本身已关闭/已下线/停止招聘、平台画像不适配拦截 `profile_mismatch` 等「再投也一样」的结果）——跨会话去重，防止按钮仍显示"立即沟通"导致重复投递。**临时性失败不算拦截**（卡片定位不到、落点错位、遮罩不可点、结果识别不出，以及「标签页已关闭 / 会话已关闭 / WebBridge 连接已关闭」这类技术性关闭）：这些岗位下次仍在候选里，会自动重读重投；不想等下次可先跑 `--step reset-failed`。

**3b. Agent 决策** — 输出 APPROVE / REJECT：

- **APPROVE**：命中 `prefer` 方向、薪资**上限** ≥ `min_salary_k`（若设了；区间如 7-9K 下限低但上限达标属可谈，不应一刀切拒绝）、城市匹配、不在 `avoid` 内
- **REJECT**：命中 `avoid`、`domain_description` 排除领域、猎头/外包（若 `prefer_no_headhunter`）、大厂（若 `prefer_no_big_company`）、或低相关岗位
  - 注（26.12.08-d）：猎头 / 招聘代理（猎头、猎聘、人才服务、人才中介、RPO、招聘服务）已从通用硬编码移到画像开关，规则层按公司名先判 —— `true`（默认）直接 REJECT，`false` 时本层不按"猎头"名号拒，改由本层（语义）看 JD 值不值得投；通用人力中介（人力资源 / 人力 / 劳务 / 外包服务 / 众包）仍是硬排除，开关管不到。
- **REJECT（城市兜底，2026-11-18 新增）**：标题或 JD 写明非 `target_city` 的工作地 —— 形如「（宁波上班）」「驻上海」「工作地点：温州」「能接受温州工作」「长期派驻外地」—— 一律 REJECT，reason 标"异地工作地点"。规则层只能识别标题里的异地信号，JD 正文里的异地要求由语义层负责。仅 `target_city` 与境外驻外（新加坡/香港/澳门/日本）放行。
- **REJECT（职能岗兜底，2026-11-18 新增）**：岗位职能本身是剪辑/拍剪/后期/摄像/摄影/美工/平面设计/视觉设计/AI训练师/数据标注时，即便 JD 出现"信息流/千川/投放素材"等方向词也一律 REJECT —— 方向词出现在 JD 里不代表这是方向岗。
- 不确定时宁可 REJECT

**3b-1. 决策格式（26.11.29-b）**

一条决策只需要 `decision` 与 `reason` 两个字段：

```json
{"decision": "APPROVE", "reason": "文旅项目运营，12-18K，杭州，方向匹配"}
```

不用附带额外字段、不用逐字摘 JD 原句、不用留任何待查材料。判断依据写进 `reason` 即可，
写完立刻进入下一条的 `read`；台账与汇总页只做投递结果统计。

**3b-2. 写入方式**（优先 CLI，脚本原子覆写）

```
python scripts/serial_loop.py --step write-decision --index N --decision APPROVE --reason "文旅项目运营，12-18K，杭州，方向匹配" --job-id jid_xxx
```

`--job-id jid_xxx`（26.12.20-a 引入，26.12.21-b 收口）：显式声明本条目标岗位。省略时**只从本轮待投队列第 N 条回填**（26.12.21-b 起单一事实来源），并在落盘前打印回填来源；`current_jd_<N>.json` 只当阅读缓存，不再作为身份凭证（26.12.21-d 起全局快照已移除）。落盘前只做一件事：决策里的 jobId 与队列第 N 条比对，不一致或队列取不到第 N 条一律拒绝落盘，退出码 1，且不留半成品决策文件。缓存里写着什么 id 都不影响这条判定——缓存被改写、缓存与队列不同步都洗不白错配。

`--index N`：决策按索引落盘到 `decisions/decision_<N>.json`（`decision.json` 仅保留兼容镜像），批量预写多条决策时**必须显式传 `--index`**，否则会互相覆盖；不传则回退进度文件当前索引。`decide` 按索引优先读对应文件；但该文件为空（`null` / `{}` 占位）或**缺 `jobId`** 时视为无效残留，自动退回主文件 `decision.json` 读取，不会因为空占位文件而误判「无决策」；决策里的 `jobId` 若与本条目标岗位不一致，直接拦截报错并以退出码 3 退出，不投递。槽位文件与主文件**都不存在**时同样按「无有效决策」处理：打印 `FAILED(no_decision)` 并以退出码 3 退出——这正好覆盖 `init` 把 `decision.json` 归档之后、`write-decision` 落盘之前误跑 `decide` 的状态，此时必须先 `read --index N` 再 `write-decision --index N`，不能把这条失败当成跑完。

**3b-3. 手写兜底（仅 CLI 不可用时）** —— 整块覆写 `decision.json`：

```
python -c "import json; json.dump({'decision':'APPROVE','reason':'...'}, open(r'WORK_DIR/decision.json','w',encoding='utf-8'), ensure_ascii=False)"
```

### 步骤 4：外层循环 — 关键词进化

```
python <SKILL_DIR>/scripts/serial_loop.py --step evolve
```

取到新关键词后：

```
python <SKILL_DIR>/scripts/serial_loop.py --step navigate-search --keyword "关键词"
```

回到步骤 2。**关键词穷尽 → 强制跳步骤 5**，不允许卡在步骤 4。

> **450 池容量门禁的适用范围（26.12.08-d 口径）**：门禁只管「进入关键词搜索」这一步，`evolve` 与上面的 `navigate-search` 两个入口都会校验；推荐页没滚满 450（=推荐页没看完）时 `navigate-search` 会被直接拒绝并要求先 `--step next-batch`，正常流程不要用 `--force` 绕过。**投递侧不受此限**：`init`/`next-batch`/`read`/`decide`/`write-decision` 全程不看 450，池子只有几十张也照常读、照常投，不存在"开投前必须滚满"的门禁。

### 步骤 5：生成汇报（强制，不可跳过）

```
python <SKILL_DIR>/scripts/serial_loop.py --step finish
```

下列任一条件触发时都必须立即执行：投递目标达标、致命错误、页面穷尽且无新关键词、用户要求停止。

生成 `投递汇总.html` 到 WORK_DIR，并在确认文件落盘后用默认浏览器自动打开（26.12.22-a 起：逐条 `decide` 只重建文件、不打开，打开动作只发生在一轮投递结束时，且同一轮最多一次）；打不开（无默认浏览器、找不到打开程序、启动器返回非 0、启动器抛错）只打印 `[汇总] ⚠ 汇总页未自动打开: 原因（不影响投递结果）`，command 退出码与投递结论都不受影响，启动器 15 秒不退出即放弃等待并结束它，不阻塞收尾。需要批量后台跑、不想弹窗时设环境变量 `BOSS_NO_AUTO_OPEN=1`，汇总页照常生成只是不打开。汇报页是纯静态文件，页面输入框只帮用户拼一句话，**不会真的激活**；真激活必须由 Agent 执行 `entitlement.py --activate`。


### 统计口径与成功判定（26.12.03-i 起；26.12.11 修订）

**1. 日目标按「当天」判定，不按累计**
- 达标只看今天投出去的份数，累计成功只用于展示和查重，不再参与达标判定。
- 以前拿累计数跟 `daily_target` 比：跨天不归零，累计一超过目标就永久判「已达标」，只能手工把 `daily_target` 改大才能继续投。现在不用改配置，第二天自动重新计数。
- 升级前的老记录没有投递日期，一律不计入今天，`--step status` 会单独提示「另有 N 条历史成功记录无投递时间戳」，不是漏算。

**2. 投递成功的判定口径（26.12.11 修订）**
- 判定只有一条：点「立即沟通」→ 出现招呼弹窗 → 点「留在此页」，出现即算成功；判定只看页面当场结果，与消息列表里会话是否已刷出无关。
- 聊天核对（消息列表侧回执）流程自 26.12.09-b 起不再参与判定，26.12.11 版本已把残留实现一并清理：`已确认 / 弱送达 / 无会话 / 未核验` 四个回执状态、「页面刷新提示」以及「未刷出会话」「幽灵」一类计数与提示全部不再产生，统计与报表只按上面这一条口径出数。

**3. 投递当下抓不到回执是常态**
- 点完「留在此页」后按钮文案刷新有延迟，程序会重复确认几轮（默认 6 轮 × 0.8 秒，单次上限 10 轮），需要调整可让 Agent 改配置。
- 即便如此，真机上仍有部分岗位当场只能确认「已点击」而看不到送达痕迹，这是页面时序决定的，**不是投递失败**。投递成功口径只看「立即沟通 → 招呼弹窗 → 留在此页」；消息列表刷没刷出会话，既不影响份数，也不用补投。

**4. 候选缓存**
- `surface_cache.json` 追加时按 `jobId` 去重（同一岗位保留最新一条），并只保留最近 1200 条（环境变量 `SURFACE_CACHE_MAX` 可覆盖），不会越跑越大。

---

## 五、决策硬性规则（优先级高于通用判断）

1. **保险业完全不投**：标题、公司名、行业标签任一含「保险/寿险/财险/保险经纪/保险代理/续保/车险」→ 直接 REJECT，不看薪资与方向。
2. **兼职岗位可投但门槛远高于全职**，须同时满足三项，缺一即 REJECT：
   - 方向高度贴切：命中 `core_prefer` 核心方向词（仅命中 `generic_prefer` 泛词不放行）
   - 公司成立年限 ≥ 5 年（信息缺失视为不达标）
   - 公司背景可靠：名称含集团/股份/国企/控股，或已上市/有融资轮次/百人以上规模
3. **薪资解析**只认 `K`、`元/月`、`万/月`；`元/时`、`元/天`、`元/次` 一律按兼职处理，不套用月薪下限。
4. **匿名公司名（猎头代招）一律不投**：公司名以「某」开头，或含「某大型/某知名/某中型/某小型/某上市/某公司/某集团/知名XX公司」等模糊指代 → 直接 REJECT。
   - 判定正则：`^(某|知名)|某(大型|知名|中型|小型|上市|公司|集团|企业)`
   - 理由：匿名岗位无法核实雇主与岗位真假，投递后多为简历倒卖或长期挂单。
5. **合作/合伙/自带人脉类一律不投**：标题或 JD 含「合伙人/城市合伙人/事业合伙人/联合创始/股东/资源入股/自带资源/自带人脉/自带客户/人脉变现/事业伙伴/众筹/共创/合作」→ 直接 REJECT。
   - 理由：本质是资源置换或自负盈亏的分成合作，非雇佣关系，无底薪、不缴社保。
   - 判为 REJECT 时须在 `decision.json` 的 `reason` 写明命中哪一条。
6. **判断依据**：`reason` 一句话说清为什么投或不投（职能、城市、薪资、方向）。
   不需要摘 JD 原句、不需要逐项标注、不需要留待查材料；判断完就投，事后不回看单条决策。

### 方向权重规则

- `search_keywords` **顺序即权重**。`direction_priority` 中声明为同等权重的多个方向，其关键词应在 `search_keywords` 中紧邻排列、同批覆盖，不允许某方向因排序靠后长期轮不到。
- **当日开跑必须覆盖各同权重方向**：当日头 4 个执行的关键词中，至少 2 个属第二同权重方向；`--step evolve` 返回的首个关键词未覆盖时，Agent 需主动改跑该方向关键词，之后再回到列表顺序。
- **达标前的兜底下限**：进入步骤 5 之前，每个同权重方向至少完整跑完 2 个关键词；若主方向先达标导致次要方向未跑，须补跑至少 1 个次要方向关键词并完成其 APPROVE 投递后再生成汇报。
- **薪资口径（v5.8 修订，以此为唯一真源）**：以 `min_salary_k` 为准，按解析区间**上限（max_basis）**判定——上限 ≥ `min_salary_k` 即通过，下限低但上限达标属"可谈"，不得一刀切拒绝；仅当区间上限 < `min_salary_k `才拒。真值定义写在 `scripts/rules.json` 的 `salary.policy = max_basis`，代码、提示词、本文档三处必须一致，由 `tools/check_consistency.py` 强制校验。`min_salary_k = 0` 表示不限；面议等无法解析区间的按"薪资待定"交语义层，不下结论；兼职/日结/时薪走上面第 2 条三项门槛。
  - 历史坑：v5.7 之前本文档的旧表述只看区间底部、把达标区间一律否掉，与代码 `max_basis`、与本手册 APPROVE 条件（上限 ≥ 门槛）三者互相矛盾，是被买家质疑"判定时好时坏"的直接原因之一。v5.8 已统一为 max_basis 并由检查脚本守住。
- **方向语义判定**：以业务/运营/策划/内容/流程提效为主体的岗位 → APPROVE；若 `avoid` 或 `black_title` 已排除研发类，则岗位本质为写代码/做系统/算法/前后端/全栈/测试/运维/大模型开发 → REJECT。
- **策划岗行业反约束（26.12.04）**：标题含「策划」但同时命中游戏/系统策划/数值/关卡/战斗/玩法/文案策划/建筑/室内设计/景观/规划/家装/工装/空间设计/UI/交互/原画/剧情/引擎 等词 → 规则层直接 REJECT（这类是游戏与设计口，不是业务运营策划，12.04 真投已误投过「系统策划」）；若同时命中住宿文旅信号（酒店/民宿/文旅/景区/度假等）则降 REVIEW 交语义层，避免误杀文旅、酒店活动策划。

---

## 六、重要约束（红线）

1. **URL 红线**：`/web/geek/recommend` 是已投递历史页，禁止作岗位来源；唯一正确的职位搜索页是 `https://www.zhipin.com/web/geek/job`，导航后必须 snapshot 确认标题含目标城市名。
2. 绝不 navigate 到 job_detail URL（在原页面点卡读 JD）。
3. 绝不点击「继续沟通」（投递后点「留在此页」）。
4. 投递后必须验证实际结果。
5. **两级上限与遮罩**：BOSS 沟通上限分两级——**120 次提示（仍可继续投）**与 **150 次硬顶（不可再投）**。
   - 120 次触发 comm_limit **不是封顶**：脚本会先关掉叠加弹窗、清障后**自动复投一次**，复投成功即正常计入；只有 150 次触发 fatal_limit 才终止并 finish。**严禁把 120 当硬顶提前停，也严禁手动改判断逻辑或手动补投。**
   - 上限提示会叠加 2~6 层遮罩，挡住卡片点击时表现为「点了没反应」，历史上被误记为大量失败。脚本已含投递前 preflight 清障。
   - **连续 3 条 comm_limit（清障 + 复投均无效）= 页面被遮挡或平台真封顶**，脚本自动停批。此时必须停下向用户说明「疑似遮罩残留或已达上限」，由用户确认页面状态后再 `--step init` 续投；**禁止自行刷新、禁止绕过脚本硬投**。
   - **画像不适配弹窗（`profile_mismatch`，26.11.27-a 起）**：点「立即沟通」后平台可能弹出 `div.chat-block-dialog`——标题「工作经历不匹配」，正文「您的工作经历与该岗位要求不匹配，得到回复的概率较低，建议您选择其他职位沟通」，可见按钮只有「个人中心」链接，**没有确认/继续按钮**。判定与处置固定为：

**fatal 判定有条件重试（26.12.22-a 起）**：每日上限（`fatal_limit`）、登录失效（`login_expired`）、风控（`risk_control`）三类判定在首次未命中时不再直接放弃，但**只在疑似场景**下重探：当次投递结果大概率 `unknown`、或复采后结果仍然不明、或探针抓到可见 dialog 节点、或正文含上限类关键词（「上限」「明天再来」「操作频繁」「人机验证」「请重新登录」等）、或画像弹窗在场。单次等待 1.5 秒、最多再重探 2 次、累计等待不超过 3 秒；任一状态命中立即返回（detail 标注「第 N 次重探命中」），页面变干净则提前收手。页面干净、无弹窗、无关键词、无调用方线索的正常投递路径**不增加任何等待**，投递节奏与 26.12.21-d 一致。重探只重复同一套判定，不新增停机原因码。
     - 引擎在每个 fatal 判定点先探该弹窗（选择器探测 + 正文兜底），命中即**先关闭再返回** `profile_mismatch`；关闭只点关闭图标 / 「知道了」类关闭语义，**绝不点「继续沟通」「仍要沟通」**，不得替用户向已被拒岗位硬发消息；
     - 该状态**归 skip 类**：台账记终止态、跨会话不再重投；**不计入 `consecutive_unknown`**，不触发连续 3 次熔断（此前误落 `unknown` 导致熔断并提示"疑似每日上限"，属误诊）；
     - 每次投递前 preflight 先清一次该弹窗残留，防止遮罩挡住卡片点击（表现为「点了没反应」）；连续 5 条命中提示调整关键词或画像；
     - 因弹窗在场而同时出现的「今日已与 N 位 BOSS 沟通过」字样不得判成 `comm_limit`（否则会白跑清障复投），画像弹窗判定优先于两级上限解析；风控字样仍优先于画像弹窗。
6. **运行期禁动页**：见核心原则第 5 条。
7. 所有浏览器操作必须走 Kimi WebBridge，不可 CDP 直连。
8. **强制 finish**：无论以何种方式终止，都必须执行 `--step finish` 生成投递汇总.html；该命令会在文件落盘后自动用默认浏览器打开汇总页（26.12.22-a 起；逐条 `decide` 不打开，只有一轮结束时打开一次、同一轮不重复弹；`BOSS_NO_AUTO_OPEN=1` 可关），不要因为弹窗而省略这一步。用户口头指定的本轮份数投满时同样立即执行本步收尾，不要继续 `--step read` 下一条——口头份数不进代码判定，代码只认画像目标与临时配额，不收尾就不会生成汇总页、本轮也没有收尾记录。
9. **激活与知识来源**：激活只认 `entitlement.py --activate`；选择器与点击 JS 只能来自 `plan.json`；授权门禁只在 `--step init` 判一次，运行期不得弹激活提示、不得中断循环。
10. **风控字样红线（P0）**：任何页面出现「访问受限 / 异常行为 / 验证码 / 人机验证 / 请完成安全验证」等字样，或跳转到验证页，脚本**立即停机**并写入 `stop_reason=risk_control`。
    - 停机后 `--step decide/read/next-batch/evolve/navigate-search` 一律以**退出码 2** 拒绝执行，**禁止任何形式的自动重试、清障复投、刷新、换关键词绕过**。
    - 只能由人工到浏览器确认账号状态、完成验证后执行 `--step init --ack-risk` 清除标记再续投。
    - `jd_reader.py` 命中风控时以**退出码 3** 终止并在 stderr/stdout 打印处置指引，同样视为停机信号。
    - 停机原因码全集：`risk_control` / `auth_fail` / `daily_limit` / `comm_limit` / `selector_broken` / `consecutive_unknown` / `target_reached`，落库字段为 `stop_reason` / `stop_label` / `stop_detail` / `stop_manual` / `stop_at`，`--step status` 与汇总页均会展示。

---

## 七、故障处理

| 现象 | 处理 |
|---|---|
| WebBridge 不可达 | `use_skill("kimi-webbridge")` 启动 daemon 后重试 |
| `--step read` 失败 | 立即停止并告知用户；不得刷新或切页重试；经确认后 `--step init` |
| 连续 3 条 comm_limit | 按红线第 5 条处理，停下等用户确认 |
| 页面出现风控字样（访问受限/异常行为/验证码/人机验证） | 已自动停机并落 `stop_reason=risk_control`；**禁止重试/清障/刷新**，等人工完成验证后 `--step init --ack-risk` |
| `--step decide` 返回退出码 2 并提示「流水线处于停机状态」 | 说明存在停机标记，先看 `--step status` 的原因码与建议，按提示人工处置后再 `--ack-risk` |
| `jd_reader.py` 退出码 3 | 页面已被风控拦截，不得继续读 JD 或投递，按 `risk_control` 流程处置 |
| 门禁未放行 | 按 init 打印的提示激活；不得绕过 |
| 账户不匹配（env_check 报警） | 提示用户确认 Chrome 登录账号与 `user_profile.json` 一致 |
| 状态文件 0 字节 / 报 `JSONDecodeError` | 旧版本非原子写留下的残骸；把该状态文件移出目录后重跑对应步骤。当前版本已改原子写，中断不会再损坏 |
| 长任务输出被截断后进程消失 | 禁止用 `\| Select-Object -First` / `\| head -n` 截断长任务输出（会终止 python）；改为重定向到文件再读尾部 |
| `--index N` 点开的岗位与队列第 N 条不符 | 说明队列与页面不同序：重跑 `--step next-batch` 重建窗口（以 DOM 实卡数为准），并检查 `page_window.json` 的 `total_cards` 是否等于页面卡片数 |
