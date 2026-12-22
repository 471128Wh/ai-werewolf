# -*- coding: utf-8 -*-
"""复盘入口（修复保留：--archive 按真实 to_dict 格式转换）。
第一AI v12 精华：终局印象 farewell_notes（1 次调用写入 tells）。
v1.2（C-06）：复盘前注入评审通道——engine.review 不再反向 import agents；未注入则复盘返回"评审通道未注入"。
v21.0 P-05（X-21-1）：适配器改两参 lambda kind, messages: llm.ask_messages(messages)——原直注致 12 票全弃权；
X-21-2：复盘失败时 render_report 先打原因（engine/review.py 已落）。
A-02 涟漪：--save 的 g.to_dict() 已 dict 化（engine/types.py 1d-02）——json.dumps 不再 TypeError。
v21.0 snap-004：
- A-06：install_review 增 sink=meta.write_review_to_meta（复盘结果回写跨局档案经注入）
- X-06：ask_messages 传 meta=_REVIEW_META（token 计量与回退标记不失效）
- 顺手修 12：无 key 跳过 farewell 等待；X-09：ports.install(decisions)
- E-01#1：_archive_from_dict 回填扩字段（eval_meta／wolf_tactic_log／knife_results／phrase_counts／wolf_plan／snapshots／events；
  旧存档缺字段→默认空→四维 50）
- E-02/E-03：复盘后 database.record_game（含 hard_dims→画像）＋learning.absorb_game_errors
v22.0-snap-007（阶段 7）：--archive 对旧存档在复盘前重算扩展维（scoring.extra_dims_of）；报告含扩展明细行。
用法：
  python scripts/postgame.py --play [seed]     跑一局并出复盘报告
  python scripts/postgame.py --save 存档.json [seed]  跑一局并保存存档
  python scripts/postgame.py --archive 存档.json    对已存档对局复盘"""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import state, scoring, review, meta, ports, database, learning  # noqa: E402
import config  # noqa: E402

_REVIEW_META: dict = {}


def _install_review():
    """C-06＋P-05＋X-06＋A-06：评审通道注入（生产入口责任）。ask(kind, messages) 两参契约 → ask_messages(messages, meta=…)；
    sink＝meta.write_review_to_meta（复盘结果回写）。"""
    from agents import llm, reviewer
    ports.install_review(lambda kind, messages: llm.ask_messages(messages, meta=_REVIEW_META), reviewer.ask_ballot, sink=meta.write_review_to_meta)


def _install_decider():
    """X-09：生产入口注入 decider。"""
    from agents import decisions
    ports.install(decisions)


def _archive_from_dict(d):
    """存档 dict（Game.to_dict 格式）→ GameArchive（复盘格式）。E-01#1：扩字段回填，旧存档缺字段→默认空→50。"""
    st = d.get("state") or {}
    em = st.get("eval_meta") or {}
    return scoring.GameArchive(
        winner=d.get("winner"),
        players=[{"pid": p["id"], "persona": d.get("personas_map", {}).get(str(p["id"]), p.get("name", "")), "role": p["role"], "human": p["human"]} for p in d.get("players", [])],
        deaths=d.get("deaths", []), votes=d.get("votes", []), speeches=st.get("speeches", []), reads=st.get("opponent_reads", {}), night_log=st.get("night_log", []),
        eval_meta=dict(em), wolf_tactic_log=list(st.get("wolf_tactic_log") or []), knife_results=list(st.get("knife_results") or []), phrase_counts=dict(st.get("phrase_counts") or {}),
        wolf_plan=st.get("wolf_plan") if isinstance(st.get("wolf_plan"), dict) else None, snapshots=list(em.get("snapshots") or []), events=list(em.get("events") or []))


def _store(g, result=None):
    """E-02/E-03：局终入库＋失误库。"""
    db = database.record_game(g, result)
    learning.absorb_game_errors(db, g)
    database.save(db)


def play_and_review(seed=7):
    _install_review()
    _install_decider()
    g = state.new_game(board_id=config.DEFAULT_BOARD, human_seat=None, rotation_seed=seed)
    state.run_game(g, None)
    meta.record_game(g)  # 局终沉淀恩怨（record_game 幂等）
    if config.API_KEY:  # 顺手修 12：无 key 跳过 farewell 等待
        from agents import decisions
        decisions.farewell_notes(g)  # 终局印象（1 次调用，白名单入档）
    personas = {p.id: (g.personas.get(p.id) or {}).get("name", p.name) for p in g.players}
    result = review.review_game(scoring.build_archive(g))
    _store(g, result)
    return g, result, personas


def main():
    if "--play" in sys.argv:
        seed = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 7
        g, r, personas = play_and_review(seed)
        print(review.render_report(r, personas))
    elif "--archive" in sys.argv:
        _install_review()
        path = pathlib.Path(sys.argv[sys.argv.index("--archive") + 1])
        a = _archive_from_dict(json.loads(path.read_text(encoding="utf-8")))
        a.extra_dims = scoring.extra_dims_of(a)  # v22：旧存档缺扩展维→复盘前重算
        print(json.dumps(review.review_game(a), ensure_ascii=False, indent=1)[:2000])
    elif "--save" in sys.argv:
        seed = int(sys.argv[-1]) if sys.argv[-1].isdigit() else 7
        _install_decider()
        g = state.new_game(human_seat=None, rotation_seed=seed)
        state.run_game(g, None)
        meta.record_game(g)
        _store(g)
        path = pathlib.Path(sys.argv[sys.argv.index("--save") + 1])
        path.write_text(json.dumps(g.to_dict(), ensure_ascii=False, indent=1), encoding="utf-8")  # to_dict 已 dict 化
        print(f"存档已写入 {path}")
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
