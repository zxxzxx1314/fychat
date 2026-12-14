# 飞讯 fychat v8 — 项目卡

> **证据面声明**：本页只呈现架构、安全模型摘要、形式化验证结果与责任边界，**不含任何源码或密钥材料**。源码、Pad 材料、参数配置保留在私有仓库，按文末「受控审查入口」提供。
>
> 本页的作用是把「我主张」变成「我做过」。可核验性来自**已经存在的记录**，不来自代码可见性。

## 30 秒版

- **是什么**：Android 双轨加密通信——对端有 Pad 走信息论安全（OTP + WC-MAC），无 Pad 走抗量子计算安全（AES-GCM + 双签双封装）。Pad 耗尽锁死，绝不静默降级。
- **已验证**：TLA+ 完整穷举 217 万状态（4 不变量全开）+ 反例守护 7911 状态捕获违反；142 项测试全绿；native 100 万次 fuzz 零崩溃；Kotlin↔C 黄金向量逐字节一致。
- **已知缺口（自列）**：WAL 未接线（TLA+ 证的是设计非实现）；构建不可复现；debug 签名；无生产运行数据。全部见 §6。
- **怎么看证**：EV-01～EV-10，其中 6 项内容已内联本页、随仓库发布即可核验；其余按 §7 受控提供。

## 1. 定位与密码学立场

双轨制端到端加密通信：同一会话内，按对端是否具备一次性密码本（OTP），消息走 **轨道 A（计算安全 / 抗量子）** 或 **轨道 B（信息论安全）**。Pad 耗尽时锁死会话，**绝不静默降级**。

**Kerckhoffs 声明**：轨道 B 的安全性不依赖算法或实现保密。Pad 是运行时物理材料，不存在于 APK 中；帧格式公开也无法解出密文。逆向与抓包对本系统不构成机密性威胁——这是设计结果，不是侥幸。闭源的目的不是提供密码学安全性，而是分发控制与许可管理。

## 2. 架构

```mermaid
flowchart TB
    subgraph APP[":app — Android 适配"]
        UI[Compose UI]
        STORE[Room / Keystore / Vault]
        NET[MQTT / 蓝牙 / WiFi Direct]
    end
    subgraph CORE[":core-impl — 语义与协议"]
        RS[RoomSession]
        PIPE[FramePipeline / SeqWindow]
        HY[混合密码学 / 棘轮]
    end
    subgraph OTP[":otp — 轨道 B（纯 JVM）"]
        PS[PadStore + WAL]
        WC[Wegman-Carter / Gf128]
        EP[EntropyPool / Toeplitz]
    end
    subgraph NATIVE[":native — C / JNI"]
        WIRE[线格式 FyProto v8]
        CRY[SHA256 / HKDF / RASP / Toeplitz]
    end
    API[":core-api — 领域模型与帧契约"]

    APP --> CORE
    CORE --> OTP
    CORE --> NATIVE
    APP --> API
    CORE --> API
    NATIVE --> API
    ARCH[":architecture — Konsist 依赖守护"] -.违反即测试红.-> CORE

    RS -->|Pad 有余量| HY
    RS -->|Pad 已装载| PS
    HY --> WIRE
    PS --> WC
```

**轨道选择**：出站检查对端 OtpSession 状态 → 有 Pad 走 B（明文 ⊕ Pad + WC 标签），无 Pad 走 A（AES-256-GCM，Ed25519+ML-DSA-65 双签、X25519+ML-KEM-768 双封装）。两轨共用 V8 定向帧外壳，外层负责身份/路由/seq/重放，内层载荷是 A 密文或 B OTP wire。

## 3. 模块表

| 模块 | 职责 | 关键证据入口 | 依赖 |
|---|---|---|---|
| `:core-api` | 领域模型、接口、帧契约（FrameV7/V8）、策略值对象 | 无 Android / 无 BC / 无 JNI | 无 |
| `:core-impl` | 混合密码学、V7/V8 封解器、棘轮、`RoomSession`、`SeqWindow` | 单测 76 项 | `:core-api`、`:otp` |
| `:otp` | 轨道 B 全部逻辑：PadStore+WAL、Wegman-Carter、EntropyPool/Toeplitz、耗尽锁、Shamir 分片 | 单测 54 项 + TLA+ 模型 | 无 Android |
| `:native` | `libfycore.so`（C）：线格式、SHA256/HKDF、RASP、JNI 防御层 | Fuzz 100 万次零崩溃 | `:core-api` |
| `:app` | Room 数据库、Keystore、Compose UI、MQTT/蓝牙/WiFi Direct | 单测 8 项 | 以上全部 |
| `:architecture` | Konsist 依赖方向守护 | 架构测试 4 项 | 全局 |

依赖方向由 Konsist 测试守护，违反即测试红、阻断合并。

## 4. 安全模型摘要

