"""
PoliRank v3.2 - 6대 핵심 축, 14대 실제 공공 팩트 지표, 재미 랭킹 격리 및 3중 중복 응원 방지 검증 테스트
"""
import os
import re
import sys
import tempfile
import unittest

CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
if CURRENT_DIR not in sys.path:
    sys.path.insert(0, CURRENT_DIR)

import database as db_module

# v3.5: 테스트가 저장소의 polirank.db를 건드리지 않도록 import 시점에 임시 DB로 전환하고,
# 운영자 계정은 환경변수로만 생성되므로 테스트용 비밀번호를 주입합니다.
_TEST_TMP_DIR = tempfile.TemporaryDirectory()
db_module.DB_PATH = os.path.join(_TEST_TMP_DIR.name, "test_polirank_import.db")
TEST_ADMIN_PASSWORD = "test_admin_pw_v35_local_only"
os.environ.setdefault("POLIRANK_ADMIN_PASSWORD", TEST_ADMIN_PASSWORD)

from database import init_db, get_all_members, get_connection
from seed_data import seed
from scoring import calculate_member_scores, calculate_fun_metrics
from avatar_generator import generate_caricature_svg
from starlette.testclient import TestClient
from app import app, COMMENT_RATE_LIMITS, FEEDBACK_RATE_LIMITS


