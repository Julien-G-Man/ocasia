"""Answering and scoring in a live Clash."""

import asyncio
from unittest.mock import AsyncMock

from django.core.cache import cache
from django.test import TestCase

from apps.accounts.models import User
from apps.clash.consumers import ClashConsumer
from apps.clash.models import ClashParticipant, ClashRoom

QUESTION = {"question": "Q", "options": ["a", "b", "c", "d"], "answer": "A"}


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

    async def test_answers_sent_together_are_all_kept(self):
        host = await self.start_question()
        players = [self.consumer(user) for user in self.users]

        await asyncio.gather(*(self.answer(player) for player in players))
        await host._finish_game()

        told = sorted(player.send_json.await_args.args[0]["total_score"] for player in players)
        self.assertEqual(sorted(await self.scores()), told)
        self.assertGreater(told[0], 0)

    async def test_a_second_answer_to_the_same_question_is_ignored(self):
        host = await self.start_question()
        player = self.consumer(self.users[1])

        await asyncio.gather(self.answer(player, answer="B"), self.answer(player))
        await host._finish_game()

        player.send_json.assert_awaited_once()
