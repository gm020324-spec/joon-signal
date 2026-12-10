"""인터넷 없이 가짜 응답으로 전체 파이프라인을 돌려 보는 테스트.
실행: python -m pytest tests  (또는 python tests/test_pipeline.py)
트렌드 페이지·뉴스·AI 응답은 모두 테스트용 가짜 데이터입니다.
서울 시그널 데이터만 실제 공개 데이터를 fixtures에 저장해 씁니다."""
import json
import os
import sys
import tempfile
from datetime import date

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from pipeline import ai, main, net, sources  # noqa: E402

TODAY = date(2026, 12, 14)
FIX = os.path.join(HERE, "fixtures")


class FakeResp:
    def __init__(self, status=200, text=""):
        self.status_code = status
        self.text = text
        self.content = text.encode()

    def json(self):
        return json.loads(self.text)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(self.status_code)


PAGE = """<html><head><script>var x=1;</script><style>.a{}</style></head><body>
<nav>Menu Home Blog</nav><article><h1>Instagram Trends: December 2026</h1>
<h2>Wearing vs Styling</h2><p>Show the same item worn plainly, then styled. Peaking this week.</p>
<h2>Christmas Wrapping Paper Reveal</h2><p>Tear through wrapping paper to reveal a product. 6 to 12 seconds.</p>
<h2>My Moon My Man Soft Launch</h2><p>Soft-focus clips hinting at a partner, reveal on the chorus. Fading.</p>
""" + "<p>Filler paragraph about trends and creators for length.</p>" * 30 + "</article><footer>c</footer></body></html>"


def rss(items):
    xs = "".join(f"<item><title>{t} - {s}</title><link>https://example.com/{i}</link>"
                 f"<pubDate>Fri, 11 Dec 2026 09:00:00 GMT</pubDate><source url='https://example.com'>{s}</source></item>"
                 for i, (t, s) in enumerate(items))
    return f"<?xml version='1.0'?><rss><channel>{xs}</channel></rss>"


def fake_get(url, params=None, **kw):
    params = params or {}
    if "virlo.ai" in url:
        return FakeResp(403, "blocked")  # 막힌 출처 처리 확인용
    if "news.google.com" in url:
        q = params.get("q", "")
        if "influencer" in q or "인플루언서" in q:
            return FakeResp(200, rss([("AI influencer agency signs fashion deal", "Example News"),
                                      ("가상 인플루언서 광고 표시 의무 강화", "예시일보")]))
        return FakeResp(200, rss([("TikTok's newest holiday trend explained", "Example Daily"),
                                  ("연말 숏폼 챌린지 인기", "예시신문")]))
    if "raw.githubusercontent.com" in url:
        name = url.rsplit("/", 1)[-1]
        return FakeResp(200, open(os.path.join(FIX, "seoul_" + name), encoding="utf-8").read())
    return FakeResp(200, PAGE)


def fake_call(prompt, models):
    if "트렌드를 정리하는 리서치 보조원" in prompt:
        wrap = (lambda x: x["items"]) if "socialpilot.co/blog/tiktok" in prompt else (lambda x: x)
        return wrap({"items": [
            {"name": "Wearing vs Styling", "kind": "format", "platform": "both", "stage": "peak",
             "how": "같은 아이템을 그냥 입은 컷과 스타일링한 컷으로 비교한다.", "audio": "", "licensed": False, "length": "", "seen": ""},
            {"name": "Christmas Wrapping Paper Reveal", "kind": "format", "platform": "instagram", "stage": "unknown",
             "how": "포장지를 찢고 나오며 제품을 보여 준다.", "audio": "", "licensed": False, "length": "6~12초", "seen": ""},
            {"name": "My Moon My Man Soft Launch", "kind": "format", "platform": "both", "stage": "fading",
             "how": "연인을 암시하는 흐린 컷 뒤 후렴에 공개한다.", "audio": "My Moon My Man (Finneas)", "licensed": True,
             "length": "7~12초", "seen": ""}]}), "fake-model"
    if "숏폼 기획을 돕는 PD" in prompt:
        ctx = json.loads(prompt.split("[이번 주 데이터]\n")[1].split("\n\n할 일:")[0])
        keys = [t["key"] for t in ctx["shortform"]["trends"]]
        news_id = ctx["ai_influencer_news"][0]["id"]
        fits = ["go", "adapt", "skip"]
        return {
            "headline": "(테스트) 이번 주는 비교·리빌 포맷이 준에게 맞아요",
            "summary": ["(테스트) 요약 1", "(테스트) 요약 2", "(테스트) 요약 3"],
            "trends": [{"key": k, "fit": fits[i % 3], "reason": "(테스트) 이유", "angle": "(테스트) 각도" if i % 3 < 2 else ""}
                       for i, k in enumerate(keys)],
            "seoul": {"note": "(테스트) 서울 메모", "picks": [{"keyword": "N Seoul Tower", "idea": "(테스트) 장면"}]},
            "ai_influencers": {"summary": ["(테스트) 동향"], "flags": [{"id": news_id, "note": "(테스트) 참고"}]},
            "ideas": [{"axis": "A. The Taste", "title": "Same loafers. Different week.", "template": "wearingvsstyling",
                       "joon_element": "로퍼 디깅", "steps": ["1. 컷1", "2) 컷2", "컷3"], "last_line": "Anyway.",
                       "clips": 3, "why_now": "(테스트)", "caution": ""}] * 3,
        }, "fake-model"
    raise AssertionError("알 수 없는 프롬프트")