class TestPoliRankV3(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls._orig_db_path = db_module.DB_PATH
        cls._tmp_dir = tempfile.TemporaryDirectory()
        cls._test_db_path = os.path.join(cls._tmp_dir.name, "test_polirank.db")
        db_module.DB_PATH = cls._test_db_path
        COMMENT_RATE_LIMITS.clear()
        FEEDBACK_RATE_LIMITS.clear()
        seed(preserve_user_data=False)
        cls.client = TestClient(app)

    @classmethod
    def tearDownClass(cls):
        try:
            cls.client.close()
        except Exception:
            pass
        db_module.DB_PATH = cls._orig_db_path
        cls._tmp_dir.cleanup()

    def test_01_v3_six_axes_and_quality_hierarchy(self):
        """v3.0 6대 핵심 축 가중치(30/20/15/15/12/8) 및 양치기 vs 실속협치 변별력 검증"""
        quality_member = {
            "committee_role": "chair",
            "weekly_stats": {
                "bills_proposed": 75,
                "passed_original": 4,
                "passed_amended": 3,
                "alt_incorporated": 25,
                "passage_efficiency": 52.0,
                "bipartisan_rate": 100.0,
                "bipartisan_cosponsor_share": 18.0,
                "avg_cosponsors": 13.5,
                "cosponsor_participations": 210,
                "policy_diversity": 6,
                "committee_count": 2,
                "has_special_duty": True,
                "special_duties": ["예산결산특별위원회"],
                "voting_rate": 100.0,
                "active_vote_ratio": 100.0,
                "committee_speech_count": 9,
                "seminar_hosted": True,
                "interpellation_count": 2,
                "media_mentions_top10": True,
            },
        }
        scores = calculate_member_scores(quality_member)
        for key in [
            "passed_score",
            "voting_score",
            "legislation_score",
            "bipartisan_score",
            "committee_score",
            "policy_score",
            "total_score",
            "tier",
        ]:
            self.assertIn(key, scores)
            if key != "tier":
                self.assertTrue(0 <= scores[key] <= 100, f"{key} out of range: {scores[key]}")

        # 가중치 공식 정합성 검증 (30% + 20% + 15% + 15% + 12% + 8% = 100%)
        expected_total = round(
            scores["passed_score"] * 0.30
            + scores["voting_score"] * 0.20
            + scores["legislation_score"] * 0.15
            + scores["bipartisan_score"] * 0.15
            + scores["committee_score"] * 0.12
            + scores["policy_score"] * 0.08,
            1,
        )
        self.assertAlmostEqual(scores["total_score"], expected_total, delta=0.2)

        # 양치기 쪼개기 발의(다량 발의 200건, 가결 0, 협치 0) vs 실속 협치 입법가 비교
        spam_member = {
            "committee_role": "member",
            "weekly_stats": {
                "bills_proposed": 200,
                "passed_original": 0,
                "passed_amended": 0,
                "alt_incorporated": 0,
                "passage_efficiency": 0.0,
                "bipartisan_rate": 0.0,
                "bipartisan_cosponsor_share": 0.0,
                "avg_cosponsors": 9.0,
                "cosponsor_participations": 30,
                "policy_diversity": 1,
                "committee_count": 1,
                "has_special_duty": False,
                "voting_rate": 70.0,
                "active_vote_ratio": 70.0,
                "committee_speech_count": 3,
            },
        }
        spam_scores = calculate_member_scores(spam_member)
        self.assertGreater(scores["total_score"], spam_scores["total_score"] + 25.0)
        print(
            f"[PASS] v3.0 Scoring Engine verified: Quality={scores['total_score']} ({scores['tier']}), Quantity-only={spam_scores['total_score']} ({spam_scores['tier']})"
        )

    def test_02_caricature_svg_generator_all_299(self):
        """299명 전원 성별/나이대/정당컬러/직책 핀 기반 캐리커쳐 SVG 생성 검증"""
        svg_park_senior = generate_caricature_svg("박지원", "더불어민주당", "#004EA2", gender="male", age=84)
        svg_park_junior = generate_caricature_svg("박지원", "더불어민주당", "#004EA2", gender="male", age=39)
        self.assertNotEqual(svg_park_senior, svg_park_junior)

        all_members = get_all_members()
        self.assertGreaterEqual(len(all_members), 290)
        for m in all_members:
            svg = generate_caricature_svg(
                name=m["name"],
                party=m["party"],
                party_color=m["party_color"],
                gender=m.get("gender"),
                age=m.get("age"),
                committee_role=m.get("committee_role"),
            )
            self.assertIn("<svg", svg)
            self.assertIn("</svg>", svg)
        print(f"[PASS] Caricature SVG Avatar generator verified for all {len(all_members)} members.")

    def test_03_api_root_methodology_and_stats(self):
        """메인 UI(v3.1 2그룹 분리/14대 팩트 시트), /methodology 전용 페이지 및 통계 API 검증"""
        res_root = self.client.get("/")
        self.assertEqual(res_root.status_code, 200)
        self.assertIn("PoliRank", res_root.text)
        self.assertIn('href="/methodology"', res_root.text)
        self.assertIn('data-group="core"', res_root.text)
        self.assertIn('data-group="fun"', res_root.text)
        self.assertIn('data-sort="fandom"', res_root.text)
        self.assertIn('data-sort="controversy"', res_root.text)
        self.assertIn('data-sort="hidden_gem"', res_root.text)
        self.assertIn("fun-mode-banner", res_root.text)
        self.assertIn("modal-fact-sheet-grid", res_root.text)
        self.assertIn("office-login-modal", res_root.text)
        self.assertIn("admin-issue-modal", res_root.text)
        self.assertIn("modal-office-notice-section", res_root.text)
        self.assertIn("dev-support-modal", res_root.text)
        self.assertIn("feedback-modal", res_root.text)
        self.assertIn("admin-tab-feedbacks", res_root.text)
        self.assertIn("admin-tab-devsupport", res_root.text)
        self.assertNotIn("polirank_admin_2026", res_root.text)

        res_meth_page = self.client.get("/methodology")
        self.assertEqual(res_meth_page.status_code, 200)
        self.assertIn("weightDonutChart", res_meth_page.text)
        self.assertIn("랭킹 보드로 돌아가기", res_meth_page.text)

        res_js = self.client.get("/static/app.js")
        self.assertEqual(res_js.status_code, 200)
        self.assertIn("renderModalFactSheet14", res_js.text)
        self.assertIn("renderModalNews", res_js.text)
        self.assertIn("submitOfficeLogin", res_js.text)
        self.assertIn("submitAdminIssueAccount", res_js.text)
        self.assertIn("submitOfficialReply", res_js.text)
        self.assertIn("openDevSupportModal", res_js.text)
        self.assertIn("submitFeedbackForm", res_js.text)
        self.assertIn("submitAdminDevSupport", res_js.text)
        self.assertNotIn("polirank_admin_2026", res_js.text)
        self.assertIn("loadMyCheers", res_js.text)
        self.assertIn("already_cheered", res_js.text)
        self.assertIn('loading="lazy"', res_js.text)
        self.assertIn("PAGE_SIZE = 36", res_js.text)

        res_meth = self.client.get("/api/scoring/methodology")
        self.assertEqual(res_meth.status_code, 200)
        meth = res_meth.json()
        self.assertEqual(meth["version"], "3.0")
        self.assertEqual(sum(w["weight"] for w in meth["weights"]), 100)

        res_stats = self.client.get("/api/stats/summary")
        self.assertEqual(res_stats.status_code, 200)
        data = res_stats.json()
        self.assertGreaterEqual(data["total_members"], 290)
        self.assertEqual(data["total_cheers"], 0)
        self.assertEqual(data["total_comments"], 0)
        self.assertEqual(data["party_counts"]["all"], data["total_members"])
        self.assertIn("last_updated_at", data)
        self.assertIn("update_schedule", data)
        print(f"[PASS] UI v3.2 Clean Zero State, /methodology & Stats API verified: {data['total_members']} members, cheers=0, comments=0.")

    def test_04_api_member_ranking_core_and_fun_sorts(self):
        """v3.1 본질 6대 축 + 재미 랭킹 3종(인기·논란·흙속의진주) 정렬 및 공동순위 검증"""
        for sort_key, attr in [
            ("total", "total_score"),
            ("passed", "passed_score"),
            ("voting", "voting_score"),
            ("legislation", "legislation_score"),
            ("bipartisan", "bipartisan_score"),
            ("committee", "committee_score"),
            ("policy", "policy_score"),
            ("fandom", "fandom_score"),
            ("controversy", "controversy_score"),
            ("hidden_gem", "hidden_gem_score"),
            ("cheer", "cheer_count"),
        ]:
            res = self.client.get(f"/api/members?sort_by={sort_key}")
            self.assertEqual(res.status_code, 200)
            members = res.json()["members"]
            self.assertGreaterEqual(len(members), 290)
            vals = [m[attr] for m in members]
            self.assertEqual(vals, sorted(vals, reverse=True), f"Sorting mismatch on {sort_key}")

        # 공동순위 검증
        top_res = self.client.get("/api/members?sort_by=total").json()["members"]
        for idx, m in enumerate(top_res):
            if idx > 0 and top_res[idx - 1]["total_score"] == m["total_score"]:
                self.assertEqual(m["rank"], top_res[idx - 1]["rank"])
                self.assertTrue(m["is_tied"])

        # 정당/검색 필터
        res_party = self.client.get("/api/members?party=더불어민주당")
        self.assertEqual(res_party.status_code, 200)
        self.assertTrue(all(m["party"] == "더불어민주당" for m in res_party.json()["members"]))

        res_etc = self.client.get("/api/members?party=무소속/기타")
        self.assertEqual(res_etc.status_code, 200)
        self.assertGreaterEqual(len(res_etc.json()["members"]), 1)

        print("[PASS] v3.1 Core 6-Axis & Fun 3-Ranking Sortings, Tied Ranking & Filters verified.")

    def test_05_api_member_detail_and_14_metrics(self):
        """의원 상세 6각 레이더 차트 및 14대 실제 공공 팩트 지표(fact_sheet_14) 검증"""
        res = self.client.get("/api/members")
        first_member_id = res.json()["members"][0]["id"]

        res_detail = self.client.get(f"/api/members/{first_member_id}")
        self.assertEqual(res_detail.status_code, 200)
        detail = res_detail.json()

        radar = detail.get("radar_chart")
        self.assertIsNotNone(radar)
        self.assertEqual(len(radar["labels"]), 6)
        self.assertIn("입법품질(30%)", radar["labels"])
        self.assertIn("초당적협치(15%)", radar["labels"])
        self.assertIn("위원회직무(12%)", radar["labels"])

        fs = detail.get("fact_sheet_14")
        self.assertIsNotNone(fs)
        required_14_keys = [
            "bills_proposed",
            "passed_original",
            "passed_amended",
            "alt_incorporated",
            "passage_efficiency",
            "bipartisan_rate",
            "bipartisan_cosponsor_share",
            "avg_cosponsors",
            "cosponsor_participations",
            "policy_diversity",
            "voting_rate",
            "active_vote_ratio",
            "committee_count",
            "has_special_duty",
            "speech_count",
            "media_mentions",
        ]
        for k in required_14_keys:
            self.assertIn(k, fs, f"Missing 14-metric key: {k}")

        # 재미 지표 및 뉴스 데이터 존재 확인
        for fk in ["fandom_score", "controversy_score", "hidden_gem_score", "news_30d_count", "recent_news_titles"]:
            self.assertIn(fk, detail)

        res_avatar = self.client.get(f"/api/members/{first_member_id}/avatar.svg")
        self.assertEqual(res_avatar.status_code, 200)
        self.assertEqual(res_avatar.headers["content-type"], "image/svg+xml")
        print(
            f"[PASS] Detail Radar, 14-Metric Fact Sheet & Fun Badges verified for: {detail['name']} ({detail['total_score']}점, 팬덤 {detail['fandom_score']})"
        )

    def test_06_cheer_comment_and_total_score_isolation(self):
        """실시간 응원/댓글 및 fandom_score 민감도가 total_score에 영향을 주지 않는 완전 격리 검증"""
        res = self.client.get("/api/members")
        member = res.json()["members"][0]
        member_id = member["id"]
        old_cheer = member["cheer_count"]
        old_total = member["total_score"]
        self.assertEqual(old_cheer, 0)

        # v3.2: 0표 / 1표 / 5표 / 10표 증가에 따른 fandom_score 체감 상승 검증
        sample_m = {"news_30d_count": 10, "media_mentions": 500}
        f0 = calculate_fun_metrics(sample_m, total_score=old_total, cheer_count=0)["fandom_score"]
        f1 = calculate_fun_metrics(sample_m, total_score=old_total, cheer_count=1)["fandom_score"]
        f5 = calculate_fun_metrics(sample_m, total_score=old_total, cheer_count=5)["fandom_score"]
        f10 = calculate_fun_metrics(sample_m, total_score=old_total, cheer_count=10)["fandom_score"]
        self.assertLess(f0, f1)
        self.assertLess(f1, f5)
        self.assertLess(f5, f10)

        fun_low = calculate_fun_metrics({"news_30d_count": 2, "media_mentions": 100}, total_score=old_total, cheer_count=0)
        fun_high = calculate_fun_metrics({"news_30d_count": 90, "controversy_news_count": 40, "media_mentions": 8000}, total_score=old_total, cheer_count=100)
        self.assertGreater(fun_high["fandom_score"], fun_low["fandom_score"])
        self.assertGreater(fun_high["controversy_score"], fun_low["controversy_score"])

        res_cheer = self.client.post(
            f"/api/members/{member_id}/cheer",
            headers={"User-Agent": "IsolationTest/1.0", "X-Forwarded-For": "192.0.2.10"},
        )
        self.assertEqual(res_cheer.status_code, 200)
        new_cheer = res_cheer.json()["cheer_count"]
        self.assertEqual(new_cheer, 1)

        res_comment = self.client.post(
            f"/api/members/{member_id}/comments",
            json={
                "author": "유권자 시민",
                "stance": "critique",
                "content": "재미 지표가 변동되어도 본질 의정 점수 total_score는 영향을 받지 않아야 합니다.",
            },
        )
        self.assertEqual(res_comment.status_code, 200)
        comment_id = res_comment.json()["comment"]["id"]
        self.assertIsNotNone(comment_id)

        after_detail = self.client.get(f"/api/members/{member_id}").json()
        self.assertEqual(after_detail["total_score"], old_total)
        self.assertGreater(after_detail["fandom_score"], member["fandom_score"])
        print(
            f"[PASS] Cheer, Comment & total_score Isolation verified (Cheer: {old_cheer}->{new_cheer}, fandom: {f0}->{f1}->{f5}->{f10}, total_score={old_total} unchanged)"
        )

    def test_07_duplicate_cheer_three_layer_guard(self):
        """1인 1의원 1회 중복 응원 방지 (HttpOnly 쿠키 + IP/UA 해시 + /api/my-cheers) 검증"""
        members = self.client.get("/api/members").json()["members"]
        target = members[2]
        mid = target["id"]
        self.assertEqual(target["cheer_count"], 0)

        # 1) 방문자 A 첫 조회 및 응원 -> 0 -> 1 성공 + HttpOnly 쿠키 발급
        headers_a = {"User-Agent": "Chrome-Visitor-A/120.0", "X-Forwarded-For": "203.0.113.10"}
        client_a = TestClient(app)
        my_before = client_a.get("/api/my-cheers", headers=headers_a)
        self.assertEqual(my_before.status_code, 200)
        self.assertNotIn(mid, my_before.json()["cheered_member_ids"])
        self.assertIn("polirank_vid", client_a.cookies)

        res_ok = client_a.post(f"/api/members/{mid}/cheer", headers=headers_a)
        self.assertEqual(res_ok.status_code, 200)
        self.assertEqual(res_ok.json()["status"], "success")
        self.assertEqual(res_ok.json()["cheer_count"], 1)

        my_after = client_a.get("/api/my-cheers", headers=headers_a)
        self.assertIn(mid, my_after.json()["cheered_member_ids"])

        # 2) 동일 쿠키로 연타 시 409 차단 및 카운트 유지
        res_dup_cookie = client_a.post(f"/api/members/{mid}/cheer", headers=headers_a)
        self.assertEqual(res_dup_cookie.status_code, 409)
        self.assertEqual(res_dup_cookie.json()["status"], "already_cheered")
        self.assertEqual(res_dup_cookie.json()["cheer_count"], 1)

        # 3) 쿠키 삭제 / 시크릿창 (새 TestClient, 동일 IP + 동일 UA) -> ip_ua_hash로 409 차단
        client_a_incognito = TestClient(app)
        my_incog = client_a_incognito.get("/api/my-cheers", headers=headers_a)
        self.assertIn(mid, my_incog.json()["cheered_member_ids"])
        res_dup_ipua = client_a_incognito.post(f"/api/members/{mid}/cheer", headers=headers_a)
        self.assertEqual(res_dup_ipua.status_code, 409)
        self.assertEqual(res_dup_ipua.json()["status"], "already_cheered")
        self.assertEqual(res_dup_ipua.json()["cheer_count"], 1)

        # 4) 동일 쿠키 유지 상태에서 IP/UA 헤더 변경 시도 -> cookie_hash로 409 차단
        res_spoof = client_a.post(
            f"/api/members/{mid}/cheer",
            headers={"User-Agent": "SpoofedBrowser/9.9", "X-Forwarded-For": "198.51.100.88"},
        )
        self.assertEqual(res_spoof.status_code, 409)
        self.assertEqual(res_spoof.json()["cheer_count"], 1)

        # 5) 실제 다른 IP + 다른 브라우저 방문자 B -> 정상 1 -> 2 증가 허용
        headers_b = {"User-Agent": "Safari-Visitor-B/17.0", "X-Forwarded-For": "203.0.113.99"}
        client_b = TestClient(app)
        my_b = client_b.get("/api/my-cheers", headers=headers_b)
        self.assertNotIn(mid, my_b.json()["cheered_member_ids"])
        res_b = client_b.post(f"/api/members/{mid}/cheer", headers=headers_b)
        self.assertEqual(res_b.status_code, 200)
        self.assertEqual(res_b.json()["status"], "success")
        self.assertEqual(res_b.json()["cheer_count"], 2)

        client_a.close()
        client_a_incognito.close()
        client_b.close()
        print(f"[PASS] 3-Layer Duplicate Cheer Prevention verified for {target['name']}: 0->1, same cookie 409, cleared cookie 409, IP/UA spoof 409, visitor B 1->2.")

    def test_08_office_auth_b2b_issue_official_reply_and_notice(self):
        """v3.3 운영자 B2B 의원실 계정 발급 · 인증 배지 · 권한 격리(401/403) · 계층형 공식 대댓글 및 공지 검증"""
        members = self.client.get("/api/members").json()["members"]
        self.assertTrue(all(int(m.get("is_verified_office", 0)) == 0 for m in members))

        target = next((m for m in members if m["name"] == "서영교"), members[0])
        other = next((m for m in members if m["id"] != target["id"]), members[1])
        target_id = target["id"]
        other_id = other["id"]

        # 1) 비로그인 상태에서 /api/office/me & admin 엔드포인트 차단 확인
        me_anon = self.client.get("/api/office/me")
        self.assertEqual(me_anon.status_code, 200)
        self.assertFalse(me_anon.json()["authenticated"])

        unauth_issue = self.client.post(
            "/api/admin/issue-office-account",
            json={"member_id": target_id, "username": "unauth_try", "password": "pw1234", "verify_now": True},
        )
        self.assertEqual(unauth_issue.status_code, 401)

        # 2) 운영자 로그인 & 의원실 계정 발급
        admin_client = TestClient(app)
        admin_pw = os.environ.get("POLIRANK_ADMIN_PASSWORD") or TEST_ADMIN_PASSWORD
        bad_login = admin_client.post("/api/office/login", json={"username": "admin", "password": "wrong_password"})
        self.assertEqual(bad_login.status_code, 401)

        res_admin_login = admin_client.post("/api/office/login", json={"username": "admin", "password": admin_pw})
        self.assertEqual(res_admin_login.status_code, 200)
        self.assertEqual(res_admin_login.json()["role"], "admin")
        self.assertIn("polirank_office_session", admin_client.cookies)

        res_issue = admin_client.post(
            "/api/admin/issue-office-account",
            json={
                "member_id": target_id,
                "username": "office_seoyg_test",
                "password": "office_pass_2026!",
                "verify_now": True,
            },
        )
        self.assertEqual(res_issue.status_code, 200)
        issued = res_issue.json()["account"]
        self.assertEqual(issued["member_id"], target_id)
        self.assertEqual(issued["is_verified_office"], 1)

        # 해시 미노출 확인 + toggle-verify 테스트
        res_acc_list = admin_client.get("/api/admin/office-accounts")
        self.assertEqual(res_acc_list.status_code, 200)
        self.assertNotIn("password_hash", str(res_acc_list.json()))

        res_tog_off = admin_client.post("/api/admin/toggle-verify", json={"member_id": target_id})
        self.assertEqual(res_tog_off.status_code, 200)
        self.assertEqual(res_tog_off.json()["is_verified_office"], 0)
        res_tog_on = admin_client.post("/api/admin/toggle-verify", json={"member_id": target_id})
        self.assertEqual(res_tog_on.status_code, 200)
        self.assertEqual(res_tog_on.json()["is_verified_office"], 1)

        # 3) 발급된 의원실 계정으로 로그인 & 관리자 API 접근 차단(403)
        office_client = TestClient(app)
        res_off_login = office_client.post(
            "/api/office/login",
            json={"username": "office_seoyg_test", "password": "office_pass_2026!"},
        )
        self.assertEqual(res_off_login.status_code, 200)
        self.assertEqual(res_off_login.json()["role"], "office")
        self.assertEqual(res_off_login.json()["member_id"], target_id)

        self.assertEqual(
            office_client.post(
                "/api/admin/issue-office-account",
                json={"member_id": other_id, "username": "hack", "password": "pw1234", "verify_now": True},
            ).status_code,
            403,
        )

        # 4) 일반 시민 댓글 작성 후 타 의원 페이지 공식 답변 차단(403) + 본인 의원 공식 대댓글 작성(200)
        res_citizen = self.client.post(
            f"/api/members/{target_id}/comments",
            headers={"User-Agent": "CitizenOfficeFlow/1.0", "X-Forwarded-For": "198.51.100.11"},
            json={"author": "지역 유권자", "stance": "proposal", "content": "지역 교통 개선 법안 일정이 궁금합니다."},
        )
        self.assertEqual(res_citizen.status_code, 200)
        parent_id = res_citizen.json()["comment"]["id"]

        res_citizen_other = self.client.post(
            f"/api/members/{other_id}/comments",
            headers={"User-Agent": "CitizenOtherFlow/1.0", "X-Forwarded-For": "198.51.100.12"},
            json={"author": "시민B", "stance": "cheer", "content": "응원합니다."},
        )
        other_parent_id = res_citizen_other.json()["comment"]["id"]

        # 비로그인 공식 대댓글 -> 401
        res_unauth_reply = TestClient(app).post(
            f"/api/members/{target_id}/comments",
            json={"content": "무단 공식 답변", "parent_id": parent_id, "is_official_reply": True},
        )
        self.assertEqual(res_unauth_reply.status_code, 401)

        # 타 의원 페이지에 공식 대댓글 시도 -> 403
        res_cross_reply = office_client.post(
            f"/api/members/{other_id}/comments",
            json={"content": "타 의원 답변 시도", "parent_id": other_parent_id, "is_official_reply": True},
        )
        self.assertEqual(res_cross_reply.status_code, 403)

        # 본인 의원 페이지 공식 대댓글 작성 -> 200 & 계층형 replies 반환 확인
        res_ok_reply = office_client.post(
            f"/api/members/{target_id}/comments",
            json={"content": "안녕하세요, 의원실입니다. 다음 주 상임위 소위에서 상정 논의 예정입니다.", "parent_id": parent_id, "is_official_reply": True},
        )
        self.assertEqual(res_ok_reply.status_code, 200)
        self.assertEqual(res_ok_reply.json()["comment"]["is_official_reply"], 1)

        res_tree = self.client.get(f"/api/members/{target_id}/comments").json()
        matched_parent = next((c for c in res_tree["comments"] if c["id"] == parent_id), None)
        self.assertIsNotNone(matched_parent)
        self.assertEqual(len(matched_parent["replies"]), 1)
        self.assertEqual(matched_parent["replies"][0]["is_official_reply"], 1)
        self.assertIn("의원실 공식", matched_parent["replies"][0]["official_badge_name"])

        # 5) 공식 의정 브리핑 등록 및 타 의원 수정 차단(403)
        res_cross_notice = office_client.post("/api/office/notice", json={"notice": "무단 수정", "member_id": other_id})
        self.assertEqual(res_cross_notice.status_code, 403)

        res_notice = office_client.post(
            "/api/office/notice",
            json={"notice": "제22대 국회 민생 입법 현황을 투명하게 공유드리겠습니다.", "member_id": target_id},
        )
        self.assertEqual(res_notice.status_code, 200)
        detail = self.client.get(f"/api/members/{target_id}").json()
        self.assertEqual(detail["is_verified_office"], 1)
        self.assertIn("민생 입법 현황", detail["office_notice"])

        admin_client.close()
        office_client.close()
        print(f"[PASS] v3.3 B2B Office Auth, Verification Badge, Cross-MP 403 Guard, Hierarchical Reply & Notice verified for {target['name']}.")

    def test_09_citizen_anonymous_comments_profanity_and_rate_limit(self):
        """무기명 시민 댓글 정상 등록, 유해어 차단(400) 및 15초 연속 도배 방지(429) 검증"""
        members = self.client.get("/api/members").json()["members"]
        target_id = members[3]["id"]
        headers_spam = {"User-Agent": "CitizenSpamTester/1.0", "X-Forwarded-For": "198.51.100.77"}

        res_first = self.client.post(
            f"/api/members/{target_id}/comments",
            headers=headers_spam,
            json={"author": "", "stance": "cheer", "content": "지역구 민생 법안 꼼꼼히 챙겨주세요!"},
        )
        self.assertEqual(res_first.status_code, 200)
        self.assertEqual(res_first.json()["comment"]["is_official_reply"], 0)
        self.assertEqual(res_first.json()["comment"]["author"], "익명 유권자")

        # 15초 이내 동일 IP+UA 연속 도배 -> 429 차단
        res_rapid = self.client.post(
            f"/api/members/{target_id}/comments",
            headers=headers_spam,
            json={"author": "도배러", "stance": "critique", "content": "연속 도배 테스트"},
        )
        self.assertEqual(res_rapid.status_code, 429)
        self.assertEqual(res_rapid.json()["status"], "rate_limited")

        # 심한 비속어 필터 -> 400 차단
        res_profane = self.client.post(
            f"/api/members/{target_id}/comments",
            headers={"User-Agent": "ProfanityTest/1.0", "X-Forwarded-For": "198.51.100.78"},
            json={"author": "시민", "stance": "critique", "content": "이런 씨발 같은 테스트"},
        )
        self.assertEqual(res_profane.status_code, 400)
        print("[PASS] Citizen Anonymous Comment, 15s Rate-Limit (429) & Profanity Filter (400) verified.")

    def test_10_unique_299_quotes_zero_duplicates(self):
        """v3.4 299명 전원 100% 고유 한마디(중복 제로) 및 문법 무결성 검증"""
        res = self.client.get("/api/members")
        self.assertEqual(res.status_code, 200)
        members = res.json()["members"]
        self.assertEqual(len(members), 299)
        quotes = [m.get("quote", "").strip() for m in members]
        self.assertTrue(all(len(q) >= 10 for q in quotes))
        self.assertEqual(len(set(quotes)), len(members), f"Duplicate quotes found: {len(quotes)} vs {len(set(quotes))}")
        self.assertFalse(any("에법" in q for q in quotes))
        print(f"[PASS] 299/299 Unique Quotes verified (100% unique, 0 duplicates).")

    def test_11_dev_support_and_user_feedback_workflow(self):
        """v3.4 개발자 후원 설정/조회, 유저 의견 보내기(400/429 포함) 및 관리자 전용 열람(401/403 차단) 검증"""
        # 1) 초기 dev-support 조회 (계좌/송금 미설정이어도 공통 후원링크는 항상 제공)
        res_dev0 = self.client.get("/api/dev-support")
        self.assertEqual(res_dev0.status_code, 200)
        body0 = res_dev0.json()
        # 2026-11-16: Buy Me a Coffee 공통 링크가 기본 제공되므로 is_configured 는 True
        self.assertTrue(body0["dev_buymeacoffee_url"].startswith("https://"))
        self.assertEqual(body0["dev_bank_info"], "")
        self.assertEqual(body0["dev_toss_link"], "")
        self.assertEqual(body0["dev_kakaopay_link"], "")
        self.assertTrue(body0["is_configured"])
        self.assertTrue(len(body0["dev_message"]) > 10)

        # 2) 비관리자 접근 차단 (401 / 403)
        self.assertEqual(self.client.get("/api/admin/feedbacks").status_code, 401)
        self.assertEqual(
            self.client.post("/api/admin/dev-support", json={"dev_bank_info": "hack"}).status_code,
            401,
        )
        office_client = TestClient(app)
        office_login = office_client.post(
            "/api/office/login",
            json={"username": "office_seoyg_test", "password": "office_pass_2026!"},
        )
        self.assertEqual(office_login.status_code, 200)
        self.assertEqual(office_client.get("/api/admin/feedbacks").status_code, 403)
        self.assertEqual(
            office_client.post("/api/admin/dev-support", json={"dev_bank_info": "hack"}).status_code,
            403,
        )
        office_client.close()

        # 3) 일반 유저 의견 접수 + 빈 내용(400) + 15초 도배 방지(429)
        fb_headers = {"User-Agent": "FeedbackClient/1.0", "X-Forwarded-For": "198.51.100.91"}
        res_empty = self.client.post(
            "/api/feedback",
            headers=fb_headers,
            json={"category": "제안", "content": "   "},
        )
        self.assertEqual(res_empty.status_code, 400)

        res_fb = self.client.post(
            "/api/feedback",
            headers=fb_headers,
            json={
                "category": "의원실·제휴문의",
                "author": "보좌관 K",
                "contact": "office@assembly.example",
                "content": "서영교 의원실 공식 계정 연동 시연 요청드립니다.",
            },
        )
        self.assertEqual(res_fb.status_code, 200)
        fb_id = res_fb.json()["feedback"]["id"]

        res_fb_spam = self.client.post(
            "/api/feedback",
            headers=fb_headers,
            json={"category": "기타", "content": "연속 도배 테스트"},
        )
        self.assertEqual(res_fb_spam.status_code, 429)

        # 4) 관리자 로그인 -> 의견 열람 & 확인완료 처리 + 개발자 후원 정보 실시간 업데이트
        admin_client = TestClient(app)
        admin_pw = os.environ.get("POLIRANK_ADMIN_PASSWORD") or TEST_ADMIN_PASSWORD
        self.assertEqual(
            admin_client.post("/api/office/login", json={"username": "admin", "password": admin_pw}).status_code,
            200,
        )

        res_list = admin_client.get("/api/admin/feedbacks")
        self.assertEqual(res_list.status_code, 200)
        self.assertGreaterEqual(res_list.json()["count"], 1)
        self.assertEqual(res_list.json()["feedbacks"][0]["id"], fb_id)

        res_chk = admin_client.post(f"/api/admin/feedbacks/{fb_id}/check")
        self.assertEqual(res_chk.status_code, 200)
        self.assertEqual(res_chk.json()["status"], "checked")

        # XSS javascript: URI 차단 확인
        res_bad_url = admin_client.post(
            "/api/admin/dev-support",
            json={"dev_bank_info": "카카오뱅크 3333", "dev_toss_link": "javascript:alert(1)"},
        )
        self.assertEqual(res_bad_url.status_code, 400)

        res_save_dev = admin_client.post(
            "/api/admin/dev-support",
            json={
                "dev_bank_info": "카카오뱅크 3333-01-9999999 (현진호)",
                "dev_toss_link": "https://toss.me/jinhopolirank",
                "dev_kakaopay_link": "https://qr.kakaopay.com/polirankdev",
                "dev_message": "응원 감사합니다! 더 정확한 입법 데이터로 보답하겠습니다.",
            },
        )
        self.assertEqual(res_save_dev.status_code, 200)
        self.assertTrue(res_save_dev.json()["is_configured"])

        res_dev1 = self.client.get("/api/dev-support").json()
        self.assertEqual(res_dev1["dev_bank_info"], "카카오뱅크 3333-01-9999999 (현진호)")
        self.assertEqual(res_dev1["dev_toss_link"], "https://toss.me/jinhopolirank")
        admin_client.close()
        print("[PASS] v3.4 Dev Support live config, XSS guard & Admin Feedback Inbox (401/403/429) verified.")

    def test_12_preserve_real_user_data_on_weekly_seed(self):
        """주간 자동 업데이트(seed preserve_user_data=True) 시 실제 유저 응원/댓글/의원실/후원/의견 100% 보존 검증"""
        conn = get_connection()
        before_cheers = conn.execute("SELECT COALESCE(SUM(cheer_count), 0) FROM members").fetchone()[0]
        before_comments = conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0]
        before_logs = conn.execute("SELECT COUNT(*) FROM cheer_logs").fetchone()[0]
        before_verified = conn.execute("SELECT COUNT(*) FROM members WHERE is_verified_office = 1").fetchone()[0]
        before_accounts = conn.execute("SELECT COUNT(*) FROM office_accounts").fetchone()[0]
        before_feedbacks = conn.execute("SELECT COUNT(*) FROM feedbacks").fetchone()[0]
        conn.close()

        self.assertGreater(before_cheers, 0)
        self.assertGreater(before_comments, 0)
        self.assertGreater(before_logs, 0)
        self.assertGreater(before_verified, 0)
        self.assertGreaterEqual(before_accounts, 2)
        self.assertGreaterEqual(before_feedbacks, 1)

        seed(preserve_user_data=True)

        conn = get_connection()
        after_cheers = conn.execute("SELECT COALESCE(SUM(cheer_count), 0) FROM members").fetchone()[0]
        after_comments = conn.execute("SELECT COUNT(*) FROM comments").fetchone()[0]
        after_logs = conn.execute("SELECT COUNT(*) FROM cheer_logs").fetchone()[0]
        after_verified = conn.execute("SELECT COUNT(*) FROM members WHERE is_verified_office = 1").fetchone()[0]
        after_accounts = conn.execute("SELECT COUNT(*) FROM office_accounts").fetchone()[0]
        after_feedbacks = conn.execute("SELECT COUNT(*) FROM feedbacks").fetchone()[0]
        conn.close()

        self.assertEqual(after_cheers, before_cheers)
        self.assertEqual(after_comments, before_comments)
        self.assertEqual(after_logs, before_logs)
        self.assertEqual(after_verified, before_verified)
        self.assertEqual(after_accounts, before_accounts)
        self.assertEqual(after_feedbacks, before_feedbacks)
        dev_after = self.client.get("/api/dev-support").json()
        self.assertEqual(dev_after["dev_bank_info"], "카카오뱅크 3333-01-9999999 (현진호)")
        print(f"[PASS] Weekly seed(preserve_user_data=True) lossless preservation verified: cheers={after_cheers}, comments={after_comments}, logs={after_logs}, verified={after_verified}, accounts={after_accounts}, feedbacks={after_feedbacks}")

    def test_13_member_staff_info(self):
        """국회의원 보좌진 정보(4급, 5급, 6~9급/인턴 및 총원) 수집/저장/API 검증"""
        members = get_all_members()
        self.assertGreater(len(members), 0)
        
        sample_mem = members[0]
        self.assertIn("staff_info", sample_mem)
        staff_info = sample_mem["staff_info"]
        self.assertIn("total_count", staff_info)
        self.assertIn("advisors_4th", staff_info)
        self.assertIn("secretaries_5th", staff_info)
        self.assertIn("assistants_6to9th", staff_info)
        
        res = self.client.get(f"/api/members/{sample_mem['id']}").json()
        self.assertIn("staff_info", res)
        self.assertEqual(res["staff_info"]["total_count"], staff_info["total_count"])
        print(f"[PASS] Staff info parsing & API verification passed. Sample ({sample_mem['name']}): {res['staff_info']}")

    def test_14_security_no_default_admin_and_no_fake_donation_accounts(self):
        """v3.5 보안 수정 검증: ① 하드코딩 기본 관리자 비밀번호·세션키 미사용 ② 임시(가짜) 후원계좌 미노출"""
        import hashlib
        import hmac
        import base64
        import json as json_module

        # 1) 공개 저장소에 노출된 구 기본 비밀번호로는 관리자 로그인 불가
        legacy_client = TestClient(app)
        legacy_login = legacy_client.post(
            "/api/office/login",
            json={"username": "admin", "password": "polirank_admin_2026!"},
        )
        self.assertEqual(legacy_login.status_code, 401)
        legacy_client.close()

        # 2) 구 기본값에서 파생한 서명키로 만든 위조 세션 쿠키는 관리자 API에서 거부
        forged_secret = hashlib.sha256(b"polirank_admin_2026!|polirank-v33-session-secret").hexdigest()
        payload = {
            "u": "admin",
            "r": "admin",
            "m": None,
            "o": "PoliRank 운영본부",
            "exp": 9999999999,
        }
        payload_b64 = base64.urlsafe_b64encode(
            json_module.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        ).decode("ascii")
        forged_sig = hmac.new(forged_secret.encode("utf-8"), payload_b64.encode("ascii"), hashlib.sha256).hexdigest()
        forged_client = TestClient(app)
        forged_client.cookies.set("polirank_office_session", f"{payload_b64}.{forged_sig}")
        self.assertEqual(forged_client.get("/api/admin/feedbacks").status_code, 401)
        self.assertEqual(forged_client.get("/api/admin/office-accounts").status_code, 401)
        forged_client.close()

        # 3) 소스에 가짜 후원계좌 생성 코드가 남아 있지 않음
        with open(os.path.join(CURRENT_DIR, "seed_data.py"), encoding="utf-8") as fp:
            seed_src = fp.read()
        self.assertNotIn("결정론적 공식 후원계좌", seed_src)
        self.assertNotIn("hashlib.md5", seed_src)

        # 4) 모든 의원의 후원계좌는 빈 값이며, API 응답에도 계좌 형태 문자열이 없음
        conn = get_connection()
        rows = conn.execute(
            "SELECT id, donation_account FROM members WHERE donation_account IS NOT NULL AND donation_account <> ''"
        ).fetchall()
        conn.close()
        self.assertEqual(len(rows), 0)

        members = self.client.get("/api/members").json()["members"]
        self.assertTrue(all(not (m.get("donation_account") or "").strip() for m in members))
        detail = self.client.get(f"/api/members/{members[0]['id']}").json()
        self.assertEqual((detail.get("donation_account") or "").strip(), "")

        # 5) 후원계좌가 없을 때 UI는 복사 버튼 대신 선관위 안내를 노출
        with open(os.path.join(CURRENT_DIR, "static", "app.js"), encoding="utf-8") as fp:
            app_js = fp.read()
        self.assertIn("function renderCardDonationButton", app_js)
        self.assertIn("https://give.go.kr", app_js)

        print("[PASS] v3.5 security: 기본 관리자 비밀번호/세션 위조 차단 & 가짜 후원계좌 0건 verified")

    def test_15_legacy_default_admin_row_gets_disabled(self):
        """구 기본 비밀번호 해시가 남은 DB를 열면 관리자 계정이 자동 비활성화되고, 환경변수 설정 시 새 비밀번호로 활성화"""
        import sqlite3

        env_backup = os.environ.pop("POLIRANK_ADMIN_PASSWORD", None)
        legacy_db = os.path.join(self._tmp_dir.name, "legacy_admin.db")
        db_path_backup = db_module.DB_PATH
        try:
            db_module.DB_PATH = legacy_db
            conn = sqlite3.connect(legacy_db)
            conn.row_factory = sqlite3.Row
            conn.execute(
                "CREATE TABLE office_accounts (id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT UNIQUE NOT NULL,"
                " password_hash TEXT NOT NULL, member_id TEXT, office_name TEXT NOT NULL, role TEXT DEFAULT 'office',"
                " is_active INTEGER DEFAULT 1, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)"
            )
            conn.execute(
                "INSERT INTO office_accounts (username, password_hash, member_id, office_name, role, is_active)"
                " VALUES ('admin', ?, NULL, 'PoliRank 운영본부', 'admin', 1)",
                (db_module.hash_password("polirank_admin_2026!"),),
            )
            conn.commit()
            conn.close()

            # 환경변수 미설정 → 구 기본 비밀번호 계정 자동 비활성화
            init_db()
            conn = sqlite3.connect(legacy_db)
            conn.row_factory = sqlite3.Row
            row = conn.execute("SELECT is_active FROM office_accounts WHERE username = 'admin'").fetchone()
            conn.close()
            self.assertEqual(int(row["is_active"]), 0)
            self.assertIsNone(db_module.authenticate_office_account("admin", "polirank_admin_2026!"))

            # 환경변수 설정 → 새 비밀번호로 재활성화
            os.environ["POLIRANK_ADMIN_PASSWORD"] = "brand_new_admin_pw_v35"
            init_db()
            self.assertIsNotNone(db_module.authenticate_office_account("admin", "brand_new_admin_pw_v35"))
            self.assertIsNone(db_module.authenticate_office_account("admin", "polirank_admin_2026!"))
        finally:
            db_module.DB_PATH = db_path_backup
            os.environ.pop("POLIRANK_ADMIN_PASSWORD", None)
            if env_backup is not None:
                os.environ["POLIRANK_ADMIN_PASSWORD"] = env_backup

        print("[PASS] v3.5 legacy default admin account disable/reactivate verified")

    def test_16_synthetic_donation_accounts_scrubbed_on_existing_db(self):
        """기존 DB에 남아 있던 임시(가짜) 후원계좌가 init_db 마이그레이션에서 모두 비워지는지 검증"""
        import shutil
        import sqlite3

        repo_db = os.path.join(CURRENT_DIR, "polirank.db")
        if not os.path.exists(repo_db):
            self.skipTest("polirank.db 없음")
        legacy_copy = os.path.join(self._tmp_dir.name, "legacy_donation.db")
        shutil.copy2(repo_db, legacy_copy)
        db_path_backup = db_module.DB_PATH
        try:
            db_module.DB_PATH = legacy_copy
            # 마이그레이션 전 상태 확인 (저장소 DB에는 가짜 계좌가 들어 있습니다)
            conn = sqlite3.connect(legacy_copy)
            before = conn.execute(
                "SELECT COUNT(*) FROM members WHERE donation_account IS NOT NULL AND donation_account <> ''"
            ).fetchone()[0]
            conn.close()

            init_db()

            conn = sqlite3.connect(legacy_copy)
            after_rows = conn.execute(
                "SELECT name, donation_account FROM members WHERE donation_account IS NOT NULL AND donation_account <> ''"
            ).fetchall()
            conn.close()
            self.assertEqual(after_rows, [])
            if before:
                print(f"[PASS] v3.5 donation scrub: 기존 DB의 가짜 후원계좌 {before}건을 빈 값으로 정리")
            else:
                print("[PASS] v3.5 donation scrub: 정리 대상 없음(이미 깨끗한 DB) verified")
        finally:
            db_module.DB_PATH = db_path_backup

    # ── T-20261206-66: 목록 응답 경량화 · 첫 화면 로딩 계약 ──────────────────────
    def test_17_api_members_list_omits_detail_only_fields(self):
        """목록 응답 계약: 상세 전용 7필드 + 중복 원문 *_json 4필드가 실리지 않는다."""
        res = self.client.get("/api/members")
        self.assertEqual(res.status_code, 200)
        payload = res.json()
        self.assertEqual(payload["status"], "success")

        detail_only = [
            "weekly_stats_json", "weekly_stats",
            "recent_bills_json", "recent_bills",
            "recent_news_json", "recent_news_items", "recent_news_titles",
            # 같은 내용이 두 번 실리지 않도록 원문 JSON 사본도 뺀다(파싱본 keywords·staff_info 만 유지).
            "keywords_json", "staff_advisors_4th_json",
            "staff_secretaries_5th_json", "staff_assistants_6to9th_json",
        ]
        for member in payload["members"]:
            for field in detail_only:
                self.assertNotIn(field, member, f"list payload still carries {field} ({member['id']})")
        # 목록이 실제로 쓰는 필드는 남아 있어야 한다(카드·필터·정렬).
        first = payload["members"][0]
        for field in ["id", "name", "party", "district", "total_score", "rank", "keywords", "staff_info", "avatar_url"]:
            self.assertIn(field, first)
        self.assertIsInstance(first["keywords"], list)
        self.assertIsInstance(first["staff_info"], dict)
        print(f"[PASS] list payload omits {len(detail_only)} detail-only fields, keeps card/filter fields.")

    def test_18_api_members_list_payload_under_800kb(self):
        """목록 응답 바이트가 800,000B 이하다(299명 시드 기준, 회귀 상한)."""
        res = self.client.get("/api/members")
        self.assertEqual(res.status_code, 200)
        size = len(res.content)
        self.assertLessEqual(size, 800_000, f"/api/members is {size}B (> 800,000B)")
        print(f"[PASS] /api/members payload = {size}B (<= 800,000B)")

    def test_19_api_members_count_matches_members_length(self):
        """count 가 299 이고 members 길이와 같다(필터 전 전체 목록)."""
        res = self.client.get("/api/members")
        payload = res.json()
        self.assertEqual(payload["count"], 299)
        self.assertEqual(payload["count"], len(payload["members"]))
        # 정당 필터를 걸어도 count 는 그 응답의 길이와 같다.
        res_party = self.client.get("/api/members?party=" + "더불어민주당")
        party_payload = res_party.json()
        self.assertEqual(party_payload["count"], len(party_payload["members"]))
        self.assertGreater(party_payload["count"], 0)
        print(f"[PASS] count == len(members) == 299 (party filter count={party_payload['count']}).")

    def test_20_api_member_detail_sections_and_unknown_id_404(self):
        """상세 응답이 7개 섹션을 돌려주고, 없는 id 는 404 다."""
        res = self.client.get("/api/members")
        member_id = res.json()["members"][0]["id"]

        detail_res = self.client.get(f"/api/members/{member_id}")
        self.assertEqual(detail_res.status_code, 200)
        detail = detail_res.json()
        for section in [
            "weekly_stats_json", "weekly_stats",
            "recent_bills_json", "recent_bills",
            "recent_news_json", "recent_news_items", "recent_news_titles",
        ]:
            self.assertIn(section, detail, f"detail payload is missing {section}")
        self.assertIsInstance(detail["weekly_stats"], dict)
        self.assertIsInstance(detail["recent_bills"], list)
        self.assertIsInstance(detail["recent_news_items"], list)
        self.assertIsInstance(detail["recent_news_titles"], list)
        self.assertGreater(len(detail["recent_news_titles"]), 0)

        missing = self.client.get("/api/members/does-not-exist-000")
        self.assertEqual(missing.status_code, 404)
        print(f"[PASS] detail sections present for {detail['name']} ({len(detail_res.content)}B), unknown id -> 404.")

    def test_21_first_paint_html_has_no_zero_count_and_no_person_defaults(self):
        """첫 화면 HTML: '0명' 확정 문구 0 · 로딩 문구·스켈레톤·aria-busy 존재 · 모달 인물 기본값 0."""
        res = self.client.get("/")
        self.assertEqual(res.status_code, 200)
        html = res.text

        # 1) 첫 페인트에 '0명'을 확정하는 <strong>0</strong> 이 없다.
        self.assertNotIn(">0</strong>", html)
        self.assertNotIn('id="filter-result-count" class="text-sky-600 dark:text-sky-400 font-bold">0<', html)

        # 2) 로딩 문구·스켈레톤·aria-busy 가 마크업에 있다.
        self.assertIn('id="members-count-status"', html)
        self.assertIn("의원 목록을 불러오는 중", html)
        self.assertIn('id="members-count-summary" class="hidden"', html)
        self.assertIn('aria-busy="true"', html)
        self.assertGreaterEqual(html.count('data-skeleton="1"'), 6)
        self.assertLessEqual(html.count('data-skeleton="1"'), 12)

        # 3) 숨은 상세 모달에 특정 인물 기본값이 남아 있지 않다.
        for person_text in ["박찬대", "朴贊大", "인천 연수구갑", "국회운영위원회", "3,420회", "92.5"]:
            self.assertNotIn(person_text, html, f"modal still hardcodes {person_text}")
        self.assertIn('id="detail-modal"', html)
        self.assertIn('aria-hidden="true"', html)

        # 4) app.js 에 로딩 3분기·재시도·타임아웃·회원별 상세 캐시가 있다(회귀 고정).
        js = self.client.get("/static/app.js").text
        for marker in ["members-retry-btn", "AbortController", "memberDetailCache", "setMembersErrorState", "fetchMemberDetail"]:
            self.assertIn(marker, js)
        print("[PASS] first paint HTML: loading copy + skeletons + aria-busy, no '0' counters, no person defaults.")



