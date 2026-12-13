# Android 0.3.16 构建与验证

[安装包与操作说明](../README.md) · [原 Android 客户端源码](../../v0.3.15/源码/) · [Windows 对照版本](../../正式版-20261213-03/)

| 校验项目 | 值 |
| --- | --- |
| 应用 ID | com.yanlingbrigade.gameparallel1 |
| 版本 | 0.3.16，versionCode 29，minSdk 30，targetSdk 36，arm64-v8a |
| 字节数 | 632288174 |
| APK SHA-256 | e6608359f37a9e88f21a336d215f61ba8bddb5dbe3d624003237211b4d055df7 |
| 独立测试证书 SHA-256 | 2503b129e84e8ee51e835b9c41dba2bd42e57f9b27eb7b19deaf081264780fd4 |
| 内容修订 | d31d9dd5c33159ca，发布内容文件与 Windows 对照版逐字节一致 |

## 同步与验证

| 项目 | 实现与结果 |
| --- | --- |
| 冒险 | 按手机端请求格式走完主线前三关，普通行动分别 1、14、3 次。6 次 UB 没有增加原生评分，战斗继续时恢复原卡。重复提交、重开和重复结算通过 |
| 黎明界 | 练习远征完成编队、首场战斗及结算，重开核对战果和护照。7 项操作重复提交不重复扣除或发奖。另跑完两次一阶远征和一次三阶远征，各经过 16 个节点。两条一阶路线分别记录 5 次和 13 次评分，三阶记录 7 次。三阶使用临时解锁的空白档案。三次均重开核对结算、难度与奖励 |
| 月庭 | 测试同名手牌、取消重选、重启、过期请求及丢失回执。模拟一次忘记后重试 3 次，实际写入 1 条记录，PP 仅扣 1 点 |
| 养成 | 从剩余 43 枚碎片自动补 4 件，余 3 枚。重复确认不多扣，六槽晋升至 Rank 2，消耗 20 枚记忆碎片升至 2 星，重开保留属性 |
| 评分恢复 | 保留安卓原生请求日志和独占资料库检查，写入前、日志生成前、写入后分别中断，恢复后各 1 条评分。沿用旧协议的撤回、重启与 UB 兼容用例也通过 |
| 账户 | 临时模拟手机账户，建独立的非示例 Anki 库，1 张到期卡可开战，重复提交只写 1 行，拦截可能覆盖未结算评分的全量下载，重开后关联仍在 |
| 安装包 | 核对 APK v3 签名、ZIP CRC、未压缩文件对齐和内置清单 1107 项摘要 |

以上玩法检查使用从 APK 提取的嵌入式运行时、Linux 下的原生 Anki 26.9.3 和临时资料库。没有访问真实个人账户。尚未验证实体手机 GPU、连续触控、发热、后台切换及 AnkiWeb 网络同步。

## 复建

