# 제미나이 무료 자동 업데이트 설정

보안사고 알리미는 GitHub Actions가 하루 두 번 국내 보안사고 기사를 모으고, **Gemini API 무료 티어**로 주요 사고만 골라 제안합니다. 유료 API, 검색 그라운딩, 결제 계정은 쓰지 않습니다.

기본값은 **미리보기(dry-run)** 입니다. 저장소 변수 `AUTO_PUBLISH` 를 `true` 로 바꾸기 전에는 `gh-pages` 와 공개 사이트가 바뀌지 않습니다.

## 1. 무료 Gemini 키 만들기

1. [Google AI Studio](https://aistudio.google.com/apikey) 에 로그인합니다.
2. **Create API key** 로 키를 만듭니다. 결제(빌링)를 연결하지 마세요. 결제를 연결하면 무료 티어가 아니라 유료 한도로 넘어갈 수 있습니다.
3. 키 문자열을 복사합니다. 저장소 파일, 이슈, PR, 채팅에 붙여 넣지 마세요.

기본 모델은 `gemini-3.5-flash-lite` 입니다. 가격표 기준 무료이며, Flash보다 하루 요청 한도가 넉넉합니다. 한 번 실행에 Gemini 요청은 보통 1회입니다. 한도에 걸리면 `gemini-3.8-flash` 로 한 번 더 시도합니다.

모델을 바꾸려면 저장소 **Variables** 에 `GEMINI_MODEL` 을 넣으면 됩니다. 예: `gemini-3.8-flash`.

## 2. GitHub 시크릿

저장소 `duros221/k-boansago` 에서:

1. **Settings → Secrets and variables → Actions**
2. **Secrets** 탭 → **New repository secret**
3. Name: `GEMINI_API_KEY`  
   Secret: AI Studio에서 복사한 키

이름이 다르면 파이프라인이 키를 찾지 못하고, 데이터를 바꾸지 않은 채 종료합니다.

## 3. 워크플로가 돌게 하기

예약 실행은 기본 브랜치 `main` 에 워크플로가 있어야 동작합니다. 이 PR을 `main` 에 병합한 뒤부터 매일 10:00, 18:00 KST 근처에 실행됩니다. GitHub 예약은 몇 분 늦을 수 있습니다.

바로 시험하려면 **Actions → 보안사고 자동 업데이트 → Run workflow** 를 누릅니다.

## 4. 미리보기 결과 보기

1. **Actions** 에서 해당 실행을 엽니다.
2. 작업 요약(Summary)에 한국어로 추가·수정 제안, 출처 링크, 보상 단서, 소스 성공/실패가 나옵니다.
3. 같은 실행의 **Artifacts** 에서 `incident-update-proposal` 을 받으면 `summary.md`, `proposed-incidents.json`, `gemini-proposal.json`, `collection.json` 을 볼 수 있습니다.
4. 작업 로그 끝에도 제안 JSON이 남습니다.

미리보기에서는 `gh-pages` 에 커밋하지 않습니다.

## 5. 자동 게시 켜기

제안을 확인한 뒤에만 켭니다.

1. **Settings → Secrets and variables → Actions → Variables**
2. **New repository variable**
3. Name: `AUTO_PUBLISH`  
   Value: `true`

이후 실행에서 검증(`scripts/validate.py`)을 통과한 변경만 `gh-pages` 에 커밋합니다. 변경이 없으면 커밋하지 않습니다. `GITHUB_TOKEN` 으로 올린 커밋은 Pages가 자동 빌드하지 않으므로, 워크플로가 Pages 빌드를 따로 요청합니다.

다시 미리보기만 하려면 `AUTO_PUBLISH` 를 `false` 로 바꾸거나 변수를 삭제합니다.

## 6. 건드리지 않는 것

- `data/compensation.json` 과 고정 외부 집계(KPI)는 자동으로 고치지 않습니다. 보상 단서는 요약에만 적습니다.
- 기존 사고는 삭제하지 않습니다.
- 한 실행에서 추가는 최대 5건, 수정은 최대 3건입니다.