# ─────────────────────────────────────────────────────────────────────────────
# T-20261206-77: static/app.js 정적 계약 테스트
#   브라우저·웹서버 없이 파일 한 장만 읽는다(표준 라이브러리 re·os 만 사용, 새 의존성 0).
#   목적: ⑴ 정의 없는 함수 호출(ReferenceError) 재유입 차단 ⑵ 모달 즉시 열기 계약 고정.
# ─────────────────────────────────────────────────────────────────────────────

APP_JS_PATH = os.path.join(CURRENT_DIR, "static", "app.js")

# 브라우저·외부 런타임이 주는 전역 함수 이름. 여기 없고 app.js 안에 정의도 없는 이름을
# 호출하면 C1 이 실패한다. 카드 T-77 이 준 목록에, 현재 파일에서 실제로 쓰이는 전역
# (AbortController·Chart·Map·Set·Error·Boolean·String 등)을 실측해 더했다.
BROWSER_GLOBALS = frozenset({
    "document", "window", "navigator", "console", "fetch",
    "setTimeout", "setInterval", "clearTimeout", "clearInterval",
    "requestAnimationFrame", "cancelAnimationFrame",
    "alert", "confirm", "prompt",
    "localStorage", "sessionStorage",
    "JSON", "Object", "Array", "Math", "Number", "String", "Boolean", "Date",
    "Promise", "Map", "Set", "WeakMap", "Error", "URL", "URLSearchParams",
    "encodeURIComponent", "decodeURIComponent", "encodeURI", "decodeURI",
    "parseInt", "parseFloat", "isNaN", "isFinite",
    "crypto", "FileReader", "Blob", "FormData", "CustomEvent", "Event",
    "IntersectionObserver", "Image", "Audio", "AbortController",
    "Chart",  # Chart.js CDN 전역
})

