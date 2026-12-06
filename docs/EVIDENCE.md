# EVIDENCE — T-20261206-66 PoliRank 첫 화면 로딩·경량화

- 카드: `T-20261206-66` (TRILEO 후속 1단계 A) · 담당 `pickle-3`
- 기준 커밋: `8f0ae8f` (2026-11-30) · 작업 커밋: 이 문서를 포함한 커밋(아래 §7)
- 측정 시각: 2026-12-06 20:2x~20:5x KST (로컬 uvicorn · 같은 네트워크)
- 배포: **0회**. 이 카드는 코드만 고치고 배포하지 않는다.

## 1. 한 줄 결과

목록 응답 **4,172,774B → 566,552B (-3,606,222B, -86.4%)**, 테스트 **16/16 → 21/21**(신규 5건), 첫 화면이 **"총 0명 … 0명 표시 중" 대신 로딩 문구 + 스켈레톤**으로 시작하고, 실패하면 **오류 문구 + `다시 시도`**가 뜬다. 숨은 모달의 `박찬대`·`92.5` 기본값은 **0건**.

## 2. 전/후 표 — 전송량

| 항목 | 개선 전 | 개선 후 | 비고 |
| --- | --- | --- | --- |
| `GET /api/members` (decoded) | **4,172,774B** | **566,552B** | -86.4% |
| `GET /api/members` (gzip -9) | 455,522B | **84,042B** | 배포 시 실제 전송량은 호스팅 압축 기준(전: 라이브 transfer 444,918B) |
| 응답 `count` / `len(members)` | 299 / 299 | **299 / 299** | 유지 |
| 응답 필드 수(1명) | 65 | **54** | 11개 제거 |
| `GET /api/members/{id}` (상세) | 14,775B(라이브) | 14,775B | 변경 없음 — 이 응답을 모달이 쓴다 |
| 목록 응답 시간(같은 네트워크 3회) | 1.850s / 0.476s / 0.645s (라이브) | 0.22~0.25s (로컬) | 네트워크 조건이 달라 참고값 |

### 2-1. 필드별 바이트(개선 전, 같은 DB 299명 실측)

| 필드 | 바이트 | 비중 |
| --- | --- | --- |
| `weekly_stats_json` | 948,016 | 28.7% |
| `weekly_stats` | 831,713 | 25.2% |
| `recent_bills_json` | 309,827 | 9.4% |
| `recent_bills` | 270,736 | 8.2% |
| `recent_news_json` | 209,754 | 6.4% |
| `recent_news_items` | 198,614 | 6.0% |
| `recent_news_titles` | 35,277 | 1.1% |
| **7개 소계** | **2,803,937** | **67.2%** |
| `keywords_json` | 15,304 | 0.5% |
| `staff_advisors_4th_json` | 13,341 | 0.4% |
| `staff_secretaries_5th_json` | 14,278 | 0.4% |
| `staff_assistants_6to9th_json` | 22,511 | 0.7% |
| **위 11개 합** | **2,869,371** | **68.8%** |
| 나머지(점수·티어·지역구·사진·keywords·staff_info 등) | 1,303,403 | 31.2% |

- 카드 등록 시 적힌 7개 합 `3,535,715B(84.7%)`와 위 표의 `2,803,937B(67.2%)`는 **집계 방법이 다르다**(전체 응답 바이트 `4,172,774B`는 양쪽 동일). 이 문서의 값은 응답 JSON을 필드 단위로 다시 세어 합한 값이고, **개선 후 실측 `566,552B`가 정본**이다.
- `weekly_stats_json`·`recent_bills_json`·`recent_news_json`은 파싱본(`weekly_stats`·`recent_bills`·`recent_news_items`/`titles`)과 **같은 내용이 두 번** 실려 있었다. 나머지 `*_json` 4개도 `keywords`·`staff_info` 파싱본과 중복이라 함께 뺐다(카드 §2-⑶ "남길 경우 중복은 0").

## 3. 전/후 표 — 첫 카드까지 걸린 시간 (Puppeteer, 1280×900, Slow 4G = 400kbps · 400ms RTT)

