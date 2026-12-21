# 外部审计资料包（供独立机构使用）

本文件是**给外部审计机构的输入清单**，不是审计结论。审计结论必须由独立机构出具并公开。

## 1. 审计范围建议

| 层次 | 关键文件 | 审计重点 |
|---|---|---|
| 信息论内核 | `otp/PadStore.kt`、`PadJournal.kt`、`OtpCipher.kt`、`WegmanCarter.kt`、`Gf128.kt`、`EntropyPool.kt`、`Toeplitz.kt` | Pad 不重用、WAL 崩溃一致性、MAC 通用哈希安全性、提取器熵预算 |
| 会话/协议 | `core-impl/.../RoomSession.kt`、`FramePipeline.kt`、`SeqWindow.kt`、`RekeyManager.kt`、`ratchet/HybridRatchet.kt` | 双轨切换、重放防护、seq 原子性、密钥派生 |
| JNI/C | `native/.../wire.c`、`envelope.c`、`envelope_v8.c`、`jni/*.c` | 边界检查、整数溢出、异常态 JNI 调用、内存擦除 |
| 持久化/TEE | `app/.../EncryptedPadVault.kt`、`IdentityRepository.kt`、`V8IdentityStore.kt` | Keystore 使用、密钥不可导出、保险柜格式 |
| RASP | `app/.../GraduatedRasp.kt`、`otp/.../RaspGuard.kt` | 分级触发、Fail-Closed、自毁覆盖 |
| 形式化 | `formal/OtpCursorWal.tla/.cfg`、`OtpCursorWal_NoReuseBug.tla` | 模型是否忠实于实现、不变量是否被削弱 |
| 构建/交付 | `app/build.gradle.kts`、`.github/workflows/*.yml`、`tools/check_vectors.py` | 签名方案、CI 门禁、测试向量 |

## 2. 已知待审计方重点核查的问题（主动披露）

1. **`PadJournal.append()` 在生产代码无调用点**：WAL 实际未落盘，崩溃恢复依赖保险柜快照。
   TLA+ 证明的是"WAL 正常写入"的目标设计——这是实现与设计的不一致，见 `docs/FORMAL_VERIFICATION.md` §6 建模诚信记录。
2. **构建不可复现**：两次 clean 构建 SHA256 不同，差异始于 dex，结论与复现方法见 `docs/REPRODUCIBLE_BUILD.md`；精确比对日志受控。
3. **当前 APK 用 debug 签名密钥**：正式密钥与托管 runbook 未落地（受控资料，不在本仓库）。
4. **身份密钥无自动轮换**：靠换机 + TOFU 告警人工处理（受控资料，不在本仓库）。
5. **无生产运行数据**：吊销演练/事故复盘只有模板（受控资料，不在本仓库）。

主动披露这些比藏起来更有价值：审计应验证我们的诚实标注，而非被表面"全绿"误导。

## 2.1 我不知道的事（未确认项）

> 这一节只列「我没有确认 / 当前交付物里无法验证」的事实，供审计方优先核实，不是免责声明。

1. **`formal/OtpCursorWal.tla` 是否真实存在？我没有确认。** 当前交付源码快照（FeiXunNative-v8 / 7.0.18）内**没有 `formal/` 目录**；`docs/FORMAL_VERIFICATION.md` 引用的 TLA+ 模型、2,170,000 状态重跑结果、`OtpCursorWal_NoReuseBug.tla` 反例变体，我未在当前快照中复跑或核对。审计方应视为**未验证声明**，先向源码提供方索取 `formal/` 完整目录与重跑日志。
2. **fuzz 语料来源与覆盖率**：`native/fuzz/corpus/` 原 734 条，本地 fuzz 后新增回流 365 条（共 1099 条）；我未逐条核查来源。覆盖率见 §2.2：解析入口行覆盖高，但编码/写路径未被 harness 覆盖。
3. **测试向量来源**：`test-vectors/crypto.json` 的 SHA256/HMAC/HKDF 为 RFC 标准向量（可独立核对），V8 协议黄金向量由本项目实现生成（自洽基准，不是第三方标准）。
4. **release APK 真机行为**：`FYV2/FYV3→FYV4` 保险柜迁移、设备 Keystore 绑定 tag、动态 JNI 注册、摄像头熵源、通知与跨设备 OTP 互通，仅做过 JVM 单测/静态构建检查，尚未在真机或模拟器回归。
5. **CI 绿灯的边界**：本地按 `.github/workflows/build.yml` 复跑全绿（native `-Werror` 自测、xcheck 36/36、vectors 5/5、单测与架构守卫、assembleDebug）只证明实现与自写断言一致；不证明安全假设正确，也不等于 GitHub Actions 曾实际运行（本地目录无 remote）。

## 2.2 本地 Fuzz 与覆盖率记录（2026-12-21）

