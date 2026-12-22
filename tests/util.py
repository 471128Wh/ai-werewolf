# -*- coding: utf-8 -*-
"""测试公用：无人类对局（human_seat=None），人设轮换由 seed 决定；跨局档案隔离到 tmp。
v1.2：＋RecComm（记录型通道——V-03/D-08 的 ui_log 泄私与黑板可见性断言用）。"""
import sys
import pathlib
ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import state  # noqa: E402
def make_game(board_id="classic", seed=1, human_seat=None):
    return state.new_game(board_id=board_id, human_seat=human_seat, rotation_seed=seed)
def put(g, key, value):
    """测试便捷写状态键（严格层对未知键抛错——测试与生产同纪律）。"""
    g[key] = value
class RecComm:
    """记录型通道：human_speech 恒回 '0'（空刀/空守/不归票语义）。"""
    def __init__(self):
        self.log = []
    def ui_log(self, text, kind="info"):
        self.log.append(str(text))
    def human_speech(self, prompt):
        return "0"