- **轨道 A**：ANYSET 原则——经典栈与后量子栈只要有一套未被攻破即安全。指纹覆盖全部公钥拼接，任一变更即变指纹（TOFU 防静默替换）。可选国密套件（SM2+ML-DSA、双层 SM4-GCM+HMAC-SM3）。
- **轨道 B**：收发 Pad 双向独立游标，Wegman-Carter 用 GF(2^128) 通用哈希认证。不依赖任何计算假设。安全前提是 **Pad 不泄露、不重用、索引不回滚**——这三条正是形式化验证的对象。
- **失败语义**：单条伪造/损坏 OTP 帧导致标签校验失败 → 熔断整条 Pad（fail-closed），锁状态 fsync 落盘、跨重启存活，唯一解锁点是线下物理接触引导或 MAC 校验通过的补货帧。
  - 口径澄清：锁状态（`otp_lock/otp_exhausted_<指纹>.state`）与 Pad WAL（`PadJournal`）是**两条独立持久化路径**。锁状态已落盘；WAL 未接线（见 §6 实现缺口项）。§5 的 TLA+ 模型证明的是**目标设计**，不是当前实现。
- **完整声明**：见证据锚点 **EV-01**（`SECURITY.md`，v7 标题为历史遗留，内容已覆盖 v8 双轨）。

## 5. 形式化验证：已存在的锚点

### 5.1 TLA+ 模型检查（轨道 B 游标/WAL 状态机）

- 模型：`OtpCursorWal.tla` + `OtpCursorWal.cfg`
- 不变量（四条全开，未削弱）：`No_Pad_Reuse`、`No_Encrypt_When_Locked`、`Reserved_Disjoint_Consumed`，第四条为 `No_Overlap_In_Wal`（早期 cfg）或 `No_Encrypt_Without_Wal`（后期 cfg），**以最终 `OtpCursorWal.cfg` 为准**；详见 EV-06。`DirectionSeparated` 等非 cfg 名称不作为不变量声明。
- 数据域：`PadLen=2 / MaxMsg=1 / MaxGen=2 / DirSet={A,B}`——缩小的只是纯字节数，代次、方向、四条不变量、无限 WAL 语义均未削减
- **完整穷举结果**（非有界近似）：

  ```
  2179281 states generated, 536432 distinct states found, 0 states left on queue.
  ```

- **反例守护**（证明断言非空跑）：注入「允许同一 (g,i) 二次加密」变体 `OtpCursorWal_NoReuseBug.tla` 后——

  ```
  Error: Invariant No_Pad_Reuse is violated.
  7911 states generated, 3495 distinct states found, 2229 states left on queue.
  ```

- **模型诚信记录**：曾用 `MaxWal` 截断、删不变量、降 `MaxGen` 来让 TLC 通过，已全部回滚；规则写入 `AGENTS.md`（禁止为过 TLC 改模型）。这是机器可复现、可对抗、不留解释空间的审查——审查者是模型检查器，不是人。

### 5.2 其他验证

| 类型 | 结果 | 锚点 |
|---|---|---|
| 单元测试 | 142 项全绿（otp 54 + core-impl 76 + app 8 + architecture 4） | EV-02 |
| Fuzz | native 解析层 100 万次 libFuzzer + ASan + UBSan 零崩溃；Kotlin 层 40 万次畸形帧零未捕获异常 | EV-03 |
| 测试向量 | `test-vectors/crypto.json` 单一事实来源，V8 golden Kotlin↔C 逐字节一致 | EV-04 |
| CI 门禁 | `build.yml` 日常快速；`security-deep.yml` 变更集触发重武器（TLA+/Fuzz） | EV-05 |

### 5.3 证据锚点表（可核验编号）

| 编号 | 证据 | 内容 | 形态 | 本页内联 | 公开状态 |
|---|---|---|---|---|---|
| EV-01 | 安全模型与负面清单 | `SECURITY.md`（193 行），含物理设备沦陷不承诺、fail-closed 取舍 | 文档，无源码 | §4 摘要 + §6 边界 | 🟡 待发布 |
| EV-02 | 测试报告 | 142 项全绿明细与分组 | CI 日志 | §5.2 结果行 | 🟡 待发布 |
| EV-03 | Fuzz 结果 | 100 万次零崩溃、40 万次零异常、734 个语料 | 日志 + corpus | §5.2 结果行 | 🔴 受控 |
| EV-04 | 黄金向量 | SHA256/HMAC/HKDF/V8 golden，Kotlin↔C 字节一致 | JSON + 校验脚本 | §5.2 结果行 | 🟡 待发布 |
| EV-05 | CI 配置 | 两阶段门禁工作流 | YAML | §5.2 结果行 | 🟡 待发布 |
| EV-06 | TLA+ 正例 | TLC 完整穷举输出（见 5.1） | 日志 | §5.1 完整输出行 | 🟢 已内联 |
| EV-07 | TLA+ 反例 | 变异体 7911 状态捕获违反（见 5.1） | 模型 + 日志 | §5.1 完整输出行 | 🟢 输出已内联 / 🔴 模型受控 |
| EV-08 | 审计资料包 | `docs/security-ops/05-audit-package.md`，审计范围与主动披露清单 | 文档，无源码 | §6 边界来源 | 🟡 待发布 |
| EV-09 | 建模诚信红线 | `AGENTS.md`：禁止吞异常、禁止为过 TLC 改模型、禁止 WAL 截断 | 文档 | §5.1 诚信记录 | 🟡 待发布 |
| EV-10 | 复现配方 | `formal/REPRODUCE.md`：第三方自环境重跑 TLC/Fuzz/测试/构建比对 | 文档 | §7 入口 | 🔴 受控 |

