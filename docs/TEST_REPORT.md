# 测试报告（EV-02）

## 1. 汇总口径（主动披露差异）

README 声明 **142 项全绿**（otp 54 + core-impl 76 + app 8 + architecture 4）。
对当前源码包做 `@Test` 注解静态统计，得到 **150 项**（otp 54 + core-impl 81 + app 11 + architecture 4）。

| 模块 | README 声明 | 源码 `@Test` 静态统计 | 差异 |
|---|---|---|---|
| `:otp` | 54 | 54 | 0 |
| `:core-impl` | 76 | 81 | +5 |
| `:app` | 8 | 11 | +3 |
| `:architecture` | 4 | 4 | 0 |
| **合计** | **142** | **150** | **+8** |

差异可能来自统计口径（`@Test` 计数 ≠ Gradle 实际执行数，含参数化 / 被忽略 / 抽象基类等情况）
或测试在 README 更新后新增。**本页不做有利于自己的猜测**：两个数字并列披露，
以 CI 实际运行报告为准。静态统计命令：

```bash
for m in otp core-impl app architecture; do
  find "$m" -path '*test*' -name '*.kt' | xargs grep -h '@Test' | wc -l
done
```

> 注：`@Test` 静态计数是上界指标，不等于 RUN 数；本表的作用是让"142"这个数字可被质疑与复核，而非掩盖差异。

## 2. 分模块测试类（静态统计口径）

- **`:otp`（54）**：Digest、EntropyPool、Gf128、Hardening、IntegrityLog、KeySplitter、
  OtpCipher、OtpFrame、OtpLockState、OtpPurityTest、OtpSession、PadJournal、PadStore、
  ProtocolV2Test、RaspGuard、SplitKnowledge、Toeplitz、WalCrashInjectionTest、WegmanCarter（19 个测试文件）

- **`:core-impl`（81）**：覆盖 Aead、Kdf、Signature、X25519、MlKem、MlDsa、Sm、Hybrid、
  IdentityKeysCodec、FrameV7/V8 编解码与封解、FrameSigning、FramePipeline、SeqWindow、
  InboundRateLimiter、Ratchet（Symmetric/Hybrid/Double）、RekeyManager、MultiDeviceManager、
  OfflineQueue、V8GoldenVectorTest、MalformedFrameFuzzTest 等（48 个测试文件）

- **`:app`（11）**：含 BootstrapFlowTest、ReleaseSmokeTest 等（测试源集文件）

- **`:architecture`（4）**：`ArchitectureTest.kt`（Konsist 依赖方向守护）

## 3. 门禁执行

| 场景 | 命令 | 触发 |
|---|---|---|
| 日常快速 | `gradle :otp:test :core-impl:test :app:testDebugUnitTest :architecture:test` | 每次 push / PR |
| 重武器 | TLA+ 穷举 + libFuzzer/ASan | 变更集触发 / 手动（见 `ci/pipeline.yaml`） |

完整逐条测试名与运行时长以 CI 日志为准（`EV-02` 完整报告待随公开仓库发布）。
