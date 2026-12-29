# 보안사고 알리미

국내 보안사고와 보상 프로그램을 정리한 공개 페이지입니다.

- 사이트: https://k-boansago.ovione.co.kr
- 호스팅: GitHub Pages (브랜치 `gh-pages`, 폴더 `/`)
- 빌드 없음. `index.html`이 사이트 루트입니다.

## 구성

- `index.html` — 페이지 뼈대. 제목, 부제, 소개, 오른쪽 위 **보상 신청** 버튼, canonical/og 태그를 유지합니다.
- `css/styles.css` — 승인된 원본과 같은 디자인
- `js/app.js` — 데이터로 건수, 차트, 필터, 표, 보상 카드를 그립니다
- `js/analytics.js` — GoatCounter 페이지뷰·클릭
- `data/incidents.json` — 사고 목록
- `data/compensation.json` — 보상 프로그램
- `data/site.json` — 마지막 업데이트(KST), 고정 외부 집계, 타임라인, 출처
- `data/config.js` — GoatCounter 사이트 코드
- `CNAME` — `k-boansago.ovione.co.kr`
- `.nojekyll` — GitHub Pages가 Jekyll 처리를 하지 않게 합니다

소개 문단의 사고 수, 규모·유형 차트, 기간·유형 필터, 표의 전체 건수, **지난 일주일간 발생한 보안사고** 섹션은 `data/incidents.json`에서 계산합니다. 월별 403/209건, 개인정보위 1,508건 같은 외부 집계는 `data/site.json`에 고정되어 있으며 사고를 추가해도 자동으로 늘지 않습니다.

날짜는 `YYYY-MM-DD`입니다. 2027년 이후 사고도 정렬, 타임라인, 기간 필터, 지난 일주일 하이라이트에 그대로 들어갑니다. 지난 일주일 섹션은 한국시간 오늘을 포함한 최근 7일의 공개일을 기준으로 하며, 연말·연초에도 날짜만 보고 계산합니다.

## 업데이트 방법

사고와 보상 프로그램을 넣고 고치는 절차는 [AGENTS.md](AGENTS.md)에 있습니다. 수정 후:

```bash
python3 scripts/validate.py
python3 -m http.server 8080
```

`http://127.0.0.1:8080/` 에서 확인합니다.

## GoatCounter

사이트 코드는 `data/config.js`의 `goatcounterCode` 한 값입니다. 현재 값은 `duros221`이며 대시보드는 소유자 계정에서만 봅니다. 저장소와 페이지에는 API 키나 통계 페이지 링크를 넣지 않습니다.

로컬(`localhost`, `127.0.0.1`, 파일로 연 페이지)에서는 집계 스크립트를 불러오지 않아 실제 계정으로 조회가 전송되지 않습니다. 운영 도메인에서만 페이지뷰와 아래 클릭을 보냅니다.

- 헤더 **보상 신청**
- 각 보상 신청 링크
- 표·출처·기사 링크

이벤트 이름은 `보상신청 · 헤더`, `보상신청 · 하이타이 · 신청하기`, `출처 · 롯데온 · 연합뉴스`처럼 항목 이름으로 붙습니다. 나중에 추가한 사고·보상·기사도 같은 규칙으로 이름이 생깁니다.

## GitHub Pages

저장소 Settings → Pages에서 Source를 **Deploy from a branch**, Branch `gh-pages`, folder `/ (root)` 로 두고 Custom domain에 `k-boansago.ovione.co.kr`를 넣으면 됩니다. DNS는 해당 호스트를 GitHub Pages로 연결해야 합니다.