JS_KEYWORDS = frozenset({
    "if", "for", "while", "switch", "catch", "return", "typeof", "new", "await",
    "delete", "throw", "in", "of", "do", "else", "try", "finally", "case", "void",
    "yield", "super", "this", "class", "const", "let", "var", "function",
    "instanceof", "with", "default", "export", "import",
})

# 정규식 리터럴이 시작될 수 있는 앞 글자('=' 뒤 '/.../' 등)
_REGEX_PREV_CHARS = "(,=:[!&|?{};+-*%~^<>"


def _skip_js_literal(source, i):
    """i 가 주석·문자열·템플릿·정규식의 시작이면 그 끝 다음 위치를 돌려준다. 아니면 -1."""
    n = len(source)
    ch = source[i]
    nxt = source[i + 1] if i + 1 < n else ""
    if ch == "/" and nxt == "/":
        while i < n and source[i] != "\n":
            i += 1
        return i
    if ch == "/" and nxt == "*":
        i += 2
        while i < n - 1 and not (source[i] == "*" and source[i + 1] == "/"):
            i += 1
        return min(i + 2, n)
    if ch in ("'", '"'):
        quote = ch
        i += 1
        while i < n:
            if source[i] == "\\":
                i += 2
                continue
            if source[i] == quote:
                return i + 1
            i += 1
        return n
    if ch == "`":
        i += 1
        while i < n:
            if source[i] == "\\":
                i += 2
                continue
            if source[i] == "`":
                return i + 1
            if source[i] == "$" and i + 1 < n and source[i + 1] == "{":
                # ${ ... } 안은 코드다 — 중첩 문자열·템플릿을 건너뛰며 짝 중괄호까지
                i += 2
                depth = 1
                while i < n and depth:
                    c = source[i]
                    if c in "/'\"`":
                        inner = _skip_js_literal(source, i)
                        if inner != -1:
                            i = inner
                            continue
                    if c == "{":
                        depth += 1
                    elif c == "}":
                        depth -= 1
                    i += 1
                continue
            i += 1
        return n
    if ch == "/":
        prev = ""
        j = i - 1
        while j >= 0 and source[j].isspace():
            j -= 1
        if j >= 0:
            prev = source[j]
        if prev == "" or prev in _REGEX_PREV_CHARS:
            i += 1
            in_class = False
            while i < n:
                if source[i] == "\\":
                    i += 2
                    continue
                if source[i] == "[":
                    in_class = True
                elif source[i] == "]":
                    in_class = False
                elif source[i] == "/" and not in_class:
                    i += 1
                    break
                i += 1
            while i < n and source[i].isalpha():
                i += 1
            return i
    return -1


