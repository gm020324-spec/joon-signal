"""Gemini로 트렌드 페이지를 읽고, 준에게 맞는지 판정하고, 에피소드를 짠다."""
import json
import os
import time

from . import net

API = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"


class GeminiError(RuntimeError):
    pass


def available():
    return bool(os.environ.get("GEMINI_API_KEY"))


def discover_models():
    """API 키로 쓸 수 있는 텍스트용 Flash 모델 목록 (최신 버전 우선)."""
    key = os.environ["GEMINI_API_KEY"]
    try:
        r = net.get("https://generativelanguage.googleapis.com/v1beta/models",
                    params={"key": key, "pageSize": 200}, retries=2)
    except RuntimeError:
        return []
    names = []
    for m in r.json().get("models", []):
        name = m.get("name", "").replace("models/", "")
        if ("generateContent" in m.get("supportedGenerationMethods", []) and "flash" in name
                and not any(x in name for x in ("image", "tts", "live", "audio", "embedding", "thinking", "exp"))):
            names.append(name)
    return sorted(names, reverse=True)


def _call(prompt, models):
    key = os.environ["GEMINI_API_KEY"]
    payload = {
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.4, "responseMimeType": "application/json"},
    }
    errors = []
    tried = set()
    queue = list(models)
    discovered = False
    while True:
        if not queue:
            if discovered:
                break
            discovered = True
            queue = [m for m in discover_models() if m not in tried][:4]
            if not queue:
                break
        model = queue.pop(0)
        tried.add(model)
        for attempt in range(3):
            try:
                r = net.post_json(API.format(model=model), payload,
                                  headers={"x-goog-api-key": key}, timeout=240)
            except Exception as e:  # 응답이 늦거나 연결이 끊기면 잠시 후 다시 시도
                if attempt < 2:
                    time.sleep(20 * (attempt + 1))
                    continue
                errors.append(f"{model}: 연결 오류 {str(e)[:80]}")
                break
            if r.status_code in (429, 500, 503):
                if attempt < 2:
                    time.sleep(20 * (attempt + 1))
                    continue
                errors.append(f"{model}: 일시적 오류(HTTP {r.status_code})")
                break
            if r.status_code == 404 or (r.status_code == 400 and "not found" in r.text.lower()):
                errors.append(f"{model}: 모델 없음")
                break
            if r.status_code != 200:
                errors.append(f"{model}: HTTP {r.status_code} {r.text[:200]}")
                break
            try:
                text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
                return json.loads(text), model
            except (KeyError, IndexError, json.JSONDecodeError) as e:
                errors.append(f"{model}: 응답 해석 실패 {e}")
                break
    raise GeminiError(" / ".join(errors) or "사용 가능한 모델 없음")




_models_cache = {"models": ["gemini-2.5-flash"]}


def set_models(models):
    _models_cache["models"] = list(models)


STAGES = "new(새로 등장) | rising(오르는 중) | peak(정점) | fading(끝물) | unknown(출처에 없음)"


def extract_trends(text, source_name, url, today, lang):
    """트렌드 정리 페이지 본문에서 트렌드 목록을 뽑는다. 원문 문장을 옮기지 않고 요약만 남긴다."""
    prompt = f"""너는 숏폼(틱톡·인스타그램 릴스) 트렌드를 정리하는 리서치 보조원이다.
아래는 '{source_name}' 페이지({url})의 본문이다. 오늘은 {today}이다.

할 일: 이 페이지가 소개하는 숏폼 트렌드(포맷, 챌린지, 음원)를 모두 뽑아라.
- 오늘 기준 대략 6주보다 오래된 트렌드(예: 지난 달 이전 섹션)는 빼라.
- 페이지에 없는 내용은 만들지 마라. 단계(stage)는 페이지가 말할 때만 채우고, 아니면 unknown.
- how는 영상 구조를 {lang} 한두 문장으로 직접 요약하라. 원문 문장을 그대로 옮기지 마라.
- audio는 쓰는 음원 이름(가수 포함). 음원이 정해지지 않았으면 빈 문자열.
- licensed는 페이지가 '비즈니스 계정은 확인 필요/라이선스 음원'이라고 하면 true.

stage 값: {STAGES}
kind 값: format(영상 형식·챌린지) | audio(음원 중심)
platform 값: tiktok | instagram | both

[본문]
{text}

JSON으로만 답하라:
{{"items": [{{"name": "트렌드 이름(원어)", "kind": "...", "platform": "...", "stage": "...",
  "how": "...", "audio": "...", "licensed": false, "length": "예: 8~15초 (없으면 빈 문자열)",
  "seen": "페이지에 표시된 날짜나 주차 (없으면 빈 문자열)"}}]}}"""
    return _call(prompt, _models_cache["models"])


