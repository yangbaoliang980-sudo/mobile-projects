"""P19 isolated training fixture. Scripted enemy always aims at the first living slot."""
import json
import threading

from native_fixture import NativeFixture, support


def first_living_ally(snapshot):
    return min(
        (unit for unit in snapshot["units"] if unit["side"] == "PLAYER" and unit["hp"] > 0),
        key=lambda unit: unit["slot"],
    )["unit_id"]


class TrainingEnemy:
    def propose(self, basis):
        return support.ScriptedEnemy(first_living_ally(basis.value)).propose(basis)


class GameFixture(NativeFixture):
    def __init__(self, battle_id="fixture:P19-battle"):
        self.lock = threading.RLock()
        self.context, self.recipe = support.inputs(battle_id=battle_id)
        initial = support.snapshot(self.context, self.recipe, ready=False, seed=2, enemy_hp=18)
        rules = support.rules_for(self.context)
        self.planner = support.DeckPlanner(self.context)
        adapter = support.P14DeckAdapter(self.planner, rules, rejection_type=support.CandidateRejected)
        self.core = support.BattleCore(
            support.message("BattleState", snapshot=initial.value, accepted_commands=[]),
            rules, stage_id="fixture:stage", profile_scope="fixture:profile",
            deck_planner=adapter, enemy_planner=TrainingEnemy(),
        )
        self.history = []
        self.user_submissions = []
        self._system("SYSTEM_START")
        self.catalog = json.loads(support.CATALOG_PATH.read_text(encoding="utf-8"))
        self.cards = {card["card_id"]: card for card in self.catalog["cards"]}
        self.effects = {effect["effect_id"]: effect for effect in self.catalog["effects"]}

    def read(self):
        frame = super().read()
        for intent in frame["context"]["intents"]:
            intent["target_ids"] = [first_living_ally(frame["snapshot"])]
        return frame