### 初轮：只喂解析入口（1200s 长跑 + 120s 覆盖率）

- harness：`native/fuzz/fuzz_parse.c`（初轮只调 `fy8_parse` / `fy_env_parse` / `fy8_signed_region` / wire 读原语 / 写原语边界）。
- 20 分钟：**1201 秒 / 126,843,064 次执行 / 105,614 exec/s / exit=0 / 零崩溃 / 无 `crash-*` artifact**；新增 284 条语料。
- 120 秒覆盖率（29,172,478 次）：行 71.78%（262/365）、**分支 49.30%**、区域 58.69%、函数 78.57%；`wire.c` 行 98.37%，`envelope.c` 行 52.94%（`fy_env_parse` 行 100% 但分支 78.57%），`envelope_v8.c` 行 63.41%（`fy8_parse` 行 100% 但分支 93.18%）；encode/写路径 0%。
- 读法纠正：**「解析路径的行覆盖 100%，分支覆盖 78.57%。零崩溃排除了大部分常见路径的崩溃，但五分之一判断未进入验证」**——行覆盖是虚荣指标，不能写成「对解析路径有实质意义」就带过。且 126M 次执行仍停在 49.3% 分支覆盖，说明未换目标前已饱和，单纯加时间无益。

### 第二轮：补 encode→parse 往返目标（120s）

- 新增 `fuzz_roundtrip_v7` / `fuzz_roundtrip_v8`：同一输入构造合法头与 ct/sig，encode 成功后 parse 逐字段比对（kind/seq/ts/ratchet/header_len/定向标志/各变长块内容），并验证 `encode_header` 与完整帧 AAD 前缀逐字节相同；偶发小 cap 走边界拒绝路径。
- 120 秒：**12,062,803 次执行 / exit=0 / 零崩溃 / 无 artifact**；覆盖率：
  - 合计行 **99.45%**（363/365）、分支 **72.73%**（208/286）、区域 86.35%、函数 **100%**（28/28）；
  - `wire.c`：行 98.37% / 分支 74.39%；
  - `envelope.c`：行 **100%** / 分支 69.39%（`fy_env_parse` 行 100% / 分支 78.57%；`fy_env_encode` 行 100% / 分支 63.33%；`fy_env_encode_header` 行 100% / 分支 59.09%）；
  - `envelope_v8.c`：行 **100%** / 分支 74.53%（`fy8_parse` 行 100% / 分支 93.18%；`fy8_encode` 62.50%、`fy8_encode_header` 56.25%、`fy8_signed_region` 60% 分支）。
- 解读：encode 与 encode_header 写路径已被实际执行，函数覆盖 100%；但**分支覆盖 72.73%，解析入口仍有约 1/5 分支（`fy_env_parse` 78.57%）与写路径边界分支未走到**。「零崩溃」只覆盖已走到的分支，未走到的截断/空输入/边界判断仍是盲区。
- 语料回流：初轮 284 + 两次覆盖率运行新增（共 577 条）已复制回 `native/fuzz/corpus/`（734 → 1311 条）。
- 局限：仍不覆盖 Kotlin 状态机、OTP 窗口/重放、JNI 生命周期/异常穿越、真实设备内存行为；分支未满不能宣称协议层无 bug。

## 3. 可公开的审计结论模板（待机构填写）

> 【待外部机构填写并签署】
> 机构名称：____  审计人：____  日期：____
> 审计范围：____
> 方法：代码审查 / 形式化模型评审 / 渗透测试 / Fuzz 复跑
> 发现（按严重度）：____
> 结论：____
> 限制条件：____
> 本报告可公开：是/否

本仓库不预填结论——预填即伪造。

## 4. 第三方独立复现（等待外部执行）

配方见 `formal/REPRODUCE.md`（受控，不在本仓库）。需外部机构在自己环境完成：
- TLA+ 217 万状态重跑（预期 `0 states left on queue`）；
- Fuzz 300 秒零崩溃；
- 142 项测试全绿；
- 独立构建比对（当前不可复现，结论见 `docs/REPRODUCIBLE_BUILD.md`）。

## 5. 交付给审计方的物料清单

- 源码：`FeiXunNative-v8-源码.zip`（当前工作副本打包）
- 文档：`SECURITY.md`、`README.md`、`docs/adr/0001..0004`、`docs/ADVISORY-REVIEW.md`、
  `docs/DEFENSE-IN-DEPTH-REVIEW.md`、`docs/security-ops/*`
- 形式化与验证：`formal/`（TLA+ 模型、cfg、反例变体、VERIFICATION.md、REPRODUCE.md）
- Fuzz：`native/fuzz/fuzz_parse.c` + `native/fuzz/corpus/`（1311 个语料，2026-12-21 回流）
- SBOM：`docs/security-ops/sbom/bom.json` + `dependency-tree.txt`
- CI：`.github/workflows/build.yml`、`security-deep.yml`