def test_full_run():
    net.get = fake_get
    sources.net.get = fake_get
    ai._call = fake_call
    os.environ["GEMINI_API_KEY"] = "test"
    root = os.path.dirname(HERE)
    with tempfile.TemporaryDirectory() as d:
        code = main.run(os.path.join(root, "config.yaml"), os.path.join(root, "joon.yaml"), d, TODAY, pause=0)
        assert code == 0
        weekly = json.load(open(os.path.join(d, "weekly.json"), encoding="utf-8"))
        meta = json.load(open(os.path.join(d, "meta.json"), encoding="utf-8"))
        w = weekly[0]
        assert w["week"] == "2026-W51"
        # 4개 출처가 같은 트렌드 3개를 냈으니 합쳐서 3개, 출처는 4개씩
        assert len(w["trends"]) == 3 and all(len(t["sources"]) == 4 for t in w["trends"])
        assert {t["fit"] for t in w["trends"]} == {"go", "adapt", "skip"}
        assert w["ideas"][0]["template"] == "Wearing vs Styling"
        # 테스트 판정에서 Wearing vs Styling은 첫 항목이 아니면 다른 판정일 수 있으니 경고 규칙만 확인
        skipped = {t["name"] for t in w["trends"] if t["fit"] == "skip"}
        assert all(("패스" in i["caution"]) == (i["template"] in skipped) for i in w["ideas"])
        assert w["ideas"][0]["steps"] == ["컷1", "컷2", "컷3"]
        assert w["ideas"][0]["credits"] == 84 and w["ideas"][0]["credits_with_retry"] == 126
        assert w["seoul"]["data"]["shares"] and w["seoul"]["data"]["spikes"]
        assert any(h.get("note") for h in w["ai_influencers"]["news"])
        assert meta["status"]["page:Virlo (틱톡·릴스 월간)"]["ok"] is False
        assert "{month}" not in json.dumps(meta["status"])
        # 같은 주에 다시 돌리면 덮어쓴다
        main.run(os.path.join(root, "config.yaml"), os.path.join(root, "joon.yaml"), d, TODAY, pause=0)
        assert len(json.load(open(os.path.join(d, "weekly.json"), encoding="utf-8"))) == 1
        # AI가 실패해도 이번 주 리포트는 지워지지 않는다
        ai._call = lambda *a, **k: (_ for _ in ()).throw(ai.GeminiError("quota"))
        main.run(os.path.join(root, "config.yaml"), os.path.join(root, "joon.yaml"), d, TODAY, pause=0)
        kept = json.load(open(os.path.join(d, "weekly.json"), encoding="utf-8"))[0]
        assert kept["ideas"] and kept["headline"]
        ai._call = fake_call
    return w


def test_page_text_strips_scripts():
    t = sources.page_text(PAGE)
    assert "var x" not in t and "Menu Home" not in t and "Wearing vs Styling" in t


if __name__ == "__main__":
    test_page_text_strips_scripts()
    test_full_run()
    print("모든 테스트 통과")
