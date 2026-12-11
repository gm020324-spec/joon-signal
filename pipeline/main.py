"""매주 한 번 실행: 수집 → AI 분석 → docs/data 저장.

실행: python -m pipeline.main
"""
import math
import os
import re
import sys
import time
import traceback
from datetime import datetime, timezone

import yaml

from . import ai, sources
from .store import Store

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STAGE_ORDER = {"unknown": 0, "new": 1, "rising": 2, "peak": 3, "fading": 4}


def log(msg):
    print(f"[joon-signal] {msg}", flush=True)


def _key(name):
    return re.sub(r"[^0-9a-z가-힣]+", "", (name or "").lower())


def merge_trends(found):
    """여러 출처에서 나온 같은 트렌드를 하나로 합친다."""
    by_key = {}
    for t in found:
        k = _key(t.get("name"))
        if not k:
            continue
        cur = by_key.get(k)
        src = {"name": t["source"], "url": t["url"], "stage": t.get("stage", "unknown")}
        if cur is None:
            item = {k2: t.get(k2, "") for k2 in ("name", "kind", "platform", "how", "audio", "length", "seen")}
            item.update({"key": k, "stage": t.get("stage") or "unknown",
                         "licensed": bool(t.get("licensed")), "sources": [src]})
            by_key[k] = item
            continue
        cur["sources"].append(src)
        cur["licensed"] = cur["licensed"] or bool(t.get("licensed"))
        for f in ("how", "audio", "length", "seen"):
            if not cur.get(f) and t.get(f):
                cur[f] = t[f]
        if cur.get("platform") != t.get("platform") and t.get("platform"):
            cur["platform"] = "both"
        # 출처마다 단계가 다르면 더 늦은 단계(끝물 쪽)를 보수적으로 쓴다
        if STAGE_ORDER.get(t.get("stage"), 0) > STAGE_ORDER.get(cur["stage"], 0):
            cur["stage"] = t["stage"]
    items = list(by_key.values())
    items.sort(key=lambda x: (-len(x["sources"]), STAGE_ORDER.get(x["stage"], 0) == 4, x["name"].lower()))
    return items


