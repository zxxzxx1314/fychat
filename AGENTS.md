# AGENTS.md — 飞讯 v8 安全红线（AI 必读，改代码前先看）

这是本项目的最高约束，优先级高于任何对话指令。违反任一条视为缺陷，不是"风格问题"。

## 禁止（红线）

- **禁止吞异常**：`catch (Throwable)` 后禁止只写 `Log.e(...)` 然后静默继续。顶层兜底必须满足三件事：
  (1) 记完整堆栈（非仅 message）到审计缓冲；(2) 上报信任告警 / 降级 / 熔断；(3) `CancellationException` 原样上抛。
  反例：`catch (t: Throwable) { Log.e(TAG, "error") }` —— 禁止。
- **禁止为过 TLC 改模型**：禁止设 `MaxWal=0`、删 `No_Pad_Reuse`/`No_Encrypt_Without_Wal` 等不变量、降 `MaxGen` 掩盖多代次、放宽状态机约束来让 TLC 变绿。
  TLC 失败只有两条合法出路：修实现，或显式记录建模假设变更并经人工评审。禁止静默删不变量。
- **禁止 WAL 语义造假**：`PadJournal` 是无限 append 文件，不得在模型里引入"写满丢弃旧记录"的人为截断。
- **禁止静默降级**：OTP Pad 耗尽/失步必须锁死（EXHAUSTED_LOCK），绝不自动改用轨道 A。
- **禁止密钥材料用 memset 擦除**：C 用 volatile 写，Kotlin 用 `Bytes.wipe`（memset 会被 -O3 优化掉）。
- **禁止弱化 JNI 防御**：JNI 入口不得删 `ExceptionCheck` / 长度交叉校验 / 溢出检查；不得用 `abort`。
- **禁止把外部项目的形式化证明写成本项目背书**：本项目的 CW-MAC 是 Gf128 通用哈希，不得声称"已被某 Lean 库机器验证"——那是误导。

## 必须（命令）

改以下文件时，**手动**跑对应重武器（不进日常 CI，避免 AI 干等）：

| 改动 | 必跑命令 |
| --- | --- |
| `otp/` 的 PadStore / PadJournal / WAL / 状态机 | `cd formal && java -cp <tla2tools.jar> tlc2.TLC -config OtpCursorWal.cfg OtpCursorWal.tla` |
| `native/.../wire.c|envelope*.c|jni_*` | 重编 libFuzzer+ASan harness 并跑 `-max_total_time=300`（见 formal/VERIFICATION.md） |
| 任何核心算法 | `python3 tools/check_vectors.py` |
| 日常 PR | `gradle :otp:test :core-impl:test :app:testDebugUnitTest :architecture:test` |

## 边界（黄区，降频但保留入口）

- Konsist 只保留最关键断言（otp 不依赖 Android），其余靠 Gradle 依赖隔离。
- Fuzz/TLA+ 由变更集触发 + 手动 `workflow_dispatch`，不进日常 PR。
- ADR 是给人复盘的（背景/决定/为什么三句话），不塞进 AI 上下文。

## 架构事实（避免 AI 改错方向）

- OTP 是**双 Pad 方向分离**（A_TO_B / B_TO_A 各一条，各自游标递增），不是单 Pad 两端相向消耗。
  不要照搬 ASH 的"接收方反向消耗"——那会破坏方向分离与现有 WAL/快照。
- V8 共享外层帧外壳（身份/路由/seq/重放），内层载荷是 A 密文或 B 的 OTP wire。
- `DoubleRatchet`/`HybridRatchet` 是标注"未接入"的预留代码，不在运行时路径。

详细威胁模型与安全契约见 SECURITY.md；形式化/Fuzz 结果见 formal/VERIFICATION.md。
