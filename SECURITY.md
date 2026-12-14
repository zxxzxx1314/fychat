# fychat v7 安全模型

## 防护目标

1. 被动网络监听：全部信封 AES-256-GCM，元数据只剩房间派生的话题名与发送者公钥。
2. 半诚实 broker：只见密文；每条帧 Ed25519 签名，broker 无法伪造。
3. 消息伪造：帧级签名覆盖 AAD + 长度前缀 + 密文，持房间密钥者也无法冒充他人。
4. 重放：按发送者公钥指纹维护严格单调 seq 窗口，跨重启持久化。
5. 身份替换：信任以公钥指纹为键，改名不重置；同昵称不同指纹显式告警。
6. 陌生身份静默注入：未核对身份的 TEXT / CONTROL / FILE_CHUNK 不落库、不渲染，
   进暂存区等用户处置，单发送者上限 64 条。
7. 口令泄露后的历史消息：对称棘轮保证旧消息密钥用后即擦。

## 前向保密的实际边界

链：M_i = HKDF(K_i, "ratchet-msg")，K_{i+1} = HKDF(K_i, "ratchet-next")。
初始链由 HKDF(roomSecret, "ratchet-init|min_fp|max_fp") 派生，
方向前缀 send|A>B / send|B>A 保证双向对称。

必须承认的代价：

- 新成员零历史：入房前的消息看不到。
- 离线消息永久丢失：没有预密钥队列，对端离线期间发出的帧在重连后棘轮序号已推进，
  解不开。
- 房间密钥泄露 = 在线期间实时消息持续泄露：房间密钥不随成员变化轮换，
  本版本没有任何 rekey 机制。泄露者离线期间的消息他解不开（棘轮已推进并擦除），
  但只要他在线就能解出从此刻起的全部实时消息，且这个能力不会自动关闭。
  前两条是主动取舍，这一条是模型固有缺口。

对称棘轮提供前向保密，但不提供被攻破后的自愈（那需要 DH ratchet）。
DoubleRatchet.kt 已实现，未接入。

## 不防护（明确声明）

- 社交层验证：TOFU 只是把风险显性化，挡不住用户不核对指纹就点放行。
- 端点被控：root、注入、物理接触后内存明文与私钥均可读；Keystore 只防离线提取。
- 流量分析：随机延迟与 presence 抖动只抬高成本。
- broker 的拒绝服务：可丢弃、延迟、篡改（后者会被签名与 AEAD 发现），不做可用性承诺。
- 多设备同身份：一个身份一台设备。
- 崩溃一致性：stop() 会落盘 seq 快照，进程被强杀时这段不执行，重启后接收窗口
  回退到上次落盘点，中间重放窗口重新打开。消息落盘与 seq 落盘非原子，
  业务层靠 message id 主键去重兜底。

## 明确不承诺（负面清单）

这一节是刻意的"责任边界声明"：明确写不出哪些承诺，能省去未来绝大多数
需求扯皮与事故归责。以下情形**不在保护范围内**：

- **设备丢失后的历史可读性**：依赖系统锁屏强度与 Keystore 硬件隔离，App 无法
  替用户承担弱口令责任。
- **抵抗有定向能力的对手**：供应链攻击、OS 级后门、签名密钥被窃。
- **Root 后内存提取**：防不住拥有 Root 权限的攻击者在纳秒级窗口做物理内存提取
  或寄存器快照。`volatile` 擦除（jni_wipe.c）是纯软件的最强手段，但无法对抗
  内核级 dump，也不保证跨 LTO 的极端优化。
- **OTP 轨道的极端恶意 DoS**：单条伪造/损坏的 OTP 帧会因为标签校验失败而
  熔断整条 Pad——这是 fail-closed 的既定取舍（宁可拒绝服务，也不冒 Pad 被
  窃取后替换的风险）。攻击者可借此让某个对端会话不可用，需线下重新配对。