| 조건 | `/api/members` | 첫 36장 표시 |
| --- | --- | --- |
| 개선 전 · 로컬 uvicorn(압축 없음) | 4,173,074B · 84.2s | **93.5s** |
| 개선 후 · 로컬 uvicorn(압축 없음) | 566,852B · 11.6s | **12.2s** (2회차 14.6s) |
| 개선 전 · 라이브 `polirankmvp.vercel.app`(brotli) | 444,918B · 12.1s | **18.6s** |
| 개선 후 · 배포 시(추정) | gzip 84,042B | 약 3.5~4s (전송량 비례 추정 · **측정 아님**) |

- 로컬은 uvicorn이 gzip을 하지 않아 개선 전/후 모두 4.17MB·0.57MB가 **그대로** 전송된다. 같은 조건 비교이므로 위 93.5s → 12.2s가 이 카드의 실제 개선 폭이다.
- 라이브는 압축이 걸려 444KB만 전송됐고 18.6s였다. 배포 후에는 84KB(gzip) 수준이 되어 같은 회선에서 더 빨라질 것으로 **추정**되지만, 이 카드는 배포하지 않으므로 측정하지 않았다.

## 4. 테스트

```
python3 -m unittest test_polirank -v
Ran 21 tests in 2.185s
OK      (실패 0 · skip 0)
```

| 테스트 | 검증 내용 | 결과 |
| --- | --- | --- |
| `test_01`~`test_16` (기존) | 6대 축·아바타·정렬·상세·응원/댓글·보안 등 | **16/16 통과**(약화 0) |
| `test_17_api_members_list_omits_detail_only_fields` | 목록에 상세 7필드 + 중복 `*_json` 4필드 없음 / 카드·필터 필드는 유지 | PASS |
| `test_18_api_members_list_payload_under_800kb` | 목록 응답 `566,630B ≤ 800,000B` | PASS |
| `test_19_api_members_count_matches_members_length` | `count == len(members) == 299`, 정당 필터 응답도 동일 규칙 | PASS |
| `test_20_api_member_detail_sections_and_unknown_id_404` | 상세가 7섹션 반환(14,853B), 없는 id → 404 | PASS |
| `test_21_first_paint_html_has_no_zero_count_and_no_person_defaults` | `>0</strong>` 0건 · 로딩 문구/스켈레톤 8장/`aria-busy` 존재 · 모달 인물 기본값 0건 · app.js 회귀 마커 | PASS |

## 5. 화면 체크 (로컬 uvicorn + Chromium headless, 1280px)

| 확인 | 결과 | 캡처 |
| --- | --- | --- |
| 첫 페인트에 로딩 문구 또는 스켈레톤, "0명" 0 | 로딩 문구 `의원 목록을 불러오는 중…` + 스켈레톤 8장 + `aria-busy="true"`, `<strong>0</strong>` 0건 | `docs/evidence/t66-first-paint-loading.jpg` |
| 적재 후 `299명 중 36명 표시 중` + 카드 36장 | `총 299명의 국회의원 중 36명 표시 중`, 카드 36장, 로딩 문구 숨김 | `docs/evidence/t66-loaded-1280.jpg` |
| 필터 4케이스 | 정당 `더불어민주당` **161**(stats API 161과 일치) · 검색 `이재명` **3** · 정렬 `passed` 1~3위 서영교/김선교/이수진(서버 응답과 동일) · 정렬 `fandom` 1~3위 한준호/조경태/최혁진 | — |
| 모달 1케이스 | 14대 팩트시트 14칸·최근 법안 3건·최근 뉴스 2건이 상세 조회로 채워짐. 상세 요청 **첫 열기 1회, 같은 회원 재열기 0회** | `docs/evidence/t66-modal-detail-ok.jpg` |
| 상세 조회 차단 후 모달 | 목록 정보(이름·정당·점수·어록·보좌진)는 정상, **주간 통계·최근 법안·최근 뉴스 3섹션만** `불러오지 못했습니다` | `docs/evidence/t66-modal-detail-blocked.jpg` |
| 목록 오류 주입(`status:'error'`) | 카운터 `의원 목록을 불러오지 못했습니다`(0명 아님) + `다시 시도` 버튼, 재시도 성공 시 299명·36장 | `docs/evidence/t66-error-retry-1280.jpg` |
| 초기 DOM에 `박찬대`·`92.5` 0건 | 0건(모달 기본값 제거). 모달을 닫으면 다시 인물 텍스트 0 | — |

