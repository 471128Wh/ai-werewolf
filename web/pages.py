# -*- coding: utf-8 -*-
"""页面骨架 _page（导航＋主体＋脚本）：各蓝图共用。自 web/app.py 拆出；契约测试经 web.app._page 取用。"""


def _page(title: str, body: str, script: str) -> str:
    nav = ("<nav aria-label='主导航'><p><a href='/'>对局</a>｜<a href='/private'>我的私密面板</a>｜<a href='/observe'>观察面板（上帝视角）</a>"
           "｜<a href='/timeline'>时间线</a>｜<a href='/replay'>回放</a>｜<a href='/leaderboard'>排行榜</a>｜<a href='/cost'>成本</a>｜<a href='/rules'>规则速查</a>｜<a href='/workshop'>工坊</a></p></nav>")
    return (f"<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width, initial-scale=1'>"
            f"<title>{title}</title></head><body><main><h1>{title}</h1>{nav}{body}</main><script>{script}</script></body></html>")