使用原始 [0.3.15 APK](https://github.com/yangbaoliang980-sudo/mobile-projects/releases/download/downloads-2026-12-07/YanlingBrigade-Android-0.3.15.apk) 和本目录的文件，在空目录中运行以下命令，输出文件名须未占用。

    python rebuild.py YanlingBrigade-Android-0.3.15.apk YanlingBrigade-Android-0.3.16.apk
    python validate.py YanlingBrigade-Android-0.3.16.apk probe
    apksigner verify --verbose --print-certs YanlingBrigade-Android-0.3.16.apk
    zipalign -c -P 16 4 YanlingBrigade-Android-0.3.16.apk

rebuild.py 从 0.3.15 读取未修改的压缩数据，结合 ranges.json 和 blocks.bin 恢复完整已签名 APK，自动校验输入和输出摘要。blocks.bin 含已签名安装包差异，不含私钥。build.py 从原包、merge 中的 19 个模块与本版的资源修改生成未签名包，供维护者检查。没有把 Windows 的 Mono DLL 放入安卓 IL2CPP 客户端。后续覆盖本测试版须使用相同的独立签名，向原有正式渠道升级仍需原正式签名环境。

在安装对应 Anki 依赖的 Linux 测试环境中，将 YL_ANKI_PACKAGES 指向依赖目录，PYTHONPATH 加入 probe 绝对路径和该依赖目录，YL_CONTENT_PACK 指向 probe/published-content/document.json 的绝对路径，PROTOCOL_BUFFERS_PYTHON_IMPLEMENTATION 设为 python。逐个用 Python 运行 checks 下的脚本。旧协议测试脚本可从原版源码 backend 目录复制 mobile_tests.py、mobile_recovery_tests.py 和 mobile_ub_tests.py 到临时 probe 目录后运行。测试数据不随包分发。

[查看离线回归输出](checks/回归记录.txt)。额外使用 Windows 测试脚本检查 APK 中提取的模块。覆盖 [60060 组配方与 11712 组补槽](../../测试版-20261213-03/验证/养成/test_recipe_matrix.py)、[4608 组晋升提示组合](../../测试版-20261213-03/验证/养成/ready_matrix.py)、[月庭重选边界](../../测试版-20261213-03/验证/重选/eligibility.py)及 [3 PP 和 6 PP 战术分支](../../测试版-20261213-03/验证/重选/tactics.py)。未出现超支、替换已穿装备或错误晋升提示。

## 高难度与数据边界

十阶首领的压力测试只在临时存档解锁难度，沿用初始角色、无装备。第 15 回合落败，首领余 11273 生命。55 次普通评分和 5 次 UB 共写入 55 条复习记录，重开后仍为 55 条，未发通关奖励。该结果用于检查失败恢复，不能代表成熟队伍的难度。

新旧 APK 之间只有 6 个 ZIP 条目改变。更新了应用清单与名称、Unity 启动名称和版本、38 条显示文案以及内嵌的玩法逻辑包。libunity.so 和 libil2cpp.so 分别与原版逐字节核对，未替换原生引擎。

## 安卓安装与启动对照

Android 14 的 x86_64 模拟器同时安装 0.3.15 与 0.3.16 成功。两版均在转译 ARM64 指令时退出，日志同为 libunity.so 中 Mutex::AutoLock::AutoLock(Mutex&)+92，偏移 0x5ddb24，信号 SIGILL。不能据此确认原生 ARM64 手机上的启动结果。保留原生库不变。

Android 15 转译模拟器上的新旧版本都完成了脚本引擎初始化。随后系统显示等待响应提示，未确认进入营地。请勿将模拟器的安装通过视为真机游玩验收。

**真机启动尚未验证。** 仅建议原生 ARM64 手机测试，请保留旧版。Android 15 的 x86_64 模拟器改用 OpenGL ES 并确认硬件警告后，游戏加载到标题画面，但 Anki 组件返回「JNI returned no result」，未能进入营地。

Android 15 和 16 的转译模拟器在关闭 Vulkan 后均出现硬件警告。Android 15 确认警告后的日志显示 rsdroid 发生 JNI 异常，界面停留在「暂时无法进入旅团」。原版用同一设置重跑时，模拟器的 Pixel Launcher 无响应，未能判断原版是否同样遇到这个错误。两个安装包内的 librsdroid.so 和 anki/_rsbridge.pyc 各自 SHA-256 一致。没有证据可以判断真实 ARM64 手机上的结果，测试版不替代原安卓正式版。

[新旧版安装与默认图形设置对照](https://github.com/yangbaoliang980-sudo/mobile-projects/actions/runs/49094942690) · [新版 OpenGL ES 启动记录](https://github.com/yangbaoliang980-sudo/mobile-projects/actions/runs/49095803693) · [原版复测](https://github.com/yangbaoliang980-sudo/mobile-projects/actions/runs/49096164151)。这些工作流只收集进程、画面和日志，任务执行成功不代表成功进入游戏。
