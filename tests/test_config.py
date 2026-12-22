# -*- coding: utf-8 -*-
"""G-01/G-04 配置契约：per-seat provider 解析——优先级 座位级 env（AI_WW_MODEL_{seat}／AI_WW_BASE_URL_{seat}／AI_WW_API_KEY_{seat}）＞ 全局 env ＞ PROVIDER_SEATS 占位表 ＞ 回退（fell=True 必须可观测）；
MODEL_ROUTER 仅为导入时快照（展示用），router_matches_runtime() 核快照与运行期一致。
新建说明（snap-004 包 15）：README 与 config.py docstring 引用本文件——补齐悬空引用，tests 计数 35 闭合。
零 LLM、零网络：只测 config 纯函数，不调 call_llm（无 key 时该函数退避 sleep，避免拖慢测试）。"""
import pathlib
import config

_ENV_KEYS = ("AI_WW_MODEL", "AI_WW_BASE_URL", "AI_WW_API_KEY")


def _clear_env(monkeypatch, seats=(0, 3, 4, 5, 6, 7, 9)):
    """清全局与相关座位级 env——解析结果只由本测试的 setenv 决定（环境无关）。"""
    for k in _ENV_KEYS:
        monkeypatch.delenv(k, raising=False)
        for s in seats:
            monkeypatch.delenv(f"{k}_{s}", raising=False)


def test_g01_two_seats_resolve_to_different_providers(monkeypatch):
    """（正例·README 验收）两座位经各自 env 解析到不同 provider：model／base_url／api_key 三元互异、fell=False；座位 0（评审出口）亦可独立路由。"""
    _clear_env(monkeypatch)
    monkeypatch.setenv("AI_WW_MODEL_3", "model-a")
    monkeypatch.setenv("AI_WW_BASE_URL_3", "https://a.example")
    monkeypatch.setenv("AI_WW_API_KEY_3", "key-a")
    monkeypatch.setenv("AI_WW_MODEL_7", "model-b")
    monkeypatch.setenv("AI_WW_BASE_URL_7", "https://b.example")
    monkeypatch.setenv("AI_WW_API_KEY_7", "key-b")
    monkeypatch.setenv("AI_WW_MODEL_0", "review-model")
    a, b = config.resolve_provider(3), config.resolve_provider(7)
    assert a == ("model-a", "https://a.example", "key-a", False)
    assert b == ("model-b", "https://b.example", "key-b", False)
    assert a[0] != b[0] and a[1] != b[1] and a[2] != b[2], "两座位必须可路由到不同 provider"
    assert config.resolve_model(0) == ("review-model", False), "评审出口 seat 0 走自己的 env"


def test_g01_priority_seat_env_then_global_then_table(monkeypatch):
    """（边界·优先级）座位级 env 压过全局 env；无座位级 env 时取全局；两者皆无时取 PROVIDER_SEATS 占位表（key 经 api_key_env 取）。"""
    _clear_env(monkeypatch)
    monkeypatch.setenv("AI_WW_MODEL", "global-model")
    monkeypatch.setenv("AI_WW_MODEL_4", "seat-model")
    assert config.resolve_model(4) == ("seat-model", False), "座位级 env 优先"
    assert config.resolve_model(5) == ("global-model", False), "回退到全局 env 仍不算 fell"
    monkeypatch.delenv("AI_WW_MODEL")
    monkeypatch.setattr(config, "PROVIDER_SEATS", {6: {"model": "table-model", "base_url": "https://table.example", "api_key_env": "TBL_KEY_TEST_ONLY"}})
    monkeypatch.setenv("TBL_KEY_TEST_ONLY", "table-key")
    assert config.resolve_provider(6) == ("table-model", "https://table.example", "table-key", False), "占位表第三优先"


def test_g01_fallback_is_observable(monkeypatch):
    """（反例）无任何模型配置 → 回退 FALLBACK_MODEL 且 fell=True（静默降级即事故源）；未配置座不读占位表。"""
    _clear_env(monkeypatch)
    m, base, key, fell = config.resolve_provider(9)
    assert m == config.FALLBACK_MODEL and fell is True
    assert base == config.BASE_URL, "回退分支 base 补模块常量"
    assert key == "", "回退分支不伪造 key（空串——llm._get_client 再兜底 config.API_KEY）"
    assert config.resolve_model(9) == (config.FALLBACK_MODEL, True)


def test_g04_router_snapshot_matches_runtime(monkeypatch):
    """（G-04）env 未变 → router_matches_runtime() True；改任一座位 env → False（快照过期提示，不自动改写）。
    环境敏感声明：scripts/smoke.py 导入期 pop AI_WW_MODEL（test_badge P-04 用例触发）——若导入 config 时 env 设有 AI_WW_MODEL，本例"未变→True"预期红（CI 未设该变量）。"""
    assert set(config.MODEL_ROUTER) == set(range(1, 13)), "导入时快照覆盖 12 座"
    assert config.router_matches_runtime() is True, "env 未变快照与运行期一致"
    monkeypatch.setenv("AI_WW_MODEL_2", "changed-model")
    assert config.router_matches_runtime() is False, "改 env 后快照过期——必须可观测"
    assert config.MODEL_ROUTER[2] != "changed-model", "快照不被运行期改写（展示用）"


def test_g01_llm_layer_routes_per_seat():
    """（静态·验收"代码路径可读"）llm.call_llm/ask_messages/health_check 经 resolve_provider 路由；seat_providers 与 fallback_seats 可观测。"""
    src = (pathlib.Path(__file__).resolve().parents[1] / "agents" / "llm.py").read_text(encoding="utf-8")
    assert "config.resolve_provider(p.id)" in src and "config.resolve_provider(0)" in src
    assert "config.resolve_provider(seat)" in src
    assert 'setdefault("seat_providers", {})' in src and 'setdefault("fallback_seats", [])' in src
