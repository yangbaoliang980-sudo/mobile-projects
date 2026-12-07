"""Exercise repeated END_TURN via the unchanged P19 fixture and P14 owner."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from run_game import GameFixture
from native_fixture import NativeFixture as OriginalFixture, support

fixture = OriginalFixture() if "--original" in sys.argv else GameFixture()
commands = []
for i in range(60):
    snapshot = fixture.core.snapshot(fixture.context.battle_id)
    if snapshot.value["outcome"] != "ONGOING":
        break
    command = support.command(snapshot, request_id=f"qa:pass:{i}", kind="END_TURN")
    try:
        reply = fixture.submit(command.value)
    except RuntimeError as error:
        commands.append({"command": command.value, "fixture_error": str(error)})
        break
    commands.append({"command": command.value, "result": reply["result"], "code": reply["code"]})
    if reply["result"] != "COMMITTED":
        break
final = fixture.diagnostics()
print(json.dumps({"commands":commands, "snapshot":final["snapshot"], "sha256":final["state_sha256"]}, indent=2))
sys.exit(0 if final["snapshot"]["outcome"] == "LOSS" else 1)


