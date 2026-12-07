"""Chapter one: locked signature-card base damage before mitigation."""
BLADE = 'MOCK_P04_CHAR_001'
EDGE = 'MOCK_P03_CARD_A_EDGE'
EDGE_EFFECT = 'MOCK_P03_EF_A_EDGE'
VERSION = 'blade-edge-v1'

def edge_damage(attack):
    return 6 + max(0, attack - 17) // 4

def attack_to_next_edge(attack):
    return 17 + 4 * (edge_damage(attack) - 6 + 1) - attack
