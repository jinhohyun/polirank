# T-20261206-77 증적 — PoliRank 언어 토글·가중치 적용 `ReferenceError` 수리 + 모달 즉시 열기

- 저장소: GitHub `jinhohyun/polirank` (public)
- 베이스: `origin/main` @ `4394c0e` (PR #3 `perf/t66-first-paint-payload` **MERGED** 2026-12-06 13:18:56Z 확인 뒤 분기)
- 브랜치: `fix/t77-lang-render-modal`
- 바꾼 파일: `static/app.js`, `test_polirank.py`, 이 문서. **`app.py`·`static/index.html` 수정 0** · **배포 0** · **머지 0** · 유료 호출 0 · 새 패키지 0.
- 머지 순서: **PR #3(이미 머지됨) → 이 PR**

---

## §1. 등록 전 실측 재현 (카드 ①~⑩)

```bash
# ① 죽은 이름: 호출 2곳 · 정의 0곳 (수정 전 main)
git show 4394c0e:static/app.js | grep -n "filterAndRenderMembers"
#   136:    filterAndRenderMembers();
#   2528:                filterAndRenderMembers();
git show 4394c0e:static/app.js | grep -c "function filterAndRenderMembers"   # 0

# ② 언어 토글: updateUILabels() 뒤에 죽은 호출
git show 4394c0e:static/app.js | sed -n '130,137p'

# ③ 가중치 적용: closeCustomWeightModal() → 죽은 호출 → alert(...) 순서
git show 4394c0e:static/app.js | sed -n '2501,2532p'

# ④ 대체 함수 존재
git show 4394c0e:static/app.js | grep -n "function applyFiltersAndRender"     # 524

# ⑤⑥ 모달 표시가 함수 맨 끝(상세 await 뒤)
git show 4394c0e:static/app.js | sed -n '1149,1178p'

# ⑧ 테스트 러너 없음
ls package.json 2>/dev/null || echo "package.json 0"

# ⑨ PR #3 상태
gh pr view 3 -R jinhohyun/polirank --json state,mergedAt
#   {"state":"MERGED","mergedAt":"2026-12-06T13:18:56Z", ...}
```

실측 결과 요약(수정 전 `4394c0e`, PR #3 머지본):

| # | 실측 | 값 |
| --- | --- | --- |
| ① | `filterAndRenderMembers` 호출 | **2** (`:136`, `:2528`) |
| ② | 정의 | **0** → 호출 시 `ReferenceError` |
| ④ | 대체 함수 `applyFiltersAndRender` | `:524` 존재 |
| ⑤ | `openModal` 첫 줄 | `allMembers.find(...)` 뒤 바로 `await fetchMemberDetail(...)` — 모달 표시는 `renderMemberModal` 끝 |
| ⑧ | `test_polirank.py` | 기존 클래스 `TestPoliRankV3` **21건**(PR #3 이 +5) · JS 러너 0 |
| ⑨ | PR #3 | **MERGED** → 카드 §2-0-1 에 따라 `origin/main` 에서 분기 |

---

## §2. 전 / 후 (`static/app.js`)

### 2-1. 언어 토글 (`:130-137`)

```diff
     updateUILabels();
-    filterAndRenderMembers();
+    // 언어 변경/가중치 적용은 서버 재조회 없이 현재 목록을 다시 그린다(T-77)
+    applyFiltersAndRender();
```

### 2-2. 가중치 적용 (`applyCustomWeights`, `:2612`, 호출 `:2640`)

```diff
                 closeCustomWeightModal();
-                filterAndRenderMembers();
+                // 언어 변경/가중치 적용은 서버 재조회 없이 현재 목록을 다시 그린다(T-77)
+                applyFiltersAndRender();
                 alert('✨ 나만의 맞춤형 가중치가 즉시 적용되었습니다!');
```

새 함수 정의 0 — 카드 §2-1 대로 **기존 `applyFiltersAndRender()` 로 교체**만 했다(중복 구현 없음).

### 2-3. 모달 즉시 열기 (`openModal`)

```diff
 async function openModal(memberId) {
     const listMember = allMembers.find(m => m.id === memberId) || null;
     let member = memberDetailCache.get(memberId) || null;
     let detailUnavailable = false;

+    // (T-77) 클릭 즉시 반응: 상세 요청을 보내기 전에 목록 데이터로 모달을 연다.
+    const requestSeq = ++modalRequestSeq;
+    if (listMember && !member) {
+        fillModalFromListMember(listMember);
+        setModalDetailNotice('loading');
+        detailModal.classList.remove('hidden');
+        detailModal.setAttribute('aria-hidden', 'false');
+        document.body.style.overflow = 'hidden';
+    }
     if (!member) { ... await fetchMemberDetail(memberId) ... }
+    // 기다리는 사이 모달을 닫았거나 다른 의원을 열었으면 화면을 건드리지 않는다
+    if (requestSeq !== modalRequestSeq) return;
```

- `fillModalFromListMember()` 는 **목록 레코드에 있는 값만** 채운다: `modal-rank-badge`(목록의 `current_display_rank_text` 우선, 없으면 `${total_rank||1}위`) · `modal-member-name` · `modal-hanja-name` · `modal-age` · `modal-district` · `modal-committee` · `modal-total-score`(없으면 `…`) · `modal-tier-badge` · `modal-terms-badge` · `modal-quote` · `modal-party-badge`(배경색) · `modal-keywords` · 아바타(`avatar_url`).
- **가짜 기본값 0**: 목록에 없는 값(6축 바·14 팩트시트·최근 법안·최근 뉴스·보좌진 명단)은 비워 둔다. 상세 응답이 오면 기존 `renderMemberModal` 블록이 그대로 덮어쓴다(코드 이동 0, 재작성 0).
- 상세 대기 표시는 **1곳**: `modal-detail-notice` 컨테이너의 한 줄 `상세 정보를 불러오는 중…`. `index.html` 수정 금지(§2-0-2) 때문에 이 컨테이너는 **JS 로 만들어** 의원 개요 카드 바로 위에 `insertBefore` 한다.

### 2-4. 상세 실패 UI

```diff
     } catch (err) {
         console.error('Failed to load member detail', err);
         detailUnavailable = true;
         member = listMember ? { ...listMember } : null;
+        if (listMember) showToast('의원 정보를 불러오는 데 실패했습니다.', 'error');
     }
 ...
+    if (detailUnavailable) {
+        // 모달은 목록 데이터로 열어 둔 채, 1줄 오류 + '다시 시도'(openModal 재호출)를 그 자리에 둔다
+        retryBtn.textContent = '다시 시도';
+        retryBtn.onclick = () => openModal(memberId);
```

- 모달은 **열린 채 유지**되고, 오류 1줄 + `다시 시도` 버튼이 개요 카드 위에 나타난다.
- 기존 토스트 1줄도 유지된다(모달 밖에서도 보임).
- `closeModal()` 의 뒤로/닫기·스크롤 복원은 **수정 0**(`modalRequestSeq += 1` 한 줄만 추가 — 닫은 뒤 늦게 온 응답이 모달을 다시 열지 않게 하는 가드).

---

## §3. 테스트 증적

### 3-1. `node --check`

```
$ node --check static/app.js
rc=0
```

### 3-2. `python3 -m unittest test_polirank -v`

```
Ran 29 tests in 3.604s

OK
```

- 기존 `TestPoliRankV3` **21건 전건 PASS**(삭제·약화 0, PR #3 의 +5건 포함)
- 신규 `TestAppJsContract` **8건 PASS**(C1~C7 + 보조 C8), skip 0

```
test_c1_no_undefined_function_calls ... ok
test_c2_dead_function_name_is_gone ... ok
test_c3_toggle_language_rerenders_list ... ok
test_c4_apply_custom_weights_alerts_after_live_render ... ok
test_c5_contract_detects_the_legacy_bug ... ok
test_c6_modal_opens_before_detail_fetch ... ok
test_c7_modal_failure_keeps_modal_and_offers_retry ... ok
test_c8_detail_notice_is_created_in_js ... ok
```

### 3-3. 검출력 증거 — 같은 검사기로 **수정 전 원문**을 돌린 결과

```python
before = open('/tmp/app_before.js').read()   # = git show 4394c0e:static/app.js
after  = open('static/app.js').read()

_undefined_calls(before)  # ['filterAndRenderMembers']      ← 버그를 잡는다
before.count('filterAndRenderMembers')  # 2
_undefined_calls(after)   # []                              ← 수리 뒤 0건
after.count('filterAndRenderMembers')   # 0
```

`test_c5_contract_detects_the_legacy_bug` 는 이 검출력을 테스트 안에서 상시 보증한다(수정 전 두 함수 원문을 `LEGACY_APP_JS_SNIPPET` 으로 넣어 `filterAndRenderMembers` 가 undefined 호출로 검출되는지 확인).

### 3-4. 모달 동작 — DOM 스텁으로 실행한 결과 (자동 브라우저 테스트 아님·일회 검증)

저장소에 JS 러너가 없어(카드 §6) 새 패키지 없이 Node 표준 모듈(`vm`)과 최소 DOM 스텁으로 `openModal` 을 실제 실행해 확인했다. 스텁은 `fetch` 를 **응답 전 상태로 붙잡아** 두고 그 사이 모달 상태를 읽는다.

```
[1] fetch 호출 전 모달 열림: true | 이름: 테스트의원 | 점수: 88.4 | 안내: 상세 정보를 불러오는 중… | 대기 중 fetch 호출수: 1
[2] 성공 후 모달 열림: true | 안내 숨김: true | 언론언급: 🔥 언론 언급 4,321회
[3] 실패 시 모달 열림(요청 전): true | 요청 후 유지: true | 안내문: 상세 정보를 불러오지 못했습니다. / 다시 시도 | 다시 시도 버튼: true | onclick 있음: true
[4] 실패 토스트 표시: true
[5] 닫은 뒤 늦은 응답이 모달을 다시 열지 않음: true
```

---

## §4. 육안 체크리스트 (브라우저 확인은 사람 몫)

| # | 항목 | 결과 |
| --- | --- | --- |
| ⑴ | 카드 클릭 → 모달 즉시 열림(이름·정당·지역·점수·티어·어록·키워드 먼저) | **미검증(사람)** — 이 카드에서 배포 0 이고 Vercel 배포도 하지 않았다 |
| ⑵ | 언어 KO↔EN 토글 → 카드 본문까지 바뀜 | **미검증(사람)** — 정적 계약(C3)으로 호출 경로만 고정 |
| ⑶ | 가중치 적용 → 알림 + 순서 변경 | **미검증(사람)** — 정적 계약(C4)으로 순서만 고정 |

자동화로 대체한 부분: ⑴은 §3-4 의 `[1]`(fetch 응답 전 `hidden` 해제)과 C6, ⑵⑶은 C3·C4. 육안은 `pickle-1` 검수 또는 진호 님이 배포 후 확인할 몫으로 남긴다.

---

## §5. 남은 것 / 결정 필요

1. **배포 0** — 이 PR 은 머지하지 않았다. 라이브(`polirankmvp.vercel.app`)는 여전히 T-66 이전 빌드가 서빙 중이다. 반영 시점은 진호 님 결정.
2. **PR #3 은 이미 머지됨**(2026-12-06 13:18:56Z) → 이 PR 의 base 는 `main`, 머지 순서는 `PR #3 → 이 PR`.
3. **육안 3줄**은 위 §4 처럼 사람 확인 필요.
4. 카드 §2-3 C5 의 “수정 전 사본”은 PR 크기를 줄이려고 **두 함수 원문 발췌 상수**(`LEGACY_APP_JS_SNIPPET`)로 넣었고, 전문 검출력은 §3-3 의 `git show 4394c0e:static/app.js` 실행 결과로 남겼다. 전문 사본 파일을 PR 에 넣는 편이 낫다면 알려 주세요.
5. `member.media_mentions || 1200` 같은 기존 가짜 기본값은 카드 §6 대로 **손대지 않았다**(상세 렌더 블록 그대로).
