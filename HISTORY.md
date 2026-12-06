# HISTORY — PoliRank 변경 이력

> 98_Pickle_Hub 신규 개발 원칙(카드·일자 단위 변경 이력 유지)에 따라 둔다.
> 버전 단위 릴리스 이력은 `RELEASE_NOTES.md`, 이 파일은 **카드 단위** 기록이다.
> 형식: 일자 · 카드 · 무엇을 바꿨는지 · 검증 · 배포 여부.

## 2026-12-06 · T-20261206-66 · 첫 화면 로딩 표시 + `/api/members` 경량화

- **목록 응답**: `GET /api/members` 에서 상세 전용 7필드(`weekly_stats_json`·`weekly_stats`·`recent_bills_json`·`recent_bills`·`recent_news_json`·`recent_news_items`·`recent_news_titles`)와 중복 원문 `*_json` 4개(`keywords_json`·`staff_*_json`)를 뺐다. **4,172,774B → 566,552B (-86.4%)**, `count` 299·정렬·정당/검색 필터·36장 페이징은 그대로.
- **모달**: 목록에서 빠진 섹션은 `GET /api/members/{id}` 1회로 채우고 회원별 캐시(재열기 요청 0). 상세 조회가 실패하면 해당 섹션만 `불러오지 못했습니다`로 두고 나머지는 목록 데이터로 보여준다.
- **첫 화면**: `총 0명 … 0명 표시 중` 하드코딩 제거 → 로딩 문구 + 스켈레톤 8장 + `aria-busy`. 실패 시 오류 문구 + `다시 시도`(재요청 중 비활성화), 요청 타임아웃 10초. 숨은 모달의 `박찬대`·`92.5` 등 인물 기본값 제거, 닫으면 인물 텍스트 0.
- **검증**: `test_polirank` **21/21**(기존 16 + 신규 5). Slow 4G 첫 카드 93.5s → 12.2s(로컬, 압축 없음).
- **DB·시드·스코어링 변경 0**. 배포 0(진호 님 승인 후 별도).
- 근거: `docs/EVIDENCE.md`, 캡처 `docs/evidence/`.
