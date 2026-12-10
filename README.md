# 준 시그널

AI 인플루언서 '준(Joon)'의 숏폼을 기획할 때 볼 트렌드를 매주 모아 주는 대시보드입니다.
[서울 시그널](https://github.com/gm020324-spec/seoul-signal)과 같은 구조(GitHub 무료 자동 실행 + Gemini 분석 + 웹페이지)로 만들었어요.

## 무엇을 하나요

매주 월요일 아침 7시쯤 자동으로 실행돼요.

| 하는 일 | 데이터 출처 |
|---|---|
| 숏폼 포맷·음원 트렌드 수집 | 트렌드 정리 사이트(New Engen, SocialPilot, Later, Virlo)의 공개 페이지를 Gemini가 읽고 정리 |
| 숏폼 관련 뉴스 (영어·한국어, 최근 7일) | Google News RSS |
| 서울 라이프: 영어권의 서울 관심도 | 서울 시그널이 공개한 데이터 |
| AI 인플루언서 동향 (영어·한국어, 최근 7일) | Google News RSS |
| 트렌드마다 준에게 맞는지 판정 (그대로 / 바꿔서 / 패스) | Gemini + `joon.yaml`의 준 설정 |
| 다음 주 에피소드 3편 (컷 흐름, 마지막 자막, 예상 크레딧) | Gemini |

비용은 **0원**입니다 (GitHub 무료, Gemini 무료 사용량 안).

### 미리 알아 둘 한계

- 틱톡·인스타그램은 트렌드 음원·포맷을 무료로 가져올 공식 API가 없어요. 그래서 트렌드 정리 사이트의 글을 읽는 방식이고, 실시간보다 며칠 늦어요.
- 일부 사이트는 자동 접속을 막을 수 있어요. 막힌 사이트는 대시보드 맨 아래 **수집 상태**에 '실패'로 뜨고, 나머지 출처로 계속 돌아가요.
- 트렌드 페이지 원문은 저장하지 않아요. AI가 정리한 짧은 요약과 출처 링크만 남겨요.

---

## 설정 방법 (약 15분, 코딩 필요 없음)

서울 시그널을 설정할 때와 거의 같아요. Gemini 키는 서울 시그널에 쓴 것을 그대로 써도 돼요.

### 1단계. 저장소 만들기

1. https://github.com 에서 오른쪽 위 **+** → **New repository**
2. Repository name: `joon-signal`
3. **Public** 선택 (무료로 웹페이지를 공개하려면 Public이어야 해요)
4. **Create repository**

### 2단계. 파일 올리기

1. 받은 `joon-signal.zip`의 압축을 풉니다
2. 저장소 화면에서 **uploading an existing file** 링크를 누릅니다
3. 압축 푼 `joon-signal` 폴더 **안에 있는 것 전부**를 끌어다 놓습니다
   (`config.yaml`, `joon.yaml`, `docs`, `pipeline`, `requirements.txt`, `README.md`, `tests`, `.github`)
4. **Commit changes**

**맥 사용자 주의:** `.github` 폴더는 Finder에서 숨겨져 있어요. `Cmd + Shift + .` 을 누르면 보여요.

### 3단계. Gemini 키 등록

1. **Settings** → **Secrets and variables** → **Actions** → **New repository secret**
2. Name: `GEMINI_API_KEY`, Secret: 서울 시그널에 쓴 키 (또는 https://aistudio.google.com 에서 새로 받은 키)

### 4단계. 자동 실행 권한 켜기

**Settings** → **Actions** → **General** → 맨 아래 **Workflow permissions**를 **Read and write permissions**로 → **Save**

### 5단계. 첫 수집 실행

1. **Actions** 탭 → 왼쪽 **매주 트렌드 수집** → **Run workflow**
2. 3~5분 뒤 초록색 체크가 뜨면 성공이에요

### 6단계. 웹페이지 공개

1. **Settings** → **Pages** → Source: **Deploy from a branch** → Branch: **main**, 폴더: **/docs** → **Save**
2. 1~2분 뒤 `https://내아이디.github.io/joon-signal/` 에서 볼 수 있어요

이제 매주 월요일 아침 자동으로 업데이트돼요. 주중에 새로 보고 싶으면 5단계처럼 직접 실행하면 그 주 리포트가 새로 덮어써져요.

---

## 내 마음대로 바꾸기

GitHub에서 파일을 열고 연필(✏️) 아이콘으로 고친 뒤 **Commit changes**하면 다음 실행부터 반영돼요.

- **`joon.yaml`**: 준의 성격, 취향, 말버릇, 콘텐츠 비중, 피해야 할 트렌드 기준. 인물 설정이 바뀌면 여기를 고치세요. AI가 트렌드를 판정하고 에피소드를 짤 때 이 파일을 읽어요.
- **`config.yaml`**
  - `trend_pages`: 트렌드 정리 사이트 추가·삭제. 매주 트렌드 목록을 올리는 공개 페이지면 돼요
  - `shortform_news`, `ai_influencer_news`: 뉴스 검색어 (`lang: "ko"`는 한국어 뉴스)
  - `credits_per_clip`, `retry_factor`: 에피소드 카드에 나오는 Higgsfield 크레딧 계산 기준
  - `seoul_signal`: 서울 시그널 저장소 주소가 바뀌면 여기를 고치세요

## 대시보드 읽는 법

- **이번 주 에피소드 3편**: '브리프용 복사'를 누르면 JOON 에피소드 브리프 스킬에 붙일 글이 복사돼요. 크레딧은 '실수 없이 ~ 다시 만들기 포함' 범위예요.
- **숏폼 포맷·음원**: 그대로(초록) / 바꿔서(주황) / 패스(회색). '라이선스 음원' 표시는 협찬 편이나 비즈니스 계정에서 쓰기 전에 확인이 필요하다는 뜻이에요. 단계는 출처가 밝힌 것만 표시해요.
- **서울 라이프**: 서울 시그널의 최근 7일 관심 점유율과 급상승 키워드예요. 위키백과 조회수라 방문객 수가 아니라 관심의 상대적 크기예요.
- **지난 주 보기**: 오른쪽 위에서 주차를 고르면 최근 12주 리포트를 다시 볼 수 있어요.

## 자주 묻는 질문

**수집 상태에 트렌드 페이지가 '실패'로 떠요.**
그 사이트가 자동 접속을 막았거나 페이지 구조가 바뀐 거예요. 다른 출처는 그대로 돌아가요. 계속 실패하면 `config.yaml`의 `trend_pages`에서 그 줄을 지우거나 다른 사이트로 바꾸세요.

**에피소드가 안 나와요.**
수집 상태의 'AI 주간 기획'이 실패인지 보세요. 대부분 Gemini 키가 없거나 무료 사용량을 넘은 경우예요.

**테스트는 어떻게 돌려요?** (선택)
`python -m pytest tests`. 인터넷 없이 가짜 응답으로 전체 과정을 확인해요.
