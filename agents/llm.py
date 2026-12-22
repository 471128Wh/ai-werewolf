# -*- coding: utf-8 -*-
"""LLM 调用层（v18.1 批次 D 精华回填；v21.0 snap-004 G-01）。
- 多 provider 注册表：按 (base_url, api_key 指纹) 缓存客户端；惰性 import（无 key 冒烟/纯单测不需装 openai）
- G-01 per-seat provider：call_llm/ask_messages/health_check 均经 config.resolve_provider(seat)——每座位可路由到不同 base_url/model/api_key
- 重试/指数退避：网络/服务端错误退避重试；429 限流指数退避
- 回退可观测：写入调用方 g["eval_meta"]；本层零 comm 依赖
- v1.2 C-08：ask_messages 加 meta 参数——评审路径回退标记保留（meta["review_fallback"]=True）
- v1.2 G-02：token 计量——usage.prompt/completion 累计写入 eval_meta 或 meta["token_usage"]
- health_check：启动时逐座位路由探活，失败显式返回不静默
v22.0-snap-007（阶段 8）：
- A22-01：统一出口——timeout=60、重试退避保持、熔断（连续失败≥BREAKER_FAILS 次后冷却 BREAKER_COOLDOWN 秒内直接短路）、失败写 eval_meta["llm_failures"]
- A22-02：分相位成本账本 eval_meta["cost_ledger"][phase]（相位经 set_phase 上下文，不改任何既有签名）；单价表 COST_PER_1K 为占位（N22-07 消费）
- A22-04：SEMAPHORE（并发上限 6）＋timeout=60
- N22-11：ROUTING 表＋router()＋ROUTING_ENABLED 默认 False＝单模型；L-2 推理（reasoning_content）只入 trace 不入输出
- Q-37：trace 字段——prompt_hash/model/温度/max_tokens/tokens/latency_ms/finish_reason/retries/cost
- R22-06：卡带钩子——cassette.active() 时 replay_or_none／record（录制开关默认关）
- R22-07：AUDIT_ON 时审计拦截点（audit.intercept）——违规记事件；默认关（首跑全扫）"""
from __future__ import annotations
import hashlib
import json
import re
import threading
import time
import config

_clients: dict = {}  # (base_url, api_key指纹) → 客户端（多 provider 注册表）
SEMAPHORE = threading.Semaphore(6)  # A22-04：并发上限
TIMEOUT = 60  # A22-04/A22-01：单次请求超时秒
BREAKER_FAILS = 3  # A22-01：连续失败阈值
BREAKER_COOLDOWN = 60.0  # A22-01：熔断冷却秒
COST_PER_1K = {"prompt": 0.001, "completion": 0.002}  # 占位单价（N22-07 消费；项目方按 provider 替换）
ROUTING_ENABLED = False  # N22-11：默认单模型（开关）
ROUTING: dict = {}  # N22-11：{seat 或 "phase:<相位>": 模型别名}——项目方有真实映射再替换
AUDIT_ON = False  # R22-07：审计拦截默认关（首跑全扫后开）
_ctx = threading.local()  # A22-02：分相位上下文（set_phase 写，_meter 读）
_breaker: dict = {"fails": 0, "until": 0.0}


def set_phase(phase: str | None) -> None:
    """A22-02：登记当前调用相位（ports.ask_decide/ask_speech 写）。"""
    _ctx.phase = phase


def router(seat: int, phase: str | None = None) -> str | None:
    """N22-11：路由表查询（开关关→None＝走 resolve_provider 单模型）。输入：座位、可选相位；输出：模型别名或 None；不抛。"""
    if not ROUTING_ENABLED:
        return None
    return ROUTING.get(f"phase:{phase}") if phase and f"phase:{phase}" in ROUTING else ROUTING.get(seat)


def _get_client(base_url=None, api_key=None):
    """惰性 import ＋ 多 provider 注册表缓存。无 key 直接报错——冒烟脚本走假决策器，不该走到这里。"""
    base_url = base_url or config.BASE_URL
    api_key = api_key or config.API_KEY
    if not api_key:
        raise RuntimeError("未设置 AI_WW_API_KEY 环境变量——无法调用模型")
    ck = (base_url, api_key[:12])
    if ck not in _clients:
        from openai import OpenAI
        import httpx
        _clients[ck] = OpenAI(api_key=api_key, base_url=base_url, timeout=httpx.Timeout(TIMEOUT))  # A22-04
    return _clients[ck]


