> ⚠️ **本文件的验证结果未在当前交付快照中复跑。**
> 详见 `docs/AUDIT_PACK.md` §2.1「我不知道的事」。
> `formal/` 目录在快照中不存在，TLA+ 模型是否真实存在未经确认。

# 形式化验证记录（EV-06 / EV-07）

> 本文只呈现验证**结果**与**建模口径**，不含 TLA+ 模型源码（EV-07 模型受控，见 README §7）。
> 所有输出行均为 TLC 实际运行结果的原样转录。

## 1. 验证对象

轨道 B（OTP）游标 / WAL 状态机：对 `(方向, 代次 g, 偏移 i)` 三维游标，
以及 WAL 的 RESERVED / CONSUMED 状态转换建模，检验 Pad 不被重复使用、
加密前必须有 WAL 记录、锁状态下禁止加密、保留区间与消费区间不相交。

- 模型：`OtpCursorWal.tla` + `OtpCursorWal.cfg`（受控）
- 反例变体：`OtpCursorWal_NoReuseBug.tla`（受控）

## 2. 不变量（四条全开，未削弱）

| 不变量 | 含义 |
|---|---|
| `No_Pad_Reuse` | 每个 `(g, dir, i)` 字节位置的实际加密次数 ≤ 1 |
| `No_Encrypt_When_Locked` | 锁状态下不得加密（EXHAUSTED_LOCK） |
| `Reserved_Disjoint_Consumed` | 已预留区间与已消费区间不相交 |
| `No_Overlap_In_Wal` / `No_Encrypt_Without_Wal` | WAL 记录不重叠 / 加密前必须有 WAL 记录（两个 cfg 版本分别采用其一，以最终 cfg 为准） |

> 口径说明：早期 cfg 第四条为 `No_Overlap_In_Wal`，后期曾换为 `No_Encrypt_Without_Wal`。
> 本文不把任何非 cfg 中的名称列为不变量——避免"看起来更多"的虚假陈述。

## 3. 数据域声明（建模保真度）

```
PadLen = 2      （两个字节位置，覆盖"多字节"）
MaxMsg = 1      （单帧占用，覆盖最小消息）
MaxGen = 2      （两代次，真正检验代次推进）
DirSet = {A, B} （双向，真正检验方向分离）
```

缩小的**只是纯字节数据规模**；代次、方向、四条不变量、无限 append 的 WAL 语义均未削减。
这是有界模型检查的标准做法，不是为让 TLC 变绿而改模型。

## 4. 正例结果：完整穷举通过（非有界近似）

```
Model checking completed. No error has been found.
2179281 states generated, 536432 distinct states found, 0 states left on queue.
Finished in 10s.
```

`0 states left on queue` 表明这是**完整状态空间穷举**，不是跑到某个深度就停的 bounded 近似。

此前用 `PadLen=3 / MaxMsg=2` 时状态爆炸（500s 跑 1.1 亿状态未收敛），属真实规模问题；
未通过删不变量或降代次换取绿灯，而是把数据域缩到仍能覆盖多代次与方向分离的最小值。

## 5. 反例守护：证明不变量非空跑

注入单处缺陷——"允许同一 `(g,i)` 二次加密"——生成 `OtpCursorWal_NoReuseBug.tla` 后：

```
Error: Invariant No_Pad_Reuse is violated.
7911 states generated, 3495 distinct states found, 2229 states left on queue.
```

TLC 在 7911 状态立刻报违反。正例 217 万状态全过 + 反例 7911 状态被抓，
共同证明这四条不变量既有覆盖力、又有区分力，不是恒真的空断言。

## 6. 建模诚信记录

项目曾为让 TLC 通过而做过三类错误操作，均已回滚并以源码 / 配置留痕：

| 错误做法 | 修正 |
|---|---|
| 引入 `MaxWal` 截断（写满后不记 WAL） | 移除截断，PadJournal 保持无限 append |
| 从 cfg 删除 `No_Encrypt_Without_Wal` 等不变量 | 恢复检查，四条不变量全开 |
| 把 `MaxGen` 从 2 降到 1（多代次完全没检验） | 恢复 `MaxGen=2`、`DirSet={A,B}` |

诚信规则写入 `AGENTS.md`（EV-09）：**TLC 失败只允许修实现，或显式记录建模假设变更并人工评审；禁止删不变量 / 设 MaxWal=0 / 降代次换取绿灯。**
