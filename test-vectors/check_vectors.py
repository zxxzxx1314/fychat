#!/usr/bin/env python3
"""校验 test-vectors/crypto.json 里的确定性向量。

单一事实来源：test-vectors/crypto.json。
- SHA256 / HMAC-SHA256 / HKDF-SHA256：用 Python 标准库独立计算，验证 JSON 里的
  expected_hex 正确，从而保证这份资产库本身可信（不是抄来的错值）。
- V8 golden：核对 JSON 里的 expected_hex 与 Kotlin 参考实现 V8GoldenVectorTest.kt
  里的 goldHex 一致，防止 JSON 与测试源悄悄漂移。

用法：python3 tools/check_vectors.py
退出码 0 = 全部通过；非 0 = 有向量失效（应阻断合并）。
"""
import hashlib
import hmac
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
VECTORS = os.path.join(ROOT, "test-vectors", "crypto.json")
V8_TEST = os.path.join(
    ROOT, "core-impl", "src", "test", "kotlin", "com", "rain", "fychat",
    "core", "protocol", "V8GoldenVectorTest.kt",
)


def hkdf_sha256(ikm, salt, info, out_len):
    if not salt:
        salt = b"\x00" * 32
    prk = hmac.new(salt, ikm, hashlib.sha256).digest()
    out, t, i = b"", b"", 1
    while len(out) < out_len:
        t = hmac.new(prk, t + info + bytes([i]), hashlib.sha256).digest()
        out += t
        i += 1
    return out[:out_len]


def main():
    data = json.load(open(VECTORS, encoding="utf-8"))
    fails = 0
    total = 0

    for v in data["sha256"]:
        total += 1
        got = hashlib.sha256(bytes.fromhex(v["input_hex"])).hexdigest()
        if got != v["expected_hex"]:
            print(f"[FAIL] sha256/{v['name']}: got {got} != {v['expected_hex']}")
            fails += 1

    for v in data["hmac_sha256"]:
        total += 1
        got = hmac.new(
            bytes.fromhex(v["key_hex"]),
            bytes.fromhex(v["input_hex"]),
            hashlib.sha256,
        ).hexdigest()
        if got != v["expected_hex"]:
            print(f"[FAIL] hmac/{v['name']}: got {got} != {v['expected_hex']}")
            fails += 1

    for v in data["hkdf_sha256"]:
        total += 1
        got = hkdf_sha256(
            bytes.fromhex(v["ikm_hex"]),
            bytes.fromhex(v["salt_hex"]),
            bytes.fromhex(v["info_hex"]),
            v["out_len"],
        ).hex()
        if got != v["expected_hex"]:
            print(f"[FAIL] hkdf/{v['name']}: got {got} != {v['expected_hex']}")
            fails += 1

    # V8 golden：JSON 与 Kotlin 测试源必须逐字符一致
    total += 1
    gold = data["v8_frame_golden"]["expected_hex"]
    src = open(V8_TEST, encoding="utf-8").read()
    m = re.search(r'goldHex\s*=\s*"([0-9a-fA-F]+)"', src)
    if not m:
        print("[FAIL] v8_frame_golden: 无法从 V8GoldenVectorTest.kt 提取 goldHex")
        fails += 1
    elif m.group(1).lower() != gold.lower():
        print("[FAIL] v8_frame_golden: JSON 与 Kotlin 测试源的 goldHex 不一致")
        fails += 1

    print(f"校验向量 {total} 项，失败 {fails} 项")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