## 6. 변경 파일 (file:line)

| 파일 | 위치 | 변경 |
| --- | --- | --- |
| `app.py` | `86-101` | `LIST_RESPONSE_OMIT_FIELDS` 11개 정의(상세 7 + 중복 원문 `*_json` 4) |
| `app.py` | `420-421` | `list_members()` 가 응답 직전에 해당 필드를 `pop` (DB·시드 변경 0) |
| `static/index.html` | `281-286` | 카운터를 `0` 하드코딩 → 로딩 문구(`role="status"`, `aria-live`) + 응답 후에만 채우는 요약(`id="members-count-summary"`, 처음엔 `hidden`) |
| `static/index.html` | `290-329` | `#members-grid` 에 `aria-busy="true"` + 스켈레톤 카드 8장(`data-skeleton="1"`, 카드와 같은 `.member-card`·그리드 클래스) |
| `static/index.html` | `344` | `#detail-modal` 에 `aria-hidden="true"` |
| `static/index.html` | `345-546` | 모달 인물 기본값 제거: `박찬대`·`朴贊大`·`59세`·`인천 연수구갑`·`국회운영위원회`·`3,420회`·`92.5`·`S+ TIER`·`3선`·`더불어민주당`·`1위`·6개 지표 값/막대(90점·96.8%·85점·80점·88점·75점 → 빈 값/0%) |
| `static/app.js` | `8-9` | 목록·상세 요청 타임아웃 10초 |
| `static/app.js` | `158` | `memberDetailCache`(회원별 상세 응답 캐시) |
| `static/app.js` | `178` | 첫 응답 전 스켈레톤 마크업 보관(재시도 시 복원) |
| `static/app.js` | `276-384` | `fetchWithTimeout`(AbortController) · `setMembersLoadingState`/`Loaded`/`Error` · `retryLoadMembers` · `loadMembers()` 3분기(성공/비성공 status/예외·타임아웃) · 로딩 중 정렬·정당을 바꾸면 마지막 선택으로 **1회만** 더 조회(`pendingMembersReload`, 선택 유실 0) |
| `static/app.js` | `1137-1175` | `fetchMemberDetail` · `openModal` 이 캐시→상세 1회 조회→실패 시 목록 데이터로 폴백 |
| `static/app.js` | `1177-1273` | 기존 모달 렌더 본문을 `renderMemberModal(member, detailUnavailable)` 로 분리 |
| `static/app.js` | `1348-1393` | `closeModal` 이 `aria-hidden` 복원 + `clearModalContent()` 로 인물 텍스트·섹션 비움 |
| `static/app.js` | `1412`, `1471`, `1547` | `renderModalBills`·`renderModalFactSheet14`·`renderModalNews` 에 섹션 단위 `불러오지 못했습니다` 상태 |
| `static/app.js` | `984-990` | 응원 수 변경 시 상세 캐시도 동기화 |
| `test_polirank.py` | `902-1010` | 신규 5건(`test_17`~`test_21`) |
| `docs/EVIDENCE.md` | 신규 | 이 문서 |
| `docs/evidence/*.jpg` | 신규 6장 | 화면 캡처 |
| `HISTORY.md` | 신규 | 카드별 변경 이력(허브 신규 개발 원칙) |

## 7. 재현 방법

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt httpx2
python -m unittest test_polirank -v                 # 21/21
python -m uvicorn app:app --port 8000 &
curl -s -o /dev/null -w '%{size_download}\n' http://127.0.0.1:8000/api/members   # 566552
curl -s http://127.0.0.1:8000/api/members | python -c "import json,sys;d=json.load(sys.stdin);print(d['count'], len(d['members']))"
```

## 8. 배포 후 확인할 항목 (배포는 이 카드가 하지 않는다)

배포 직후 ① `curl -s -o /dev/null -w '%{size_download}' https://polirankmvp.vercel.app/api/members` 가 800,000B 이하 ② 첫 화면이 로딩 문구 → `299명 중 36명 표시 중` ③ 모달을 두 번 열어 네트워크 탭의 `/api/members/{id}` 요청이 1회인지 — 이 3개만 보면 된다.
