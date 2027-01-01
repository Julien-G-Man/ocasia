"""The Clash HTTP endpoints: who can see what, and the shape of the responses."""

from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.clash.models import ClashParticipant, ClashRoom

QUESTION = {"question": "Q", "options": ["a", "b"], "answer": "A"}


def make_user(name, **extra):
    return User.objects.create_user(username=name, email=f"{name}@example.com", password="pw-12345678", **extra)


def client_for(user=None):
    client = APIClient()
    if user:
        client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.get_or_create(user=user)[0].key}")
    return client


@override_settings(SECURE_SSL_REDIRECT=False, FRONTEND_URL="https://app.example")
class ClashViewTests(TestCase):
    def setUp(self):
        cache.clear()
        self.host = make_user("host")
        self.guest = make_user("guest")
        self.outsider = make_user("outsider")
        self.room = ClashRoom.objects.create(
            host=self.host, subject="Biology", questions=[QUESTION], num_questions=1
        )
        ClashParticipant.objects.create(room=self.room, user=self.host, display_name="host", is_host=True)
        self.url = f"/api/clash/{self.room.room_code}"

    def _finish(self):
        self.room.status = ClashRoom.FINISHED
        self.room.finished_at = timezone.now()
        self.room.save()
        ClashParticipant.objects.filter(room=self.room, user=self.host).update(
            score=1200, rank=1, answers=[{"q_idx": 0, "correct": True, "points": 1200}]
        )

    def _join(self, user, code=None):
        return client_for(user).post("/api/clash/join/", {"room_code": code or self.room.room_code}, format="json")

    def test_signing_in_is_required(self):
        for url in (f"{self.url}/", f"{self.url}/results/", "/api/clash/my/", "/api/clash/admin/"):
            with self.subTest(url=url):
                self.assertEqual(client_for().get(url).status_code, 401)

    def test_join_adds_a_player_once(self):
        first = self._join(self.guest, self.room.room_code.lower())
        again = self._join(self.guest)

        self.assertEqual((first.status_code, again.status_code), (200, 200))
        self.assertFalse(first.json()["is_host"])
        self.assertEqual(self.room.participants.count(), 2)

    def test_joins_and_refusals_are_logged_with_the_email(self):
        with self.assertLogs("apps.clash", "INFO") as logs:
            self._join(self.guest)
            self._join(self.guest, "NOPE00")

        self.assertIn(f"{self.room.room_code} joined by guest@example.com (2 players)", logs.output[0])
        self.assertIn("refused (404) for guest@example.com", logs.output[1])

    def test_join_refusals(self):
        self.assertEqual(self._join(self.guest, "NOPE00").status_code, 404)
        self.assertEqual(
            client_for(self.guest).post("/api/clash/join/", {}, format="json").json()["detail"],
            "Room code is required.",
        )
        self._finish()
        self.assertEqual(self._join(self.guest).json()["detail"], "This Clash has already ended.")

    def test_room_info_lists_players_without_answers(self):
        data = client_for(self.guest).get(f"{self.url}/").json()

        self.assertEqual(data["host_username"], "host")
        self.assertEqual([p["username"] for p in data["participants"]], ["host"])
        self.assertNotIn("questions", data)

    def test_results_and_detail_are_for_players_of_a_finished_clash(self):
        self.assertEqual(client_for(self.host).get(f"{self.url}/results/").status_code, 400)
        self._finish()
        for url in (f"{self.url}/results/", f"/api/clash/my/{self.room.room_code}/"):
            with self.subTest(url=url):
                self.assertEqual(client_for(self.outsider).get(url).status_code, 403)
                data = client_for(self.host).get(url).json()
                self.assertEqual(data["questions"], [QUESTION])
                self.assertEqual(data["my_answers"][0]["points"], 1200)

    def test_history_lists_own_finished_clashes(self):
        self._finish()

        mine = client_for(self.host).get("/api/clash/my/").json()["clashes"]

        self.assertEqual([(c["room_code"], c["rank"], c["player_count"]) for c in mine],
                         [(self.room.room_code, 1, 1)])
        self.assertEqual(client_for(self.outsider).get("/api/clash/my/").json()["clashes"], [])

    def test_admin_pages_are_for_staff(self):
        self._finish()
        staff = make_user("staff", is_staff=True)
        for url in ("/api/clash/admin/", f"/api/clash/admin/{self.room.room_code}/"):
            with self.subTest(url=url):
                self.assertEqual(client_for(self.host).get(url).status_code, 403)
                self.assertEqual(client_for(staff).get(url).status_code, 200)
        self.assertEqual(client_for(staff).get("/api/clash/admin/").json()["clashes"][0]["winner"]["score"], 1200)

    def test_share_preview_is_public_and_escaped(self):
        self.room.subject = "<b>Cells</b>"
        self.room.save()

        response = client_for().get(f"/clash/share/{self.room.room_code}/")

        body = response.content.decode()
        self.assertEqual(response.status_code, 200)
        self.assertIn("&lt;b&gt;Cells&lt;/b&gt;", body)
        self.assertIn(f'content="https://app.example/clash/share/{self.room.room_code}/"', body)
        self.assertIn("https://app.example/assets/clash-fist.jpg", body)

    def test_share_preview_answers_any_crawler_with_html(self):
        for accept in ("*/*", "text/html", "application/json", "image/*"):
            with self.subTest(accept=accept):
                response = client_for().get("/clash/share/NOPE00/", HTTP_ACCEPT=accept)
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response["Content-Type"].startswith("text/html"))
                self.assertIn("Join a Clash on Ocasia!", response.content.decode())
