# 보안사고 알리미 업데이트 안내

이 사이트는 GitHub Pages(브랜치 `gh-pages`, 루트 `/`)로 배포됩니다. 빌드 단계는 없습니다. 사고·보상·마지막 업데이트 시각은 데이터 파일만 고치면 화면의 건수, 차트, 필터, 소개 문단의 사고 수, **지난 일주일간 발생한 보안사고** 섹션이 함께 바뀝니다.

## 파일이 있는 곳

| 파일 | 역할 |
| --- | --- |
| `data/incidents.json` | 주요 사고 표·규모 차트·유형 차트·필터·지난 일주일 하이라이트 |
| `data/compensation.json` | 보상 카드 |
| `data/site.json` | 마지막 업데이트 시각, 고정 외부 집계, 타임라인, 출처, 공급망 설명 |
| `data/config.js` | GoatCounter 사이트 코드 (`goatcounterCode`) |
| `scripts/validate.py` | 데이터 빠른 검증 |

PAGES News 403건·209건, 개인정보위 1,508건, 과징금 5,489억 원처럼 **외부에서 가져온 집계는 `data/site.json`의 고정 값**입니다. 사고를 추가해도 이 숫자는 자동으로 올라가지 않습니다. 새 공식 집계가 나왔을 때만 해당 값을 고치세요.

## 사고 추가·수정

1. `data/incidents.json` 배열에 객체를 넣거나 기존 객체를 고칩니다.
2. 필수 필드:
   - `id`: 고유 값. 예 `inc-2027-01-15-lotte`
   - `date`: 공개일 `YYYY-MM-DD` (2027년 1월 이후도 그대로)
   - `org`, `sector`, `type`, `scale`, `cause`, `follow`, `comp`, `compKind`, `src`, `srcLabel`
   - `size`: 정렬용 숫자. 인원·건수를 모르면 `null`
   - `type`은 다음 중 하나: `해킹`, `위탁·공급망`, `계정 도용`, `설정오류·노출`, `랜섬웨어`, `관리 부실(분실)`, `유출`, `해킹(랜섬웨어 추정)`
   - `compKind`는 `발표`, `없음`, `조건부·검토` 중 하나. 표의 “보상안을 발표한 곳만”은 `발표`만 셉니다.
3. 규모 상위 차트에 짧은 이름이 필요하면 `chartLabel`, `chartScale`을 넣습니다. 없으면 `org`와 `scale`을 씁니다.
4. 접근 통제 허점이 원인이면 `"accessControl": true`를 넣습니다.
5. 확인되지 않은 사실은 넣지 않습니다. 기존 사고 문구를 새로 쓰지 말고, 출처가 있는 내용만 고칩니다.
6. `data/site.json`의 `lastUpdated`를 이번 작업 시각으로 바꿉니다. 예: `2027-01-15T18:00:00+09:00`
7. 필요하면 `sources`에 기사 카드를 추가합니다. 클릭 이벤트 이름은 제목에서 자동으로 만들어집니다.
8. 아래 검증을 실행합니다.

```bash
python3 scripts/validate.py
```

기간 필터는 사고 `date`에서 연-월을 모아 만듭니다. 2026년과 2027년이 함께 있으면 `2027년 1월`처럼 연도가 붙고, 표의 공개일도 `2027/01/15`로 보입니다. 정렬은 ISO 날짜를 그대로 비교합니다.

**지난 일주일간 발생한 보안사고** 섹션은 `data/incidents.json`의 공개일(`date`)로 자동 계산합니다. 한국시간 오늘을 포함한 최근 7일이며, 연도가 바뀌어도 그대로 동작합니다. 사고를 추가·수정한 뒤 이 섹션을 따로 고칠 필요는 없습니다.

## 보상 프로그램 추가·수정

1. `data/compensation.json`에 객체를 넣거나 고칩니다.
2. 필수 필드:
   - `id`: 영문 소문자·숫자·하이픈. 예 `hitai`
   - `name`, `status`, `badge`, `benefit`, `how`, `deadlineText`
   - `deadline`: 신청·등록 마감일 `YYYY-MM-DD`. 기한이 없으면 `null`
   - `status`: `open`, `auto`, `done`, `closed`, `unknown`
   - `links`: `{ "kind": "primary"|"ghost", "href": "...", "label": "...", "claim": true|false }`
3. `claim: true`인 링크가 헤더가 아닌 보상 신청 클릭으로 집계됩니다. 새 프로그램을 넣어도 이벤트 이름은 `보상신청 · {name} · {label}`로 자동 생성됩니다.
4. `deadline`이 오늘(한국시간)보다 이전이면 카드에 **기한 지남**이 표시됩니다. `done`은 지급 완료로 유지합니다.
5. 타임라인에 올릴 기한은 `data/site.json`의 `timeline`에도 같은 날짜로 추가합니다.
   - `kind`: `open`(신청·혜택 기간), `pending`(지급 예정), `done`(지급 완료), `closed`(마감)
6. `lastUpdated`를 갱신하고 `python3 scripts/validate.py`를 실행합니다.

## 로컬에서 확인

JSON을 읽으려면 파일을 직접 열지 말고 간단한 서버를 띄웁니다.

```bash
python3 -m http.server 8080
```

브라우저에서 `http://127.0.0.1:8080/` 을 엽니다. 로컬 호스트에서는 GoatCounter로 실제 조회·클릭이 전송되지 않습니다.

## 하지 말 것

- 사고 수치나 보상 내용을 출처 없이 만들지 않습니다.
- GoatCounter API 키를 저장소에 넣지 않습니다.
- 통계 대시보드 주소를 사이트에 공개 링크로 넣지 않습니다.
- 외부 집계(KPI, 월별 PAGES News, 개인정보위 신고)를 사고 건수에 맞춰 자동 증가시키지 않습니다.
