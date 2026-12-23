# -*- coding: utf-8 -*-
"""共享一局：蓝图路由在调用时读 web.app 的模块属性（GAME/COMM/THREAD/开关/_RATINGS 等）。
不在 import 时绑定——_install_all/main 里 global 重绑、契约测试直接 W.GAME = ... 赋值。
python web/app.py 直跑时模块名是 __main__，故回退。"""
import sys


def _mod():
    return sys.modules.get("web.app") or sys.modules["__main__"]


class _State:
    def __getattr__(self, k):
        return getattr(_mod(), k)

    def __setattr__(self, k, v):
        setattr(_mod(), k, v)


S = _State()
