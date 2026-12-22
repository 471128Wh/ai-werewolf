# -*- coding: utf-8 -*-
"""开局与状态编排。屠城条款已删除（封板 D-19）——胜负只看屠边。
v1.2：F-01 死键删除；detonations_total 局级计数；A-01 竞选状态键初始化；F-02 smalls→informed_wolves。
v21.0 snap-004 层 1（F-01·G-9 读法 B）：初始化 ever_ran_for_sheriff（{}）与 pk_candidates（[]）。
v21.0 snap-004 层 2（D-06 接线）：人设改按 config.seating 取 slug（锁定 7／可换 4／评测模式 11 号池），
再经 engine.persona.load_card 装卡进 g.personas（卡含 slug，供 prompts 渲染）；卡未落盘 → seating.config_entry 兜底
（档案键 name 与 config 逐字一致，跨局档案连续）。候补轮换相位＝跨局 games_total。
v22.0-snap-007（Z-15）：①check_win 屠边判定改用 VILLAGER_ROLE="村民"（原字面"平民"与底牌名不符）；
②new_game 对无神职板抛 config.ConfigError（加载期即报，不等到开局判狼胜）。tests/test_state 两例的"平民"字面在第23包同步。"""
from __future__ import annotations
import random
import config
from config import seating
from engine.types import Game, Player, by_id

HUMAN_DEFAULT = object()  # 哨兵：默认值运行期求值，patch 可生效
VILLAGER_ROLE = "村民"  # Z-15：底牌名单源（与 config.BOARDS 的"村民"逐字一致）


def new_game(board_id=None, human_seat=HUMAN_DEFAULT, rotation_seed=None):
    """开一局。human_seat=None → 无人类（评测模式）；默认取 config.HUMAN_SEAT（11）。"""
    from engine import meta, persona
    if board_id is None:
        board_id = config.DEFAULT_BOARD
    if human_seat is HUMAN_DEFAULT:
        human_seat = config.HUMAN_SEAT
    board = config.BOARDS[board_id]
    if not board.get("gods"):  # Z-15：无神职板开局即屠边——加载期即报
        raise config.ConfigError(f"板子 {board_id} 无神职——Z-15")
    n_villager = 12 - len(board["gods"]) - len(board["wolves"])
    roles = board["gods"] + [VILLAGER_ROLE] * n_villager + board["wolves"]
    rng = random.Random(rotation_seed)
    rng.shuffle(roles)
    game_no = int(meta._load().get("games_total", 0))  # D-06：候补轮换相位按跨局局号
    g = Game(players=[], board_id=board_id)
    for seat in range(1, 13):
        role = roles[seat - 1]
        human = (seat == human_seat)
        if human:
            g.personas[seat] = None  # 人类座位无人设
        else:
            slug = seating.seat_persona(seat, game_no, human_seat=human_seat)
            card = persona.load_card(slug)
            per = dict(card) if card else seating.config_entry(slug)  # 卡未落盘 → config 条目兜底
            per.setdefault("slug", slug)
            g.personas[seat] = per
        p = Player(id=seat, role=role, human=human, name="你" if human else (g.personas[seat] or {}).get("name", f"{seat}号"), flags={"antidote": 1, "poison": 1} if role == "女巫" else {})
        g.players.append(p)
        g._index[seat] = p
        g.beliefs[seat] = {}
        g.belief_reasons[seat] = {}
    # 状态槽初始化（与 types.STATE_KEYS 一一对应）
    g["day"] = 0
    g["phase"] = "夜"
    g["board"] = list(roles)
    g["first_night_done"] = False
    g["speeches"] = []
    g["wolf_channel"] = []
    g["wolf_tactic_log"] = []
    g["_wolf_knife_prefs"] = []
    g["wolf_plan"] = None
    g["night_log"] = []
    g["sheriff"] = None
    g["sheriff_flow"] = []
    g["sheriff_election_done"] = False  # 竞选终结标记（cancelled/done 时为 True）
    g["sheriff_call"] = None  # 警长归票目标
    g["speech_dir"] = "右"  # 发言方向
    g["pending_deaths"] = []
    g["day_ended"] = False
    g["detonations_total"] = 0  # 局级自爆计数（G-7：不按日重置）
    g["guard_target"] = None
    g["guard_last"] = None
    g["guard_blocked"] = False
    g["mech_guard_target"] = None
    g["mech_guard_used"] = False
    g["knife_second"] = None  # 机械狼双刀第二刀
    g["witch_save_target"] = None
    g["witch_poison_target"] = None
    g["mech_poison_target"] = None
    g["mech_poison_used"] = False
    g["poison_actor"] = None
    g["witch_used"] = {"antidote": False, "poison": False}
    g["duel_used"] = False  # 骑士决斗全场一次
    g["feared_tonight"] = None
    g["fear_last"] = None
    g["dreamer"] = None
    g["dreamer_last"] = None
    g["dream_twice"] = False
    g["mech_learned"] = None
    g["mech_learn_night"] = 0
    g["mech_double_used"] = False
    g["knife_results"] = []  # 刀口战果（狼私密信息唯一依据）
    g["vote_intent"] = {}
    g["emotions"] = {p.id: {"mood": "平静", "intensity": 0, "cause": ""} for p in g.players}
    g["opponent_reads"] = {p.id: [] for p in g.players}
    g["memory_notes"] = {p.id: [] for p in g.players}
    g["recent_attacks"] = {p.id: [] for p in g.players}
    g["review"] = None
    g["eval_meta"] = {}
    g["meta_recorded"] = None  # B-02：局终入账指纹（幂等）
    g["election_state"] = "pending"  # A-01：pending/interrupted/cancelled/done
    g["election_runners"] = []  # A-01：上警信息（第一爆中断后 Day2 恢复用）
    g["ever_ran_for_sheriff"] = {}  # F-01：{pid: True} 上过警——首轮无票
    g["pk_candidates"] = []  # F-01：对决台名单——PK 轮无票（读法 B：其余存活者皆有票）
    informed_wolves = [q for q in g.players  # F-02：命名纠正（知情狼，非"小狼"）
                       if q.role in config.WOLF_TEAM_ROLES and not q.human]
    g["wolf_strategy"] = rng.choice(config.WOLF_STRATEGIES)["name"] \
        if config.WOLF_STRATEGIES else ""
    g["wolf_jumper"] = rng.choice(informed_wolves).id if informed_wolves else None
    g["phrase_counts"] = {}
    return g