- **流量分析**：不承诺抵抗。客户端的随机延迟、presence 抖动、覆盖流量只做
  **缓解/抬高成本**，无法隐藏通信的元数据（谁在何时上线、消息节奏）。
- **进程强杀时的 seq 原子性**：消息落盘与 seq 快照落盘非原子，重启后重放窗口
  可能重新打开，靠 message id 主键去重兜底（见上文"崩溃一致性"）。
- **物理设备沦陷**：一旦攻击者取得设备的物理控制或 root/内核权限，本系统**不承诺
  任何保护**——包括运行时内存提取、密钥转储、强制解锁。信息论机密性的前提是
  端点本身可信；端点沦陷后，任何纯软件方案都无法守住密钥。这与 ASH 等 OTP
  系统的职责边界一致：我们保护通信链路，不保护已沦陷的端点。

## v6 -> v7 差异

| 项 | v6 | v7 |
| --- | --- | --- |
| 线格式 | Kotlin 侧手工拼 AAD | AAD = 帧头原始字节，编解码同源 |
| 布局实现 | Kotlin + 原生两份并存 | 只在 C；Kotlin 参考实现仅 test 源集，无降级分支 |
| 签名范围 | 覆盖 ct | 覆盖 AAD + varint(ctLen) + ct |
| 入站零拷贝 | 无 | 解析返回偏移，按需切片 |
| 畸形帧 | 部分路径抛异常 | 全部返回 null / 负错误码，静默丢弃 |

## 轨道 B（OTP）耗尽锁 EXHAUSTED_LOCK 的安全契约

轨道 B 用一次性密码本提供信息论机密性。Pad 一旦耗尽，**绝不允许静默降级**到
轨道 A（计算安全）——否则用户以为仍在信息论保护下，实际已降级。为此：

- `OtpSession.checkExhausted()` 在发送 Pad 余量不足以容纳最小帧时，置位并
  **fsync 落盘** `OtpLockState`（魔数 + 状态字节，写入后 `channel.force(true)`）。
  此后 `send()` 永久返回 null。
- 锁状态落在 app 私有目录 `filesDir/otp_lock/otp_exhausted_<指纹>.state`，按对端
  指纹命名、与房间无关（OTP 是设备对设备关系）。文件名做十六进制白名单过滤，
  拒绝路径穿越。
- **跨重启存活**：`RoomSession.importOtpPads()` 从保险柜恢复 Pad 重建会话时，
  必须注入同一个 `OtpLockState`。即使保险柜里 Pad 尚有余额、磁盘锁仍是 EXHAUSTED，
  重建后的会话依然锁死，不会因"读到 Pad"就放行。
- **fail-safe**：锁文件不存在或损坏一律判为 EXHAUSTED（宁可锁死不放行）。
- **唯一合法解锁点**：线下物理接触引导 / 重新同步成功（`installOtp` 装入非空 Pad），
  或对方补货帧通过 MAC 校验且本方发送方向仍有余量。网络补货只追加接收 Pad，
  不解本方发送锁。

> 修复记录：曾存在 `installOtp()` / `importOtpPads()` 创建 `OtpSession` 时漏传
> `lockState` 的接线缺陷，导致 `isExhaustedLocked` 恒为 false、耗尽锁形同虚设。
> 现已由 `RoomSession.lockStateFor()` 统一注入并固化。

UI 层已消费该状态：`OtpScreen` 显示 EXHAUSTED_LOCK 持久化提示，`ChatScreen`
在锁定态禁用轨道 B 发送，`TrackStatus.EXHAUSTED_LOCKED` 驱动双轨灯。

## 第二轮深度排查修复（2026-12-11）

本轮对 OTP 状态机、持久化、棘轮、RASP、UI 状态流、JNI 边界做了系统审查，
修复以下问题并补充回归测试：