def _blank_js_literals(source):
    """주석·문자열·템플릿의 '글자'를 지워 코드만 남긴 사본을 만든다.

    템플릿 리터럴의 ${...} 안쪽은 코드이므로 남긴다. 함수 이름 수집(C1)에만 쓴다.
    """
    out = []
    i, n = 0, len(source)
    while i < n:
        ch = source[i]
        if ch in "/'\"`":
            if ch == "`":
                i += 1
                while i < n:
                    if source[i] == "\\":
                        i += 2
                        continue
                    if source[i] == "`":
                        i += 1
                        break
                    if source[i] == "$" and i + 1 < n and source[i + 1] == "{":
                        depth = 1
                        k = i + 2
                        start = k
                        while k < n and depth:
                            c = source[k]
                            if c in "/'\"`":
                                inner = _skip_js_literal(source, k)
                                if inner != -1:
                                    k = inner
                                    continue
                            if c == "{":
                                depth += 1
                            elif c == "}":
                                depth -= 1
                            k += 1
                        out.append(" " + _blank_js_literals(source[start:k - 1]) + " ")
                        i = k
                        continue
                    i += 1
                out.append(" ")
                continue
            end = _skip_js_literal(source, i)
            if end == -1:
                out.append(ch)
                i += 1
                continue
            out.append(" ")
            i = end
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def _defined_names(code):
    names = set(re.findall(r"\bfunction\s+([A-Za-z_$][\w$]*)\s*\(", code))
    names |= set(re.findall(
        r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=\s*(?:async\s*)?(?:function\b|\()", code))
    names |= set(re.findall(r"\bclass\s+([A-Za-z_$][\w$]*)\b", code))
    return names


def _undefined_calls(source):
    """정의도 없고 브라우저 전역도 아닌 이름의 호출 목록(=ReferenceError 후보)."""
    code = _blank_js_literals(source)
    defined = _defined_names(code)
    called = set(re.findall(
        r"(?<![\w$.])(?<!function )([A-Za-z_$][\w$]*)\s*\(", code))
    return sorted(
        name for name in called
        if name not in defined and name not in BROWSER_GLOBALS and name not in JS_KEYWORDS
    )


def _function_body(source, name):
    """`function name(...) { ... }` 본문을 원문 그대로(문자열 포함) 잘라낸다."""
    match = re.search(r"\bfunction\s+" + re.escape(name) + r"\s*\(", source)
    if not match:
        return ""
    start = source.find("{", match.end())
    if start == -1:
        return ""
    depth = 0
    i = start
    n = len(source)
    while i < n:
        ch = source[i]
        if ch in "/'\"`":
            end = _skip_js_literal(source, i)
            if end != -1:
                i = end
                continue
        if ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return source[start + 1:i]
        i += 1
    return ""


# 수정 전(commit 4394c0e = 8f0ae8f + PR #3 머지) app.js 의 두 함수 원문.
# C5 는 "이 테스트가 실제 버그를 잡는가"를 스스로 증명하기 위해 이 사본을 넣어 본다.
LEGACY_APP_JS_SNIPPET = """
function toggleLanguage(lang) {
    currentLang = lang;
    localStorage.setItem('polirank_lang', lang);
    const select = document.getElementById('lang-select');
    if (select) select.value = lang;
    updateUILabels();
    filterAndRenderMembers();
}

async function applyCustomWeights() {
    try {
        const resp = await fetch('/api/custom-rankings');
        if (resp.ok) {
            closeCustomWeightModal();
            filterAndRenderMembers();
            alert('나만의 맞춤형 가중치가 즉시 적용되었습니다!');
        }
    } catch (err) {
        console.error('Custom ranking error', err);
    }
}
"""


class TestAppJsContract(unittest.TestCase):
    """static/app.js 정적 계약 — T-20261206-77(언어 토글·가중치 적용 ReferenceError, 모달 즉시 열기)."""

    @classmethod
    def setUpClass(cls):
        with open(APP_JS_PATH, encoding="utf-8") as fh:
            cls.source = fh.read()
        cls.open_modal_body = _function_body(cls.source, "openModal")

    # C1 ─ 정의 없는 호출 0건
    def test_c1_no_undefined_function_calls(self):
        unknown = _undefined_calls(self.source)
        self.assertEqual(
            unknown, [],
            "static/app.js 에 정의도 전역도 없는 함수 호출이 있다: " + ", ".join(unknown)
        )

    # C2 ─ 죽은 이름 0건
    def test_c2_dead_function_name_is_gone(self):
        self.assertNotIn("filterAndRenderMembers", self.source)

    # C3 ─ 언어 토글이 기존 렌더 함수를 부른다
    def test_c3_toggle_language_rerenders_list(self):
        body = _function_body(self.source, "toggleLanguage")
        self.assertTrue(body, "toggleLanguage 본문을 찾지 못했다")
        self.assertIn("applyFiltersAndRender()", body)
        self.assertNotIn("filterAndRenderMembers", body)

    # C4 ─ 가중치 적용이 '죽은 호출 → 알림' 순서가 아니다
    def test_c4_apply_custom_weights_alerts_after_live_render(self):
        body = _function_body(self.source, "applyCustomWeights")
        self.assertTrue(body, "applyCustomWeights 본문을 찾지 못했다")
        dead_at = body.find("filterAndRenderMembers")
        alert_at = body.find("alert(")
        self.assertFalse(
            dead_at != -1 and alert_at > dead_at,
            "가중치 적용이 죽은 함수 호출 뒤에 알림을 띄우는 구조로 되돌아갔다"
        )
        self.assertIn("applyFiltersAndRender()", body)
        self.assertGreaterEqual(alert_at, 0)

    # C5 ─ 검출력: 수정 전 원문을 넣으면 C1 이 실패해야 한다
    def test_c5_contract_detects_the_legacy_bug(self):
        legacy_unknown = _undefined_calls(LEGACY_APP_JS_SNIPPET)
        self.assertIn(
            "filterAndRenderMembers", legacy_unknown,
            "정적 계약이 수정 전 app.js 의 ReferenceError 를 잡지 못한다(테스트 무력)"
        )
        # 같은 사본이 현재 파일에는 남아 있지 않다.
        self.assertNotIn("filterAndRenderMembers", self.source)

    # C6 ─ 목록 데이터로 모달을 먼저 연다(상세 fetch 보다 앞)
    def test_c6_modal_opens_before_detail_fetch(self):
        body = self.open_modal_body
        self.assertTrue(body, "openModal 본문을 찾지 못했다")
        open_at = body.find("detailModal.classList.remove('hidden')")
        fetch_at = body.find("fetchMemberDetail(")
        if fetch_at == -1:
            fetch_at = body.find("fetch(")
        self.assertGreaterEqual(open_at, 0, "openModal 이 모달을 여는 코드가 없다")
        self.assertGreaterEqual(fetch_at, 0, "openModal 이 상세를 요청하지 않는다")
        self.assertLess(open_at, fetch_at, "모달이 상세 응답 뒤에 열린다(즉시 열기 계약 위반)")
        # 목록 레코드를 먼저 찾고, 그 값으로 개요를 채운다.
        self.assertIn("allMembers.find", body)
        self.assertIn("fillModalFromListMember(", body)

    # C7 ─ 상세 실패 시 모달은 열린 채 '다시 시도'
    def test_c7_modal_failure_keeps_modal_and_offers_retry(self):
        body = self.open_modal_body
        self.assertIn("다시 시도", body)
        self.assertIn("openModal(", body)
        self.assertIn("의원 정보를 불러오는 데 실패했습니다.", body)  # 기존 토스트 유지
        self.assertIn("detailUnavailable", body)

    # 보조 계약: 모달 하단 오류 안내는 index.html 을 고치지 않고 JS 로 만든다
    def test_c8_detail_notice_is_created_in_js(self):
        self.assertIn("modal-detail-notice", self.source)
        self.assertIn("ensureModalDetailNotice", self.source)
        with open(os.path.join(CURRENT_DIR, "static", "index.html"), encoding="utf-8") as fh:
            html = fh.read()
        self.assertNotIn("modal-detail-notice", html)


if __name__ == "__main__":
    unittest.main()