def alive(g):
    return [p for p in g.players if p.alive]


def wolves(g):
    return [p for p in g.players if p.role in config.WOLF_ROLE_NAMES]


def known_wolves(g, pid):
    """互不知晓：机械狼/石像鬼不知道任何队友；普通狼队友名单排除互不知晓者。"""
    p = by_id(g, pid)
    if p.role in config.SMALL_WOLF_ROLES:
        return []
    return [q.id for q in wolves(g) if q.id != pid and q.role not in config.SMALL_WOLF_ROLES]


def check_win(g):
    """屠边判定（封板 D-19：无屠城条款）。
    狼全灭 → 好人胜；神职或平民一边全灭 → 狼人胜；人数对比不参与判定。
    v22.0-snap-007（Z-15）：平民边按底牌名 VILLAGER_ROLE="村民" 判定（原"平民"字面与底牌不符）。"""
    ws = [p for p in wolves(g) if p.alive]
    goods = [p for p in g.players if p.role not in config.WOLF_ROLE_NAMES and p.alive]
    gods = [p for p in goods if p.role != VILLAGER_ROLE]
    villagers = [p for p in goods if p.role == VILLAGER_ROLE]
    if not ws:
        g.winner = "好人"
    elif not gods or not villagers:  # 屠边
        g.winner = "狼人"
    return g.winner


def run_game(g, comm=None):
    """夜→昼交替直到分出胜负。开局注入跨局记忆；天数上限防死循环（P0-6）。"""
    from engine import night, day, meta
    meta.apply_meta_to_beliefs(g)  # 跨局恩怨在对局路径上生效
    max_days = int(getattr(config, "MAX_GAME_DAYS", 15))
    while g.winner is None and g["day"] < max_days:
        night.run_night(g, comm)
        if check_win(g):
            break
        day.run_day(g, comm)
        if check_win(g):
            break
    return g