1. **【高危】保险柜恢复丢失接收游标**：`OtpSession.restorePads()` 原先只恢复
   `PadStore`，没有同步会话层的 `recvCursor` / 乱序缓存 / 间隙 / 补货去重集合。
   进程重启后从加密保险柜恢复 Pad 时，`recvCursor` 从 0 起，而首帧 `index` 是
   重启前的累计字节偏移：轻则帧落进 `pending[大 index]` 而交付循环从 0 取不到、
   永久卡在 Buffered；重则偏移超过重放窗口被误判"失步"直接熔断。
   现恢复后把 `recvCursor` 对齐到 `PadStore` 中接收方向的连续消费偏移，并清理
   进程重启后失效的内存态。回归测试 `RestoreCursorTest` 固化此场景。

2. **覆盖流量 seq 未持久化**：`RoomSession.sendCoverToPeer()` 递增了全局 `sendSeq`
   却漏调 `onSeqAdvanced()`。进程重启后 `sendSeq` 回退到旧快照，对端 `SeqWindow`
   会把回退区间的帧判为重放丢弃（偏执档每 30s 一帧，影响明显）。已补齐持久化。

3. **RASP 检查文案误报**：`checkRaspNow()` 原先只看布尔返回值（仅 SEVERE 为 true），
   LIGHT（USB 调试）/MEDIUM（注入特征）命中时轨道 B 已被禁用，UI 却显示
   "环境正常"。现按 `raspLevel` 分级如实反馈，避免用户在无保护下继续通信。

4. **SEVERE 自毁残留偏好**：`GraduatedRasp.destroyLocalData()` 原实现用
   `getDatabasePath("...").parentFile` 定位目录，三个名字都指向 databases，
   `shared_prefs` 实际未被清除。已改为基于 `filesDir.parentFile` 精确定位并删除
   databases / files / shared_prefs 三个子目录。

> 未改动项（如实标注）：标签失败即熔断整条 Pad 是 fail-closed 设计取舍（防 Pad
> 被窃取替换），单条伪造帧可造成拒绝服务——这是抗主动攻击的既定权衡，不在本轮
> 修改范围。DoubleRatchet / HybridRatchet 为未接入的预留代码，不影响运行时。

## 第三轮：把安全红线锁进工具链（2026-12-11）

本轮不再依赖"人或 AI 的自觉"，而是用 C 层防线 + Kotlin 兜底 + CI 门禁
把安全属性固化：

1. **【原子防线】`handleInbound` 最外层 `try/catch(Throwable)`**：此前任何
   decode/verify/decrypt 异常会冒泡到入站 collect 协程，导致该协程被取消、
   会话永久失聪（用户只看到"断线"）。现在：异常被吞掉、序号回滚、明文零化、
   写入 `FrameDecoderGuard` 有界环形缓冲；同窗口（10s）重复 ≥3 次升级为信任告警。
   `CancellationException` 原样上抛，不破坏结构化并发。该兜底在 release 包同样生效。
2. **JNI 全部防御性 C**：新增 `jni_defense.h` / `safe_math.h`。12 个 JNIEXPORT
   统一：入口 `ExceptionCheck` 早返回、`GetArrayLength` 重推长度并交叉校验、
   `size_t` 加法防溢出（消除超大数组导致小额 malloc + 堆溢出的隐患）、分配/越界
   安全返回绝不 abort。ThrowNew 仅用于有兜底的入站 OOM 路径，出站保持 null 契约
   以免在无兜底的发送协程制造新冒泡点。
3. **Fuzz 固化进 CI**：`.github/workflows/build.yml` 新增 `fuzz-smoke` job，
   PR 跑 30 秒、push/夜间跑 300 秒 libFuzzer+ASan+UBSan，任何 crash artifact
   直接阻断合并。本地已跑 100 万次零崩溃。
4. **架构守护**：新增 `:architecture` 模块 + Konsist 测试，otp 不得依赖 Android、
   core-api 不得依赖实现模块；已用反向注入验证测试非空跑。CI 的
   `architecture-guard` job 每次 PR 执行。
