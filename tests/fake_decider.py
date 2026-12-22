# -*- coding: utf-8 -*-
"""假决策器：实现 ports 五方法契约；纯静态、零 LLM、零 key。
优先级：raw（相位原文覆盖）＞ 显式相位分支 ＞ night 字典 ＞ 默认回座位号 1。
注意：duel/gun/badge/witch 等有显式分支的相位，night 字典不生效——测试用 raw 覆盖。"""
import config  # noqa: F401
class FakeDecider:
    def __init__(self):
        self.night = {}  # phase -> int | callable(g, p)
        self.raw = {}  # phase -> 原文（最高优先覆盖）
        self.votes = {}  # (pid, kind) -> 原文（"X号|理由"）
        self.speech_text = "我先听听大家的发言。"
        self.witch_action = "不用"
        self.channel_calls = []
        self.decide_log = []
    def ai_decide(self, g, p, phase, extra_task="", temperature=None, max_tokens=None):
        self.decide_log.append((phase, p.id))
        if phase in self.raw:
            return {"content": self.raw[phase]}
        if phase == "vote":
            return {"content": self.votes.get((p.id, "vote"), "弃票")}
        if phase == "sheriff_vote":
            return {"content": self.votes.get((p.id, "sheriff_vote"), "弃票")}
        if phase == "vote_reason":
            return {"content": "查杀有矛盾"}  # 护栏重答即过
        if phase == "witch":
            return {"content": self.witch_action}
        if phase == "gun":
            return {"content": "压枪"}
        if phase == "badge":
            return {"content": "撕徽"}
        if phase == "duel":
            return {"content": "不决斗"}
        if phase == "detonate":
            return {"content": "不自爆"}
        if phase == "learn":
            return {"content": str(self.night.get("learn", 1))}
        if phase == "last_words":
            return {"content": "我是好人"}
        if phase == "idiot_speech":
            return {"content": "我是白痴，刚才翻牌了。"}
        if phase == "sheriff_call":
            return {"content": str(self.night.get("sheriff_call", 0))}
        if phase == "speech_dir":
            return {"content": "右"}
        if phase == "wolf_role":
            return {"content": "深水|"}
        if phase == "election":
            return {"content": "不上"}
        if phase == "withdraw":
            return {"content": "留"}
        if phase in self.night:
            v = self.night[phase]
            return {"content": str(v(g, p) if callable(v) else v)}
        return {"content": "1"}  # guard/fear/seer/medium/knife 等回座位号
    def ai_speech(self, g, p, phase="发言", prev=None, prev2=None):
        return {"text": self.speech_text, "emotion": None, "read": None}
    def tag_speech_emotion(self, g, pid, pe):
        g["speeches"][-1]["emotion_shown"] = pe or "无"
    def store_emotion_read(self, g, p, er):
        return False
    def wolf_channel_round(self, g, actors):
        self.channel_calls.append([a.id for a in actors])
        g["wolf_plan"] = {"day": g["day"], "knife": None, "roles": []}
