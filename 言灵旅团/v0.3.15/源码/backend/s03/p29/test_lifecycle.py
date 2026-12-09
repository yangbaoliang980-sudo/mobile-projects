import unittest

from battle_animation_player import BattleAnimationPlayer, BattleEvent, ConsumeStatus


class PlayerLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.player = BattleAnimationPlayer()
        self.snapshot = {"battle_id": "replay"}
        self.player.recover_from_snapshot(self.snapshot, 1, 1)

    def event(self, seq, epoch=1):
        return BattleEvent(seq, f"{epoch}:{seq}", "DAMAGE_APPLIED", "replay",
                           epoch, {"target_id": "foe", "hp_loss": 2, "target_rect": {}})

    def test_skipped_epoch_keeps_late_facts_then_next_epoch_animates(self):
        self.player.skip_epoch()
        self.assertEqual(self.player.consume(self.event(1)), ConsumeStatus.QUEUED)
        commands = self.player.drain()
        self.assertEqual([c.kind for c in commands], ["RESULT_LOG"])
        self.assertEqual(commands[0].data["hp_loss"], 2)
        self.player.skip_epoch()
        self.assertEqual(sum(c.kind == "CANCEL_DECORATION" for c in self.player.commands), 1)
        self.player.recover_from_snapshot(self.snapshot, 2, 2)
        self.assertEqual(self.player.consume(self.event(2, 2)), ConsumeStatus.QUEUED)
        self.assertEqual([c.kind for c in self.player.drain()], ["RESULT_LOG", "impact"])

    def test_invalid_typed_event_and_snapshot_leave_cursor_unchanged(self):
        self.assertEqual(self.player.consume(self.event(True)), ConsumeStatus.INVALID)
        self.assertEqual(self.player.consume(self.event(1, True)), ConsumeStatus.INVALID)
        for next_seq, epoch in [(True, 1), (1, False)]:
            with self.assertRaises(ValueError):
                self.player.recover_from_snapshot(self.snapshot, next_seq, epoch)
        self.assertEqual(self.player.last_seq, 0)
        self.assertEqual(self.player.queue, [])
