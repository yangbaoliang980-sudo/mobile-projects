# 知径全屏版 · iPhone 测试版 20261219-0555

[下载全屏版 ZIP](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0555/%E7%9F%A5%E5%BE%84/beta-20261219-0555/Zhijing-Fullscreen-20261219-0555.zip) · [直接下载脚本](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0555/%E7%9F%A5%E5%BE%84/beta-20261219-0555/%E7%9F%A5%E5%BE%84%E5%85%A8%E5%B1%8F%E7%89%88.scriptable)

### 在 iPhone 上使用

1. 保留 [Scriptable](https://apps.apple.com/cn/app/scriptable/id1405459188)，退出正在运行的旧版知径。卸载 Scriptable 可能清除笔记。
2. 用 Safari 下载 ZIP，在「文件」中轻点解压，再点 **知径全屏版.scriptable** 并确认导入。如果没有打开 Scriptable，长按文件，点「共享 → Scriptable」。
3. 竖拿手机，点新卡片 **知径全屏版**。旧的「知径直达版」仍以普通窗口打开。两版共用笔记库，请勿同时运行。

新版调用 Scriptable 的全屏模式。首页底部提供「章节检索」「随记」「手机互传」「我的笔记」，阅读时自动隐藏底栏。首次启动可离线使用，无需手选 HTML。仅首次导入 ZIP 或 7z 格式的笔记时，需要选择安装包内「可选资源 → 压缩包组件.txt」。

方向跟随 iOS。需要固定竖屏时，竖拿手机打开控制中心，开启带环形箭头的锁形按钮「竖排方向锁定」。系统状态栏和底部手势条的显示由 iOS 和 Scriptable 决定。

[查看竖屏首页预览](../beta-20261219-0555/portrait.png)

### 日常操作

- 在「章节检索」输入正文关键词，点「检索目录」后选择章节。
- 在「我的笔记」中找到文件，点「追加子标题」，可按标题级别或关键词选位置。在 H3 下可以追加 H4，也可以先建 H4 分组再加 H5 和正文。
- 与[安卓测试版 20261218-0451](../beta-20261218-0451/)连接同一 Wi-Fi。双方点「手机互传」，安卓创建配对码，iPhone 拍摄二维码或粘贴配对码，点「开始双向同步」，安卓确认。允许 Scriptable 使用本地网络，保持前台。仅与自己的设备配对，互传会共享笔记和库内图片。单端删除不会同步，同名冲突会保留副本。

如果两种加载方式都失败，脚本会显示错误并提供「重试完整版」和「本机恢复工具」。如需备份，也可使用已安装的「知径本机」卡片。

[开发和验证记录](../beta-20261219-0555/开发手册.md) · [校验值](../beta-20261219-0555/SHA256SUMS)
