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
