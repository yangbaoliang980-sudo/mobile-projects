# 知径三端 HTML 实验测试版 20270101-1150

[iPhone 直装卡片](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20270101-1150/%E7%9F%A5%E5%BE%84/beta-20270101-1150/%E7%9F%A5%E5%BE%84%E5%AE%9E%E9%AA%8C%E7%89%88.scriptable) · [iPhone 完整包](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20270101-1150/%E7%9F%A5%E5%BE%84/beta-20270101-1150/Zhijing-iPhone-20270101-1150.zip) · [安卓 APK](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20270101-1150/%E7%9F%A5%E5%BE%84/beta-20270101-1150/android/Zhijing-Android-20270101-1150.apk) · [Windows 整包](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20270101-1150/%E7%9F%A5%E5%BE%84/Windows/Zhijing-Windows-LAN-Sync.zip)

[Typora 实验扩展、离线预览与示例](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20270101-0425/%E7%9F%A5%E5%BE%84/beta-20270101-0425/Zhijing-Typora-20270101-0425.zip)

新增离线 HTML 实验。可直接粘贴自带脚本的 div 或完整 HTML，也可在 Typora 使用 html 围栏。点击「阅读」查看，再保存。原有笔记重新打开即可识别符合格式的实验。阅读区域前两个组件位置的 HTML 实验自动加载，其他实验可点「运行 HTML 实验」。

适合按钮、滑块、文字和 SVG 电路图。脚本使用 QuickJS，在受限的模拟文档中运行。仅支持部分 DOM 接口，不支持外部库、联网、Canvas 或完整浏览器 API。只导入可信来源的代码。旧版 Typora 扩展只预览 INP，HTML 实验请在新版知径中查看。

检索后点「编辑」，或打开阅读页，在对应标题下点「编辑正文」。粘贴前将光标放到正文要插入的位置，点「粘贴交互 / 正文」，点「阅读」预览后保存。保留原来的同级标题。编辑随记回答会保留原时间和状态。

支持知径 INP v1 的 interactive 围栏、单独一段的有效 JSON 和 json 代码块。建议每个组件使用不同的 id。Typora 扩展仅测试过模拟接口，尚未实机验证。

更新前先备份。iPhone 用 Scriptable 导入「知径实验版」，安卓覆盖安装，Windows 解压到新目录后运行。三端导出时选 ZIP，接收端选择导入压缩包并核对预览。iPhone 导入笔记 ZIP 无需另选组件，7z 仍需可选组件。

支持未加密的标准 ZIP，单包上限 16 MB。导出前自动回读校验。导入时确认同名文件的处理方式，旧冲突副本不会自动删除。

三端阅读器在 WebKit 和 Chromium 中通过九组交叉读写测试，未做三台实体设备联测。