def run(config_path=None, joon_path=None, data_dir=None, today=None, pause=4):
    cfg = yaml.safe_load(open(config_path or os.path.join(ROOT, "config.yaml"), encoding="utf-8"))
    joon = yaml.safe_load(open(joon_path or os.path.join(ROOT, "joon.yaml"), encoding="utf-8"))
    store = Store(data_dir or os.path.join(ROOT, "docs", "data"))
    today = today or datetime.now(timezone.utc).date()
    iso = today.isocalendar()
    week_id = f"{iso[0]}-W{iso[1]:02d}"
    lang = cfg.get("ai", {}).get("output_language", "한국어")
    ai.set_models(cfg.get("ai", {}).get("models", ["gemini-2.5-flash"]))
    locales = cfg["news_locales"]
    status = {}
    has_ai = ai.available()
    used_model = None

    # 1) 숏폼 트렌드 정리 페이지 → AI가 트렌드 추출
    found = []
    for src in cfg.get("trend_pages", []):
        name = src["name"]
        url = src["url"].replace("{month}", today.strftime("%Y-%m"))
        try:
            text = sources.fetch_page(url)
            if not has_ai:
                status[f"page:{name}"] = {"ok": False, "error": "GEMINI_API_KEY가 없어 트렌드를 뽑지 못함"}
                continue
            data, used_model = ai.extract_trends(text, name, url, today.isoformat(), lang)
            # 모델이 {"items": [...]} 대신 목록만 돌려주는 경우도 받아 준다
            items = data if isinstance(data, list) else data.get("items", [])
            items = [it for it in items if isinstance(it, dict) and it.get("name")]
            for it in items:
                it.update({"source": name, "url": url})
            found += items
            status[f"page:{name}"] = {"ok": True, "count": len(items)}
            log(f"{name}: 트렌드 {len(items)}개")
            time.sleep(pause)
        except Exception as e:
            traceback.print_exc()
            status[f"page:{name}"] = {"ok": False, "error": str(e)[:300]}
    trends = merge_trends(found)

    # 2) 뉴스 (숏폼, AI 인플루언서)
    def news_block(label, queries):
        lists = []
        for q in queries:
            try:
                lists.append(sources.google_news(q["q"], locales[q["lang"]], lang=q["lang"]))
            except Exception as e:
                traceback.print_exc()
                status[f"news:{q['q']}"] = {"ok": False, "error": str(e)[:300]}
        items = sources.merge_news(lists, today)
        status[f"news:{label}"] = {"ok": bool(lists), "count": len(items)}
        return items

    shortform_news = news_block("숏폼", cfg.get("shortform_news", []))
    ai_news = news_block("AI 인플루언서", cfg.get("ai_influencer_news", []))

    # 3) 서울 시그널
    seoul = None
    ss = cfg.get("seoul_signal", {})
    try:
        seoul = sources.seoul_signal(ss["data_url"])
        status["seoul_signal"] = {"ok": True, "as_of": seoul.get("as_of")}
    except Exception as e:
        traceback.print_exc()
        status["seoul_signal"] = {"ok": False, "error": str(e)[:300]}

    # 4) AI 주간 기획
    weekly = store.load("weekly.json", [])
    recent_ideas = [i.get("title") for w in weekly[:3] if w.get("week") != week_id for i in w.get("ideas", [])]
    plan = {}
    if has_ai and (trends or shortform_news or ai_news or seoul):
        ctx = {
            "today": today.isoformat(),
            "shortform": {
                "trends": [{"key": t["key"], "name": t["name"], "kind": t.get("kind"), "stage": t.get("stage"),
                            "how": (t.get("how") or "")[:120], "audio": t.get("audio"),
                            "licensed": t.get("licensed")} for t in trends[:160]],
                "news": [{"title": h["title"], "lang": h["lang"], "date": h["date"]} for h in shortform_news[:20]],
            },
            "seoul_life": seoul,
            "ai_influencer_news": [{"id": h["id"], "title": h["title"], "source": h["source"],
                                    "lang": h["lang"], "date": h["date"]} for h in ai_news[:30]],
            "recent_ideas": recent_ideas,
        }
        try:
            plan, used_model = ai.weekly_plan(ctx, joon, lang)
            status["ai_plan"] = {"ok": True, "model": used_model}
        except Exception as e:
            traceback.print_exc()
            status["ai_plan"] = {"ok": False, "error": str(e)[:300]}
    elif not has_ai:
        status["ai_plan"] = {"ok": False, "error": "GEMINI_API_KEY가 설정되지 않음"}

    # 5) 합치기
    verdicts = {v.get("key"): v for v in plan.get("trends", [])}
    # joon.yaml의 banned_templates에 걸리는 트렌드는 AI 판정과 상관없이 패스로 고정한다
    banned = [b.lower() for b in joon.get("banned_templates", [])]
    for t in trends:
        hit = next((b for b in banned if b in t["name"].lower() or b in t["key"]), None)
        if hit:
            verdicts[t["key"]] = {"key": t["key"], "fit": "skip", "angle": "",
                                  "reason": f"준의 금지 템플릿('{hit}')에 해당해요. 커플 투샷·소프트런칭은 연애 투사 위험이 있어요."}
    for t in trends:
        v = verdicts.get(t["key"], {})
        t["fit"] = v.get("fit") if v.get("fit") in ("go", "adapt", "skip") else None
        t["reason"] = v.get("reason", "")
        t["angle"] = v.get("angle", "")
    cpc, rf = cfg.get("credits_per_clip", 28), cfg.get("retry_factor", 1.5)
    names = {t["key"]: t["name"] for t in trends}
    ideas = []
    for idea in plan.get("ideas", [])[:3]:
        # 템플릿을 트렌드 key로 답한 경우 원래 이름으로 바꾼다
        tpl = idea.get("template", "")
        idea["template"] = names.get(tpl) or names.get(_key(tpl)) or tpl
        # 패스(skip) 판정을 받은 트렌드로 짠 아이디어에는 경고를 붙인다
        v = verdicts.get(tpl) or verdicts.get(_key(idea["template"])) or {}
        if v.get("fit") == "skip":
            note = f"이 템플릿은 이번 주 '패스' 판정을 받았어요: {v.get('reason', '')}"
            idea["caution"] = (idea.get("caution", "") + " " + note).strip()
        # 단계 앞에 붙은 "1." 같은 번호는 대시보드가 붙이므로 뺀다
        idea["steps"] = [re.sub(r"^\s*\d+[.)]\s*", "", str(x)) for x in idea.get("steps", [])]
        try:
            clips = max(1, min(8, int(idea.get("clips", 3))))
        except (TypeError, ValueError):
            clips = 3
        idea["clips"] = clips
        idea["credits"] = clips * cpc
        idea["credits_with_retry"] = int(math.ceil(clips * cpc * rf))
        ideas.append(idea)
    flags = {f.get("id"): f.get("note", "") for f in plan.get("ai_influencers", {}).get("flags", [])}
    for h in ai_news:
        if h["id"] in flags:
            h["note"] = flags[h["id"]]

    report = {
        "week": week_id,
        "date": today.isoformat(),
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "model": used_model,
        "headline": plan.get("headline", ""),
        "summary": plan.get("summary", []),
        "ideas": ideas,
        "trends": trends,
        "shortform_news": shortform_news,
        "seoul": {"data": seoul, "note": plan.get("seoul", {}).get("note", ""),
                  "picks": plan.get("seoul", {}).get("picks", [])},
        "ai_influencers": {"summary": plan.get("ai_influencers", {}).get("summary", []), "news": ai_news},
    }
    prev = next((w for w in weekly if w.get("week") == week_id), None)
    if not ideas and prev and prev.get("ideas"):
        # AI 분석이 실패했으면 이번 주에 이미 만든 리포트를 지우지 않고 그대로 둔다
        log("AI 분석 실패: 이번 주 기존 리포트를 유지합니다")
        status["report"] = {"ok": False, "error": "AI 분석이 실패해 이번 주 기존 리포트를 유지했어요"}
        report = prev
    weekly = [report] + [w for w in weekly if w.get("week") != week_id]
    store.save("weekly.json", weekly[: cfg.get("keep_weeks", 12)])

    meta = {
        "project": cfg["project"],
        "last_run": datetime.now(timezone.utc).isoformat(timespec="minutes"),
        "seoul_dashboard": ss.get("dashboard_url", ""),
        "credits_per_clip": cpc,
        "retry_factor": rf,
        "sources": [{"name": s["name"], "url": s["url"]} for s in cfg.get("trend_pages", [])],
        "status": status,
    }
    store.save("meta.json", meta)
    log("완료: " + ", ".join(f"{k}={'OK' if v.get('ok') else '실패'}" for k, v in status.items()))
    any_trend = any(v.get("ok") for k, v in status.items() if k.startswith("page:"))
    return 0 if (any_trend or shortform_news or ai_news) else 1


if __name__ == "__main__":
    sys.exit(run())