5. **测试向量单一事实来源**：`test-vectors/crypto.json` + `tools/check_vectors.py`，
   SHA256/HMAC/HKDF 用标准库独立验算、V8 golden 与 Kotlin 参考实现逐字符核对。
   CI 每次跑。校验脚本曾据实抓到手抄 hex 长度错误，证明其有效。
6. **故障注入**：`WalCrashInjectionTest` 用反射模拟 WAL 重放中途断电，
   验证 recovered 门禁拦截分配、已消费区间崩溃后不被二次预留（代码层 No_Pad_Reuse）。
7. **ADR 决策记录**：`docs/adr/` 下 4 篇（fail-closed、volatile 擦除、双轨制、
   WAL 门禁），记录"为什么"供未来的人与 AI Agent 参考。

## 第四轮：Root 防御纵深与本轮补齐（2026-12-12）

以源码为准核查"抗 Root 提取密钥"的防御建议（详见 `docs/DEFENSE-IN-DEPTH-REVIEW.md`）：

- **已具备**：TEE 硬件信任根（`EncryptedPadVault` 用不可导出 AES-256-GCM）、
  Shamir k-of-n 分片（`KeySplitter`）、RASP 分级自毁（`GraduatedRasp`）、用完即焚。
- **本轮补齐**：① `exportOtpPads()` / `persistPads()` 零化明文 Pad 快照，缩短 Root 可扫描的
  暴露窗口；② 封堵 RASP 禁用轨道 B 后的绕过——`resyncOtp` / `completeBootstrap` /
  `restorePads` 三处加门禁，环境不安全时拒绝装回 Pad，防止重启或进新房重新激活轨道 B。
- **评估后不采纳**（附理由见评估文档）：OLLVM 控制流平坦化（破坏可审计性，本项目安全基于
  数学证明与开源审计）、多线程内存轮询自毁（HWBP 不改内存、用户态检测不到，且误报）、
  裸 `abort()`（JNI 畸形输入绝不 abort 是既有红线；RASP 用更强的 halt+删数据）。
- **未做但如实标注**：「按 consumption 段按需解密 Pad」是重大架构改造（需重构 PadStore 与
  TEE 集成并重做 TLA+ 模型），收益不足以抵风险，本轮不硬改；现状的补偿是恢复后立即零化
  blob、已消费字节 consume 时即擦，堆上明文仅为未消费段。

## 第五轮：R8 产物验证优先级（2026-12-13）

用户指出关键顺序错误：`testReleaseUnitTest` 跑的是未混淆 JVM 类，不等于 R8 产物可执行。
先证明产物能跑，再谈字节级可复现。本轮处理：

- **R8 静态可达性**（`docs/security-ops/09-r8-product-verification.md`）：seeds/mapping 交叉核对
  证明 `@Serializable` 序列化器、`WireFormat`、Activity/Application 类名、native 门面（75 项）
  在 R8 后完整存活；源码无反射/动态 JNI 注册，无 R8 破坏面。
- **真机 smoke test 已交付**：`ReleaseSmokeTest.kt`（instrumentation，跑在 R8 产物上），
  设 `testBuildType = "release"`；源码编译通过。但**本环境无设备，connectedReleaseAndroidTest
  未执行**——真机可运行性尚未被运行时证明，需设备方执行。
- **依赖校验真的生效**：新加 androidTest 依赖时，`verification-metadata.xml` 拦截了 11 个
  未登记 artifact，重新生成元数据后才通过——这是镜像换包防护的真实证据。
- **确定性最终判定**：`SOURCE_DATE_EPOCH` + offline + 禁缓存/增量 + 单进程仍不可复现
  （`42c70493` vs `7f55d184`）。根因是 Kotlin/KSP 合成 lambda 命名非确定性（dex 字符串池
  比对已定性为良性）。**可重跑成立、可复现不成立**，两者严格分开。