def _hash(messages) -> str:
    """Q-37/R22-06：prompt 哈希（messages 序列化后 sha1 前 16 位）。"""
    try:
        return hashlib.sha1(json.dumps(messages, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]
    except Exception:  # noqa: BLE001 —— 不可序列化消息给固定哈希
        return "unhashed"


def _breaker_open() -> bool:
    return time.time() < _breaker["until"]


def _breaker_ok() -> None:
    _breaker["fails"] = 0
    _breaker["until"] = 0.0


def _breaker_fail() -> None:
    _breaker["fails"] += 1
    if _breaker["fails"] >= BREAKER_FAILS:
        _breaker["until"] = time.time() + BREAKER_COOLDOWN


def _meter(meta, r, phase: str | None = None) -> tuple[int, int]:
    """G-02＋A22-02：token 计量（总量＋分相位账本）。usage 缺失时静默跳过；返回 (prompt_tokens, completion_tokens)。"""
    pt = ct = 0
    if meta is None:
        return pt, ct
    try:
        u = r.usage
        pt = int(getattr(u, "prompt_tokens", 0) or 0)
        ct = int(getattr(u, "completion_tokens", 0) or 0)
        tu = meta.setdefault("token_usage", {"prompt": 0, "completion": 0, "calls": 0})
        tu["prompt"] += pt
        tu["completion"] += ct
        tu["calls"] += 1
        ph = phase or getattr(_ctx, "phase", None) or "other"
        slot = meta.setdefault("cost_ledger", {}).setdefault(ph, {"prompt": 0, "completion": 0, "calls": 0, "cost": 0.0})
        slot["prompt"] += pt
        slot["completion"] += ct
        slot["calls"] += 1
        slot["cost"] = round(slot["cost"] + (pt * COST_PER_1K["prompt"] + ct * COST_PER_1K["completion"]) / 1000, 4)
    except Exception:  # noqa: BLE001 —— 计量是观测，不是结算
        pass
    return pt, ct


def _trace(em, r, model, temp, mt, ph, retries, latency_ms, finish, reasoning, pt, ct) -> None:
    """Q-37：trace 记录（prompt_hash/model/温度/max_tokens/tokens/latency_ms/finish_reason/retries/cost；L-2 推理只入 trace）。"""
    if not isinstance(em, dict):
        return
    try:
        tr = em.setdefault("trace", [])
        cost = round((pt * COST_PER_1K["prompt"] + ct * COST_PER_1K["completion"]) / 1000, 4)
        tr.append({"prompt_hash": ph, "model": model, "temperature": temp, "max_tokens": mt, "prompt_tokens": pt, "completion_tokens": ct, "latency_ms": int(latency_ms), "finish_reason": str(finish or ""), "retries": int(retries), "cost": cost, "phase": getattr(_ctx, "phase", None)})
        if reasoning:
            tr[-1]["reasoning"] = str(reasoning)[:200]  # N22-11 L-2：推理只入 trace 不入输出
        if len(tr) > 200:
            del tr[:100]
    except Exception:  # noqa: BLE001 —— trace 是观测
        pass


def call_llm(g, p, messages, temperature, max_tokens, retries=3):
    """统一出口（A22-01）：座位 provider 路由（G-01）→ 熔断检查 → 卡带回放（R22-06）→ 重试/退避 → 回退可观测 → trace。
    重试耗尽返回空串：上层按兜底处理（发言 fallback_speech / 决策未给目标）。失败写 eval_meta["llm_failures"]。"""
    model, base_url, api_key, fell = config.resolve_provider(p.id)  # G-01：每座位可路由到不同 provider
    alias = router(p.id, getattr(_ctx, "phase", None))  # N22-11：路由表（开关默认关）
    if alias:
        model = alias
    em = g.setdefault("eval_meta", {})
    em.setdefault("seat_providers", {})[p.id] = base_url  # 可观测：本座位实际 provider
    if fell:
        seats = em.setdefault("fallback_seats", [])  # 回退可观测：宁可让评测看见降级，也不静默降级（事故源）
        if p.id not in seats:
            seats.append(p.id)
    ph = _hash(messages)
    if AUDIT_ON:
        from engine import audit as audit_mod
        audit_mod.intercept(json.dumps(messages, ensure_ascii=False)[:4000], p.id, p.role, g)
    from engine import cassette
    hit = cassette.replay_or_none(messages)
    if hit is not None:
        em["llm_calls"] = em.get("llm_calls", 0) + 1
        return hit
    if _breaker_open():  # A22-01：熔断短路——冷却期内不再打 provider
        em["llm_failures"] = em.get("llm_failures", 0) + 1
        return ""
    last_err = ""
    for attempt in range(retries):
        t0 = time.perf_counter()
        try:
            with SEMAPHORE:  # A22-04
                r = _get_client(base_url, api_key).chat.completions.create(
                    model=model, messages=messages, temperature=temperature, max_tokens=max_tokens)
                em["llm_calls"] = em.get("llm_calls", 0) + 1
                pt, ct = _meter(em, r)
                msg = r.choices[0].message
                _trace(em, r, model, temperature, max_tokens, ph, attempt, (time.perf_counter() - t0) * 1000, getattr(r.choices[0], "finish_reason", ""), getattr(msg, "reasoning_content", None), pt, ct)
                _breaker_ok()
                out = (msg.content or "").strip()
                cassette.record(messages, out)  # R22-06：录制开关默认关
                return out
        except Exception as e:  # noqa: BLE001 —— 网络/限流/服务端：全部退避重试
            last_err = str(e)[:80]
            em["llm_retries"] = em.get("llm_retries", 0) + 1
            _breaker_fail()
            if attempt < retries - 1:
                if "429" in str(e) or "rate" in str(e).lower():
                    time.sleep(5 * (attempt + 1))
                else:
                    time.sleep(2)
    em["llm_failures"] = em.get("llm_failures", 0) + 1  # A22-01：失败落盘可观测
    em.setdefault("llm_failure_log", []).append({"phase": getattr(_ctx, "phase", None), "pid": p.id, "err": last_err})
    return ""


def parse_json_block(txt):
    """括号扫描（第一AI parse_json_block 精华）：比 find/rfind 贪婪配对安全——多 JSON 或嵌套花括号不会截错。
    失败返回 None，由调用方决定重试/降级。"""
    if not txt:
        return None
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", txt.strip())
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", t):
        try:
            obj, _ = dec.raw_decode(t, m.start())
            if isinstance(obj, dict):
                return obj
        except Exception:  # noqa: BLE001 —— 扫描失败即试下一个起点
            continue
    return None


def ask_messages(messages, temperature=None, max_tokens=None, retries=2, meta=None):
    """评审/终局印象出口（review/reviewer/farewell 用）：不带座位路由（seat 0 → 全局 provider，G-01）。
    v1.2 C-08：回退可观测——seat 0 不在座位表，回退时写 meta["review_fallback"]。v1.2 G-02：token 计量写 meta["token_usage"]。
    v21.0 P-05：签名 (messages, …)——生产入口装两参适配器 lambda kind, messages: llm.ask_messages(messages, meta=…)。"""
    temp = config.TEMPERATURE["review"] if temperature is None else temperature
    mt = config.MAX_TOKENS["review"] if max_tokens is None else max_tokens
    model, base_url, api_key, fell = config.resolve_provider(0)
    alias = router(0, getattr(_ctx, "phase", None))
    if alias:
        model = alias
    if fell and isinstance(meta, dict):
        meta["review_fallback"] = True
    ph = _hash(messages)
    for attempt in range(retries):
        t0 = time.perf_counter()
        try:
            with SEMAPHORE:
                r = _get_client(base_url, api_key).chat.completions.create(
                    model=model, messages=messages, temperature=temp, max_tokens=mt)
                pt, ct = _meter(meta, r)
                _trace(meta, r, model, temp, mt, ph, attempt, (time.perf_counter() - t0) * 1000, getattr(r.choices[0], "finish_reason", ""), getattr(r.choices[0].message, "reasoning_content", None), pt, ct)
                _breaker_ok()
                out = (r.choices[0].message.content or "").strip()
                from engine import cassette
                cassette.record(messages, out)
                return out
        except Exception:  # noqa: BLE001 —— 网络/限流/服务端：退避重试
            _breaker_fail()
            if attempt < retries - 1:
                time.sleep(2)
    if isinstance(meta, dict):
        meta["llm_failures"] = meta.get("llm_failures", 0) + 1
    return ""


def health_check():
    """启动时逐座位路由探活（G-01：各座位按自己的 provider）：返回 {seat: "ok" 或错误摘要}。
    无 key 抛 RuntimeError——冒烟模式不应调用。"""
    out = {}
    for seat in range(1, 13):
        model, base_url, api_key, _ = config.resolve_provider(seat)
        alias = router(seat)
        if alias:
            model = alias
        try:
            _get_client(base_url, api_key).chat.completions.create(
                model=model, messages=[{"role": "user", "content": "hi"}], max_tokens=5, timeout=15)
            out[seat] = "ok"
        except Exception as e:  # noqa: BLE001 —— 探活失败必须显式记录，不静默
            out[seat] = str(e)[:60]
    return out
