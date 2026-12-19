# 知径本机 · iPhone 测试版 20261219-0221

[下载离线安装包 ZIP](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0221/%E7%9F%A5%E5%BE%84/beta-20261219-0221/Zhijing-iPhone-20261219-0221.zip) · [只下载知径本机.scriptable](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0221/%E7%9F%A5%E5%BE%84/beta-20261219-0221/%E7%9F%A5%E5%BE%84%E6%9C%AC%E6%9C%BA.scriptable)

### 从卡住的旧版切换

1. 在多任务界面划掉卡住的 Scriptable。**不要卸载 Scriptable**，卸载可能清除本地笔记。
2. 在 iPhone「文件」里点 ZIP 解压。点其中的 **知径本机.scriptable** 导入 [Scriptable](https://apps.apple.com/cn/app/scriptable/id1405459188)。若没有跳转，长按该文件，点「共享 → Scriptable」。
3. 点 **知径本机** 卡片，首页有「章节检索」「我的笔记」「随记」「手机互传」。旧的「知径完整版」仍然运行旧代码。两张卡使用同一份本机笔记，请勿同时运行。

### 直接使用

- **章节检索** 支持按关键词和 H1 至 H6 级别找章节，点结果可以阅读、复制或追加子标题。
- **我的笔记** 中选文件，点「追加子标题」。选 H3 可以追加 H4，也可以先填分组，再写 H5 和正文。
- **随记** 按时间写入普通 Markdown 文件「苹果随记.md」。通过手机互传可以传给安卓。与 Windows 的专用随记配对功能在安卓风格界面中。
- **手机互传** 需要[安卓测试版 20261218-0451](../beta-20261218-0451/)。两机连同一 Wi-Fi，安卓创建配对码，iPhone 粘贴完整的 ZJM1 配对码，点「开始双向同步」，在安卓上确认。允许 Scriptable 使用本地网络，保持双方前台。只和自己的设备配对，会共享笔记和库内图片。删除不会同步，同名冲突会保留副本。

### 打开移植的安卓风格界面

点首页底部「安卓风格界面 → 选择知径界面.html」，选刚解压出来的同名文件。也可选「从 GitHub 获取」。校验通过后保存在本机，下次直接点「安卓风格界面」即可。扫码、完整编辑及 Windows 配对都在这里。仅首次导入 ZIP 或 7z 笔记时按提示选择「压缩包组件.txt」。

若界面未能初始化，请记下错误提示，返回首页继续用本机功能。首屏和上面列出的日常操作均不依赖网页组件。

[开发和验证记录](../beta-20261219-0221/开发手册.md) · [校验值](../beta-20261219-0221/SHA256SUMS)
