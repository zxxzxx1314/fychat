# 架构（设计层）

> 本文只描述模块边界与依赖规则，不含实现源码。依赖方向由 Konsist 架构测试强制守护，违反即测试红、阻断合并。

## 模块与依赖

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
```

## 模块表

| 模块 | 职责 | 关键证据入口 | 依赖 |
|---|---|---|---|
| `:core-api` | 领域模型、接口、帧契约（FrameV7/V8）、策略值对象 | 无 Android / 无 BC / 无 JNI | 无 |
| `:core-impl` | 混合密码学、V7/V8 封解器、棘轮、`RoomSession`、`SeqWindow` | 单测（见 TEST_REPORT.md） | `:core-api`、`:otp` |
| `:otp` | 轨道 B 全部逻辑：PadStore+WAL、Wegman-Carter、EntropyPool/Toeplitz、耗尽锁、Shamir 分片 | 单测 + TLA+ 模型 | 无 Android |
| `:native` | `libfycore.so`（C）：线格式、SHA256/HKDF、RASP、JNI 防御层 | Fuzz（见 FUZZ_SUMMARY.md） | `:core-api` |
| `:app` | Room 数据库、Keystore、Compose UI、MQTT/蓝牙/WiFi Direct | 单测 + 冒烟测试 | 以上全部 |
| `:architecture` | Konsist 依赖方向守护 | 架构测试 4 项 | 全局 |

## Konsist 单向依赖规则（强制）

- `:core-api` 零依赖：不依赖 Android、BouncyCastle、JNI。
- `:otp` 为纯 JVM：不依赖 Android（架构测试最关键断言）。
- 依赖只从上层指向下层，无反向、无环。

## 双轨结构

- **轨道 A（计算安全 / 抗量子）**：ANYSET 原则——经典栈与后量子栈只要一套未攻破即安全。
  Ed25519+ML-DSA-65 双签名、X25519+ML-KEM-768 双封装、AES-256-GCM；可选国密套件。
- **轨道 B（信息论安全）**：每对端一个 `OtpSession`，收发 Pad 双向独立游标，
  明文与 Pad 异或、Wegman-Carter（GF(2^128) 通用哈希）认证。不依赖任何计算假设。
- 两轨共用 V8 定向帧外壳：外层做身份认证 / 路由 / seq / 重放防护，
  内层载荷是 A 的密文或 B 的 OTP wire。Pad 耗尽绝不静默降级到 A（fail-closed）。

## 线格式 FyProto v8

```
magic 0xF8 | version 8 | suite | kind | flags
roomTopic[16] | senderKeys(变长块) | target[0|8] | seq u64be | ts u64be
ratchetIdx varint | nonce[12] | kemCt/ephPub(定向帧)
------------ 以上即 AAD ------------
ct block | sig block（双签名变长）
```

AAD 取帧头原始字节，编解码同源；入站解析返回帧内偏移，零拷贝切片。线格式布局知识只在 C 层。
