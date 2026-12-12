# 言灵旅团 Windows 测试版 20261212-01

[下载测试补丁](./Yanling-Windows-20261212-01.zip?raw=1) · [Windows 原包](https://github.com/yangbaoliang980-sudo/mobile-projects/releases/download/downloads-2026-12-07/YanlingBrigade-Windows-20261202-230324.zip) · [32 项覆盖表](./验证/覆盖表.md) · [Codex 自动试玩提示词](./Codex自动试玩提示词.md)

**仅供测试，未转正。** 本轮用 Windows 正式便携包 `20261202-230324`，内容修订 `d31d9dd5c33159ca`。测试版保留原 Unity 程序，更新两个 Python 对战模块，使用独立存档和示例牌组。未改原版文件、角色数值、出牌费用、战斗规则或 Anki 调度。

## 安装与回退

1. 下载并解压 Windows 原包和测试补丁。如果已有完整的同版 Windows 原包，可直接使用。建议短路径，预留 8 GB。
2. 将原包中包含 `Start-Yanling.cmd` 的整个 `YanlingBrigade-Windows` 文件夹拖到补丁中的 `Windows/Install-Test.cmd`。它使用原版自带的 Python，核对并复制清单内的 6005 个文件，重新生成后端清单并运行原版完整性校验。
3. 在原包旁边的 **测试版-20261212-01** 文件夹双击 `Start-Yanling.cmd`。安装不会复制原 Save，不会覆盖已有测试目录。不要导入个人资料库或复制原存档。需要回退时退出测试版，从原来的文件夹启动。详见[使用说明](./Windows/使用说明.txt)。

## 问题和修复记录

| 编号 | 问题和复现 | 原因和解决方法 | 实测结果 |
|---|---|---|---|
| W01 · P1 | 月庭对决确认起手后，重送起手阶段、带旧 revision 的 leave。原逻辑清空对局并记 1 负。 | [card_duel_study.py](./Windows/patch/card_duel_study.py) 的 dispatch 缺少退出版本校验。现在先核对请求携带的修订号，过期则拒绝。保留对没有该字段的旧客户端的兼容。 | 用例确认旧请求被拒绝，存档字节不变，仍为 0 负。客户端[四张起手](./验证/test-start.jpg)正常[返回牌组](./验证/test-left.jpg)。相同修订号的跨局请求未覆盖。 |
| W02 · P1 | 8 PP、墓场有 3 张且含两名可召回随从，点「空墓来信」。原提示称已满足条件，实际首名出墓后只余 2 张。 | [card_duel.py](./Windows/patch/card_duel.py) 的 play_context 现在按顺序预演召回，用副本扣除已召回的牌，并与真实结算共用随从选择规则。 | [客户端显示判定时 2/3](./验证/test-hint.jpg)，[实际召回 1 名](./验证/test-resolve.jpg)。墓场 4 张时召回 2 名，旧规则对照也通过。 |
| W03 · P2 | 墓场数量足够，但没有合格随从，或第一次召回后场地已满。原提示仍显示满足。 | 在同一个预览函数核对费用上限与剩余空位，分别显示“无可召回”或“无空位”。 | 两个边界回归用例均通过，预览不修改战局；这些边界尚未逐一做客户端截图。 |
| W04 · 测试工具 | 原包的 test_volley_v3.py 在第 4 次评分后报 Anki 资料库占用。该脚本重建 App 前未显式关闭原进程持有的工作实例。 | 新增[隔离恢复用例](./验证/recovery.py)，在模拟重启时先 close，再重开并重送评分，核对日志和新手牌。未更改原始长测脚本。 | 正常战斗和低攻击力两种短程复验通过。完整长程连战与必杀技测试仍待复验，不能据此判断玩家正常游戏也会遇到锁冲突。 |

## 证据和边界

- Windows 原包 SHA-256 为 `e5c3a3595c6f8f2658b8d4981bd1a388c79e9bcc866620ecc3d5cce5cdb14440`。仓库基准为 `6e38fdc476b0c1a90af3fba971633ac2711e5628`。下载补丁校验见 [SHA256SUMS](./SHA256SUMS.txt)。
- 在 Debian 13、Wine 10.0、Xvfb 环境运行原 Windows 便携包和经安装脚本生成的测试版，窗口 1360 × 850。原包从营地首次冒险，空格翻面、数字 1 评分共 4 次，中央广场[三星胜利](./验证/base-turn2.jpg)，[首次结算](./验证/base-settled.jpg)显示经验 +27、训练代币 +3、扭蛋机会 +1。
- 在测试版的独立示例存档设定第 8 回合、8 PP、空场、唯一手牌「空墓来信」、墓场 dart / bulwark / ford。通过客户端点牌、拖牌、[取消](./验证/test-cancel.jpg)，手牌仍在，8 PP，0 条评分。重新拖牌、翻面、按 Q，评分 1 次，PP 降为 0，召回浅滩巨灵，对方生命 20 → 18。此局为预设边界场景。
- 原版和测试版分别对 12 副预设套牌跑两种策略，共各 24 局。使用包内战斗引擎和 AI，模拟玩家、词卡与评分凭据。两份 JSON 逐字节一致。每轮 263 次出牌及重复评分、24 次取消均成功，未改变战斗结果。[原始记录](./验证/baseline-games.json) · [修复后](./验证/test-games.json)
- [定向回归](./验证/regression.py)原版 [4 项失败](./验证/before.txt)，修复后 [7 项通过](./验证/after.txt)。另有 [24 项内置测试](./验证/builtin.txt)通过。桌面版 Python 逻辑在 Linux CPython 3.12 执行；涉及原生 Anki 的两组[正常](./验证/recovery-win.txt)与[低攻击力](./验证/recovery-low.txt)恢复检查由 Wine 运行 Windows 包内 Python 3.13 和 Anki 26.9.3。
- 32 项中 20 项取得部分证据，12 项未测。原生 Windows、实际音频、DPI 缩放、长期存档和完整连战仍是后续重点。本轮没有正式发布。

## 复跑

下列 PowerShell 命令在当前版本目录执行。将 `$Game` 指向独立安装的游戏目录。正常测试退出码为 0。对原版运行 regression.py 应有 4 项失败，退出码为 1。

```powershell
$Game = 'D:\YL\测试版-20261212-01'
$Python = Join-Path $Game 'Runtime\Python\python.exe'
$Backend = Join-Path $Game 'Player\Backend'
& $Python -B -X utf8 .\验证\regression.py $Backend
& $Python -B -X utf8 .\验证\autoplay.py $Backend
& $Python -B -X utf8 .\验证\recovery.py $Game
& $Python -B -X utf8 .\验证\recovery.py $Game --low-attack
Push-Location $Backend
& $Python -B -X utf8 -m unittest -v test_auto_growth test_party_library test_ub_queue test_adventure_player_rules
Pop-Location
```

## 下一轮 Codex 指令

> 阅读本目录《Codex自动试玩提示词.md》和本轮报告，执行一轮《言灵旅团》Windows 自主试玩与优化。复验上轮问题，优先补齐未测和部分覆盖的高风险路径。只允许推送新测试版，本轮不转正。
