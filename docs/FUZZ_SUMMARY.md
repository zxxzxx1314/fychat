# Fuzz 测试摘要（EV-03）

> 本文只公布统计结果。**corpus（734 个语料）不公开**——它们是免费的 fuzzer 种子，公开收益低于风险（EV-03 受控）。

| 层次 | 工具 / 消毒器 | 规模 | 结果 |
|---|---|---|---|
| native 解析层 | libFuzzer + ASan + UBSan | 100 万次 | 零崩溃 |
| Kotlin 协议层 | 畸形帧喂入 | 40 万次 | 零未捕获异常 |
| 语料库 | — | 734 个种子 | 受控，不公开 |

## 测试入口

native 解析入口 `fy_env_parse`（wire.c / envelope.c / envelope_v8.c），
以 `-max_total_time=300 -max_len=2048` 运行，任何 crash artifact 出现即阻断合并：

```bash
clang -g -O1 -fsanitize=fuzzer,address,undefined -fno-omit-frame-pointer \
  -I src/main/cpp/include \
  fuzz/fuzz_parse.c src/main/cpp/src/wire.c \
  src/main/cpp/src/envelope.c src/main/cpp/src/envelope_v8.c \
  -o fuzz/fuzz_parse
./fuzz/fuzz_parse -max_total_time=300 -max_len=2048 -artifact_prefix=fuzz/crash- fuzz/corpus
ls fuzz/crash-*   # 必须为空
```

完整 harness 源码与语料受控提供（见 README §7）。CI 在变更集触发时重跑（见 `ci/pipeline.yaml`）。

## 2026-12-21 本地复跑（新增）

| 项目 | 数值 |
|---|---|
| 运行 | libFuzzer + ASan + UBSan，`-max_total_time=1200 -max_len=2048` |
| 执行 | 1201 秒，126,843,064 次，105,614 exec/s |
| 结果 | 零崩溃，无 crash artifact |
| 语料 | 734 → 1099（回流 365 条非崩溃单元，本地受控） |
| 覆盖率 | 三文件合计行 71.78%；`fy_env_parse` 行 100%（63/63）、`fy8_parse` 行 100%（65/65）；`fy8_signed_region` 行 100%；encode/write 路径 0%（harness 未覆盖） |

说明：覆盖率使用 `-fsanitize=fuzzer,address -fprofile-instr-generate -fcoverage-mapping` + `llvm-cov report`，120 秒 / 29,172,478 次执行。覆盖率只证明解析路径被执行，不覆盖 Kotlin 状态机、OTP 逻辑与 JNI 生命周期。
