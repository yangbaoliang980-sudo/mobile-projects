# 言灵旅团·学习成长体验版

Android 0.3.15 发布基准为 20261202-230324，使用 Unity 6000.6.6f1。版本信息见 [mobile-release.json](./backend/mobile-release.json)。

| 目录 | 内容 |
| --- | --- |
| [UnityProject](./UnityProject/) | Unity 工程、资源及项目设置 |
| [backend](./backend/) | Python 离线运行时、业务逻辑、测试源码及运行资源 |
| [android](./android/) | Android 桥接代码、布局及构建辅助脚本 |
| [ios-native-probe](./ios-native-probe/) | iOS 运行环境的探索脚本及 Codemagic 配置 |
| [同步服务](./同步服务/) | 同步服务 Python 源码 |

在 Unity Hub 中打开 `UnityProject`。Android 构建脚本使用原发布机器的工具和桥接代码路径。在其他机器运行前，需要配置 Unity 的 Android 构建模块、JDK、SDK、NDK 和 Python，并调整脚本中的本机路径。离线包的生成入口是 `prepare_game_probe.py`。
