"""First-chapter amounts shared by card previews and P14 transactions."""
from dataclasses import replace
from upstream.P14.battle_core.resolver import Transaction
from boss_transaction import BossTransaction

CONDITIONS = {
    'MOCK_P03_CARD_A_EDGE': '敌人生命≤1/3，伤害+3',
    'MOCK_P03_CARD_B_WALL': '目标本回合被点名攻击，护盾+4',
    'MOCK_P03_CARD_C_MEND': '生命≤50%：额外恢复5',
}

def signature_bonus(card,target,marked):
    if card.endswith('_A_EDGE') and target['hp'] * 3 <= target['max_hp']:
        return 3
    if card.endswith('_B_WALL') and target['unit_id'] in marked:
        return 4
    if card.endswith('_C_MEND') and target['hp'] * 2 <= target['max_hp']:
        return 5
    return 0

def effect_amount(card, kind, base, target, snapshot, marked, opening):
    amount = base + signature_bonus(card,target,marked)
    if kind == 'DAMAGE' and target['side'] == 'ENEMY' and snapshot['boss_states']:
        phase = snapshot['boss_states'][0]['current_phase_id']
        if phase.endswith('_1') and snapshot['turn_number'] % 2:
            amount = max(0, amount - 2)
        if phase.endswith('_2') and opening:
            amount += 2
    return amount

class TacticalEffects:
    def root_effects(self, source, action, targets):
        if self.units[source]['side'] != 'PLAYER':
            return super().root_effects(source, action, targets)
        for effect in sorted(action.effects, key=lambda item:item.effect_index):
            for target in targets:
                amount=effect_amount(action.action_id,effect.kind,effect.amount,self.units[target],
                                     self.s,self.enemy.marked,self.enemy.opening)
                self.effect(source,target,replace(effect,amount=amount))
        self.drain()

class NormalTactics(TacticalEffects, Transaction):
    def root_effects(self, source, action, targets):
        if self.enemy.opening_threat_only and self.s['turn_number']==1 and self.units[source]['side']=='ENEMY':
            action = replace(action,effects=tuple(replace(e,amount=2*e.amount) if e.kind=='DAMAGE' else e for e in action.effects))
        return super().root_effects(source,action,targets)

class BossTactics(TacticalEffects, BossTransaction):
    pass
