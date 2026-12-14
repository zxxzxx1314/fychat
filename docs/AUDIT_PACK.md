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
- Fuzz：`native/fuzz/fuzz_parse.c` + `native/fuzz/corpus/`（734 个语料）
- SBOM：`docs/security-ops/sbom/bom.json` + `dependency-tree.txt`
- CI：`.github/workflows/build.yml`、`security-deep.yml`