def weekly_plan(context, joon, lang):
    """트렌드별 준 적합도 판정 + 서울 라이프 소재 + AI 인플루언서 요약 + 에피소드 3개."""
    prompt = f"""너는 AI 인플루언서 '준(Joon)'의 숏폼 기획을 돕는 PD다. 준의 컨셉은 '일상 공감 릴스'다. 패션도 서울도 주제가 아니라 준의 일상에 묻어나는 요소다.
아래 [준 설정]을 기준으로, [이번 주 데이터]를 보고 다음 주 기획을 짜라.
데이터에 없는 사실·숫자는 만들지 마라. 근거가 약하면 그렇다고 써라.

[준 설정]
{json.dumps(joon, ensure_ascii=False, indent=1)}

[이번 주 데이터]
{json.dumps(context, ensure_ascii=False, indent=1)}

할 일:
1. headline: 이번 주 숏폼 기획 관점의 한 문장 요약.
   summary: 핵심 3개 (각 한두 문장, 데이터 근거).
2. trends: shortform.trends의 모든 항목(key 그대로)을 하나도 빠짐없이 판정하라. reason과 angle은 짧게.
   fit = go(그대로 쓸 수 있음) | adapt(준에 맞게 바꾸면 가능) | skip(맞지 않음)
   reason: 판정 이유 한 문장. conflict_rules에 걸리면 어떤 충돌인지 써라.
   angle: go/adapt면 준이 어떻게 쓰면 되는지 한 문장 (skip이면 빈 문자열).
3. seoul: seoul_life 데이터(외국인 관심이 오르는 서울 키워드)에서 준의 일상 장면(출퇴근, 날씨, 동네, 카페, 편의점)의 배경으로 쓸 만한 것만 골라라. 서울 명소 소개가 되면 안 된다.
   note: 한두 문장. picks: 소재 최대 2개 [{{"keyword": "...", "idea": "준이 할 수 있는 한 장면"}}].
   K-pop·드라마처럼 준과 거리가 먼 키워드는 억지로 쓰지 마라.
4. ai_influencers: ai_influencer_news를 보고
   summary: 이번 주 AI 인플루언서 업계에서 준이 알아야 할 것 2~3개 (각 한 문장).
   flags: 준이 참고하거나 피해야 할 헤드라인 최대 4개 [{{"id": "헤드라인 id", "note": "왜 중요한지"}}].
5. ideas: 다음 주에 찍을 에피소드 정확히 3개.
   - template은 go/adapt 판정을 받은 트렌드나 '자체 시리즈'만 쓴다. skip 판정 트렌드는 절대 쓰지 마라.
   - 셋 중 최소 하나는 A. Everyday 축, 최소 하나는 With Her 또는 Friends & Home 축. 옷이 주제인 D 축은 3개 중 최대 하나.
   - 1차 타겟은 해외 2030. 주인공은 준의 상황이고 서울은 배경일 뿐이다. 배경을 다른 도시로 바꿔도 성립하는 아이디어만 쓰고, title과 last_line에 Seoul이나 지명을 넣지 마라.
   - conflict_rules를 어기는 연출(커플 투샷, 소프트런칭, 댄스, 립싱크)은 넣지 마라.
   - recent_ideas와 겹치지 않게.
   - 각 항목: axis(content_axes의 A~E 중 하나와 이름), title(영어 훅 한 줄), template(쓴 트렌드 이름 또는 '자체 시리즈'),
     joon_element(준 설정의 어느 부분), steps(15초 안의 컷 흐름 3~5단계, 각 짧게),
     last_line(마지막 자막, caption_style을 따름), clips(필요한 AI 영상 컷 수, 2~5),
     why_now(왜 이번 주인지 데이터 근거 한 문장), caution(주의할 점, 없으면 빈 문자열).

모든 설명은 {lang}로 (title과 last_line은 영어 중심). JSON으로만 답하라:
{{"headline": "...", "summary": ["..."],
 "trends": [{{"key": "...", "fit": "go|adapt|skip", "reason": "...", "angle": "..."}}],
 "seoul": {{"note": "...", "picks": [{{"keyword": "...", "idea": "..."}}]}},
 "ai_influencers": {{"summary": ["..."], "flags": [{{"id": "...", "note": "..."}}]}},
 "ideas": [{{"axis": "...", "title": "...", "template": "...", "joon_element": "...", "steps": ["..."],
   "last_line": "...", "clips": 3, "why_now": "...", "caution": "..."}}]}}"""
    return _call(prompt, _models_cache["models"])
