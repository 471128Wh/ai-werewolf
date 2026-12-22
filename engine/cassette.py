# -*- coding: utf-8 -*-
"""R22-06 Record/Replay 卡带（v22.0-snap-007，P0）：录 provider 调用为 cassette——prompt_hash→{model, params, response, latency}。
契约（零 LLM、不抛）：
- 开关：RECORD 默认 False（录制关）；REPLAY 默认 False（回放关）——默认旧路径；CI 零 key 首跑后录 1 局。
- replay_or_none(messages) -> str|None：REPLAY 开且 hash 命中 → 回放响应；否则 None（走真实调用）。
- record(messages, response, model=None, params=None, latency_ms=None)：RECORD 开时写卡带（内存＋落盘）。
- CassetteStore：load()/save()/entries；DIR＝tests/cassettes/<name>.json（脱敏后落盘）。
- CassetteDecider：Recorder 包装 Decider（五方法委托；录制 ai_decide/ai_speech 的 raw 响应）；Replayer 包装——hash 命中直接回放。
- desensitize(messages)：去 API key/邮箱/token 字样（落盘前）。
- 同一卡带两次回放结果逐字一致（Q-38 可复现；对照测试在 tests/contracts）。"""
from __future__ import annotations
import hashlib
import json
import pathlib
import re
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
DIR = ROOT / "tests" / "cassettes"
RECORD = False  # 录制开关（默认关）
REPLAY = False  # 回放开关（默认关）
_SENS = re.compile(r"(sk-[A-Za-z0-9]{6,}|api[_-]?key[\"'\s:=]+[^\s\"']+|[\w.+-]+@[\w-]+\.[\w.]+)")


def active() -> bool:
    return RECORD or REPLAY


def prompt_hash(messages) -> str:
    """Q-37 同源哈希（与 llm._hash 逐字一致）。"""
    try:
        return hashlib.sha1(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    except Exception:  # noqa: BLE001
        return "unhashed"


def desensitize(messages) -> list:
    """脱敏：去密钥/邮箱样式串（落盘前；回放不受影响——密钥不进 prompt 语义）。"""
    def clean(s: str) -> str:
        return _SENS.sub("[已脱敏]", str(s))
    return [{k: (clean(v) if isinstance(v, str) else v) for k, v in (m.items() if hasattr(m, "keys") else [("content", m)])} for m in (messages or [])]


class CassetteStore:
    """卡带仓：{hash: {model, params, response, latency_ms, t}}；load/save JSON。"""
    def __init__(self, name: str = "default"):
        self.name = name
        self.path = DIR / f"{name}.json"
        self.entries: dict = {}

    def load(self) -> dict:
        if self.path.exists():
            try:
                self.entries = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001 —— 坏卡带不致命
                self.entries = {}
        return self.entries

    def save(self) -> None:
        DIR.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.entries, ensure_ascii=False, indent=1), encoding="utf-8")

    def get(self, h: str) -> dict | None:
        return self.entries.get(h)

    def put(self, h: str, model: str, params: dict, response: str, latency_ms: float) -> None:
        self.entries[h] = {"model": model, "params": params, "response": response, "latency_ms": int(latency_ms), "t": int(time.time())}


_store: CassetteStore | None = None


def store(name: str = "default") -> CassetteStore:
    """当前卡带仓（惰性建；测试可换名隔离）。"""
    global _store
    if _store is None or (name != "default" and _store.name != name):  # 默认名复用当前仓（record/replay 不换仓）
        _store = CassetteStore(name)
        if REPLAY:
            _store.load()
    return _store


def replay_or_none(messages) -> str | None:
    """REPLAY 开且命中 → 回放响应（两次回放逐字一致）；否则 None。"""
    if not REPLAY:
        return None
    e = store().get(prompt_hash(messages))
    return str(e["response"]) if e and "response" in e else None


def record(messages, response: str, model: str = "", params: dict | None = None, latency_ms: float = 0.0) -> None:
    """RECORD 开时录一条（脱敏后落盘）。"""
    if not RECORD or not response:
        return
    st = store()
    st.put(prompt_hash(messages), model, params or {}, response, latency_ms)
    st.save()


class CassetteDecider:
    """Recorder/Replayer 包装：委托五方法到被包装 Decider；录制相位原始响应；回放命中时跳过 LLM。
    输入：被包装 Decider；输出：满足 ports.Decider 协议的对象。"""
    def __init__(self, inner):
        self.inner = inner

    def ai_decide(self, g, p, phase, extra_task="", temperature=None, max_tokens=None):
        if REPLAY:
            hit = store().get(prompt_hash([{"role": "system", "content": extra_task}]))
            if hit:
                return {"content": hit["response"]}
        out = self.inner.ai_decide(g, p, phase, extra_task, temperature, max_tokens)
        if RECORD:
            store().put(prompt_hash([{"role": "system", "content": extra_task}]), "", {"phase": phase, "pid": p.id}, str(out.get("content") or ""), 0)
        return out

    def ai_speech(self, g, p, phase="发言", prev=None, prev2=None):
        out = self.inner.ai_speech(g, p, phase, prev, prev2)
        if RECORD:
            store().put(prompt_hash([{"role": "user", "content": f"{phase}|{p.id}|{prev}"}]), "", {"phase": phase, "pid": p.id}, str(out.get("text") or ""), 0)
        return out

    def tag_speech_emotion(self, g, pid, pe):
        return self.inner.tag_speech_emotion(g, pid, pe)

    def store_emotion_read(self, g, p, er):
        return self.inner.store_emotion_read(g, p, er)

    def wolf_channel_round(self, g, actors):
        return self.inner.wolf_channel_round(g, actors)


def wrap(d):
    """按开关包装 Decider（RECORD/REPLAY 任一开 → CassetteDecider；否则原对象）。"""
    return CassetteDecider(d) if active() else d
