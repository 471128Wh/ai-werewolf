# -*- coding: utf-8 -*-
"""交互层（v19）：对局日志 + 人类输入应答。web/app.py 与评测脚本共用接口； comm=None 时全部走 AI 路径。
v21.0 snap-004（D-05）：judge(key)——法官台词脚本化出口（data/judge_lines.yaml 经 engine.speech_rules.judge_line），kind="judge"。"""
from __future__ import annotations
import threading


class Comm:
    """对局通道：ui_log 写日志；human_speech 阻塞等待 web 层 submit_answer 唤醒。"""

    def __init__(self):
        self.log = []  # [{"kind": "info"|"sys"|"wolf"|..., "text": ...}]
        self.pending = None  # 当前等待人类回答的问题（None = 无）
        self._answer = None
        self._ev = threading.Event()
        self._lock = threading.Lock()

    def ui_log(self, text, kind="info"):
        with self._lock:
            self.log.append({"kind": kind, "text": str(text)})

    def judge(self, key: str) -> None:
        """法官台词（脚本化，每局照念）：key 缺失时不写（judge_line 返回空串则跳过）。"""
        from engine import speech_rules
        line = speech_rules.judge_line(key)
        if line:
            self.ui_log(line, "judge")

    def human_speech(self, prompt):
        """向人类要输入：挂起直到 web 层唤醒；评测模式不应走到这里。"""
        with self._lock:
            self.pending = prompt
        self._ev.clear()
        self._ev.wait()
        with self._lock:
            self.pending = None
        ans = self._answer or ""
        self._answer = None
        return ans

    def submit_answer(self, text):
        with self._lock:
            self._answer = text
            self._ev.set()