> **图例**：🟢 已内联＝本页即可读到，无需任何额外访问；🟡 待发布＝不含源码、可随本页一并推入公开仓库，但**尚未发布**；🔴 受控＝按 §7 申请后提供。
>
> 第 11 项要的「可核验的链接或编号」由上表提供。**「内容已内联」不等于「文件已公开」**——评审现在能核验的是输出行与摘要，完整文件的公开状态见下表。

### 5.4 公开仓库发布清单（发布前置条件）

> 本页定位是「准备推入公开仓库」。下列 6 项**不含源码**，须随本页一并发布，否则上表 🟡 项是空头支票。发布后把 EV 状态列从 🟡 改为 🟢 并补上文件路径。

| 待发布文件 | 对应锚点 | 脱敏检查 |
|---|---|---|
| `SECURITY.md` | EV-01 | 已读：仅安全模型与边界，无密钥/源码 |
| `test-vectors/crypto.json` + `tools/check_vectors.py` | EV-04 | golden 哈希与校验脚本，可公开 |
| `.github/workflows/build.yml` + `security-deep.yml` | EV-05 | CI 配置，可公开 |
| `SECURITY.md` §5.1 的 TLC 输出行 | EV-06 | 已在 §5.1 内联，发布即固化 |
| `AGENTS.md` 诚信红线段落 | EV-09 | 可单独摘录发布，无需全文 |
| `docs/security-ops/05-audit-package.md` | EV-08 | 已读：审计输入清单，主动披露，无源码 |

> EV-07 的**反例模型**、EV-03 的 **fuzz corpus**、EV-10 的**复现配方**保持受控——它们能显著加速定向攻击，公开收益低于风险。输出行已内联，不影响可核验性。

## 6. 已知边界（明确写出，不藏）

这一节是「知道边界在哪」的正面证据——主动披露比表面全绿更可信。

按**性质分组**排列——目的是让评审一眼分清：哪些是不可避免的（前两组），哪些是承认的短债（后四组）。

**A. 模型固有 / 明确不承诺**（不可避免，不是缺陷）

| 边界 | 处置 |
|---|---|
| 物理设备沦陷（Root / 内核级内存提取 / OS 后门） | 不承诺任何保护；信息论机密性前提是端点可信 |
| 流量分析 | 节奏混淆只抬高成本，不隐藏元数据 |
| 一身份一设备；房间密钥不随成员轮换 | 泄露者在线期间实时消息可持续解出 |

**B. 设计取舍**（刻意为之，已写入负面清单）

| 边界 | 处置 |
|---|---|
| 单条伪造 OTP 帧熔断整条 Pad | fail-closed，宁可 DoS 不冒 Pad 被替换风险；需线下重新配对 |
| 对称棘轮无被攻破后自愈 | DoubleRatchet/HybridRatchet 为未接入的预留代码 |

**C. 实现缺口**（设计已证、实现未接线——MIM 首要检验对象）

| 边界 | 处置 |
|---|---|
| `PadJournal.append()` 生产代码无调用点 | WAL 实际未落盘，崩溃恢复依赖保险柜快照；TLA+ 证明的是目标设计，非当前实现 |

**D. 交付缺口**

| 边界 | 处置 |
|---|---|
| 构建不可复现（两次 clean 构建 SHA256 不同，差异始于 dex） | 见 `06-reproducible-build-report.md` |
| 当前 APK 为 debug 签名 | 正式密钥与托管 runbook 未落地 |

**E. 运维缺口**

| 边界 | 处置 |
|---|---|
| 身份密钥无自动轮换 | 换机 + TOFU 告警人工处理 |
| 无生产运行数据 | 吊销演练/事故复盘只有模板 |

**F. 文档债务**

| 边界 | 处置 |
|---|---|
| `SECURITY.md` / `ARCHITECTURE.md` 标题仍为 v7 | 内容已覆盖 v8 双轨，标题待统一 |

> **给评审的读法**：A/B 组是「知道什么做不到」，C～F 组是「知道什么还没做完」。真正需要外部独立检验的是 **C 组**——这也是第 13 项研究动机的落点。

## 7. 受控审查入口

| 方式 | 提供内容 | 是否需 NDA |
|---|---|---|
| 形式化模型评审 | TLA+ 模型、cfg、反例变体、TLC 输出 | 否（输出可公开） |
| 黄金向量复验 | `crypto.json` + `check_vectors.py` + 公开哈希 | 否 |
| 第三方独立复现 | 按 EV-10 配方在审查方环境重跑 | 否 |
| NDA 代码审查 | 私有仓库只读访问 + 上述全部锚点 | 是 |
| 受控红队 | 测试 APK + 部署说明 + 已知边界清单 | 是 |

> 本页不预填任何审计结论。**预填即伪造。** 第三方结论必须由独立机构出具并公开（模板见 EV-08 第 3 节）。
