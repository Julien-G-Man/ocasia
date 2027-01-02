"""Answering and scoring in a live Clash."""

import asyncio
from unittest.mock import AsyncMock, patch

from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token

from apps.accounts.models import User
from apps.clash.consumers import ClashConsumer
from apps.clash.models import ClashParticipant, ClashRoom
from apps.dashboard.models import SystemSettings

QUESTION = {"question": "Q", "options": ["a", "b", "c", "d"], "answer": "A"}


@override_settings(SECURE_SSL_REDIRECT=False)
class GameTests(TestCase):
    def setUp(self):
        cache.clear()
        self.users = [
            User.objects.create_user(email=f"p{n}@example.com", username=f"player{n}") for n in range(8)
        ]
        self.room = ClashRoom.objects.create(
            host=self.users[0], subject="Biology", questions=[QUESTION] * 2,
            num_questions=2, time_per_question=20, status=ClashRoom.ACTIVE,
        )
        for user in self.users:
            ClashParticipant.objects.create(room=self.room, user=user, display_name=user.username)

    def consumer(self, user):
        consumer = ClashConsumer()
        consumer.user, consumer.room, consumer.room_code = user, self.room, self.room.room_code
        consumer.group_name = f"clash_{self.room.room_code}"
        consumer.channel_layer = AsyncMock()
        consumer.send_json = AsyncMock()
        return consumer

    async def start_question(self, idx=0):
        host = self.consumer(self.users[0])
        await host._init_game_state()
        await host._broadcast_question(idx)
        return host

    async def answer(self, consumer, idx=0, answer="A"):
        await consumer.handle_submit_answer({"question_index": idx, "answer": answer})

    async def scores(self):
        return [p.score async for p in ClashParticipant.objects.filter(room=self.room)]

    async def test_a_game_cannot_be_started_during_maintenance(self):
        await SystemSettings.objects.acreate(pk=1, maintenance_mode=True)
        await ClashRoom.objects.filter(pk=self.room.pk).aupdate(status=ClashRoom.WAITING)
        await ClashParticipant.objects.filter(user=self.users[0]).aupdate(is_host=True)

        await self.consumer(self.users[0]).handle_start_game()

        self.assertEqual((await ClashRoom.objects.aget(pk=self.room.pk)).status, ClashRoom.WAITING)

    async def test_answers_sent_together_are_all_kept(self):
        host = await self.start_question()
        players = [self.consumer(user) for user in self.users]

        await asyncio.gather(*(self.answer(player) for player in players))
        await host._finish_game()

        saved = await self.scores()
        self.assertEqual(len(saved), 8)
        self.assertGreater(min(saved), 0)

    async def test_a_second_answer_to_the_same_question_is_ignored(self):
        host = await self.start_question()
        player = self.consumer(self.users[1])

        await asyncio.gather(self.answer(player, answer="B"), self.answer(player))
        await host._finish_game()

        player.send_json.assert_awaited_once()

    async def test_no_points_once_the_answer_is_revealed(self):
        host = await self.start_question()
        await host._broadcast_question_end(await host._get_state(), 0)
        late = self.consumer(self.users[1])

        await self.answer(late)

        late.send_json.assert_not_awaited()

    async def test_no_answers_before_the_first_question(self):
        host = self.consumer(self.users[0])
        await host._init_game_state()

        await self.answer(host, idx=-1)

        host.send_json.assert_not_awaited()

    async def test_someone_who_never_joined_cannot_answer(self):
        await self.start_question()
        outsider = self.consumer(await User.objects.acreate(email="x@example.com", username="outsider"))

        await self.answer(outsider)

        outsider.send_json.assert_not_awaited()

    def test_answers_cannot_be_read_until_the_game_is_over(self):
        token = Token.objects.create(user=self.users[1])
        url = f"/api/clash/{self.room.room_code}/results/"

        def results():
            return self.client.get(url, HTTP_AUTHORIZATION=f"Token {token.key}")

        self.assertEqual(results().status_code, 400)
        ClashRoom.objects.filter(pk=self.room.pk).update(status=ClashRoom.FINISHED)
        self.assertEqual(results().status_code, 200)

    async def test_starting_twice_runs_one_game(self):
        await ClashRoom.objects.filter(pk=self.room.pk).aupdate(status=ClashRoom.WAITING)
        await ClashParticipant.objects.filter(room=self.room, user=self.users[0]).aupdate(is_host=True)
        taps = [self.consumer(self.users[0]) for _ in range(2)]

        with patch.object(ClashConsumer, "_game_loop", new_callable=AsyncMock) as game_loop:
            await asyncio.gather(*(tap.handle_start_game() for tap in taps))
            await taps[0].handle_start_game()

        game_loop.assert_called_once()
        for tap in taps:
            tap.send_json.assert_not_awaited()

    async def test_the_answer_is_not_given_away_before_the_reveal(self):
        host = await self.start_question()
        player = self.consumer(self.users[1])

        await self.answer(player)

        player.send_json.assert_awaited_once_with({"type": "answer_confirmed", "question_index": 0})
        await host._broadcast_question_end(await host._get_state(), 0)
        reveal = host.channel_layer.group_send.await_args.args[1]
        self.assertEqual(reveal["correct_answer"], "A")
        self.assertTrue(reveal["results"][str(self.users[1].id)]["correct"])
        self.assertGreater(reveal["results"][str(self.users[1].id)]["points"], 0)

