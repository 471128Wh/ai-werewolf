# -*- coding: utf-8 -*-
"""vulture 白名单（G-02）：动态属性、反射访问与路由名等合法"未引用"项（vulture scripts/ engine/ agents/ web/ 本文件）。
v22.0-snap-007：登记 web 新路由函数名（装饰器注册，vulture 不计引用）。"""
# 动态属性（_make_strict 用 cls._VALID 字符串访问）
Player._VALID  # noqa: B018
Game._VALID  # noqa: B018
# 经 frozenset().union 反射并入 STATE_KEYS 的七域
STATE_KEYS_CORE  # noqa: B018
STATE_KEYS_SHERIFF  # noqa: B018
STATE_KEYS_DAY  # noqa: B018
STATE_KEYS_MIND  # noqa: B018
STATE_KEYS_NIGHT  # noqa: B018
STATE_KEYS_WOLF  # noqa: B018
STATE_KEYS_META  # noqa: B018
# 配置常量经 getattr/字符串键消费
meta_weight  # noqa: B018
# Flask 路由（装饰器注册，vulture 不计引用）
index  # noqa: B018
private_page  # noqa: B018
observe_page  # noqa: B018
api_log  # noqa: B018
api_submit  # noqa: B018
api_private  # noqa: B018
api_observe  # noqa: B018
timeline_page  # noqa: B018
api_timeline  # noqa: B018
api_sse  # noqa: B018
api_replay  # noqa: B018
replay_page  # noqa: B018
api_private_viz  # noqa: B018
api_compare  # noqa: B018
api_export  # noqa: B018
api_leaderboard  # noqa: B018
leaderboard  # noqa: B018
api_profiles  # noqa: B018
profile_page  # noqa: B018
api_cost  # noqa: B018
cost_page  # noqa: B018
api_rules  # noqa: B018
rules_page  # noqa: B018
api_coach  # noqa: B018
api_scenarios  # noqa: B018
api_rate  # noqa: B018
api_ratings  # noqa: B018
workshop_page  # noqa: B018
api_workshop_board  # noqa: B018
api_workshop_persona  # noqa: B018
debug_page  # noqa: B018
api_debug_step  # noqa: B018
api_debug_override  # noqa: B018
api_debug_fork  # noqa: B018
