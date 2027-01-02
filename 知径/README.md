# 知径

## 三端连续阅读与交互修复测试版 · 20270102-0219

[安卓测试版 APK](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20270102-0219/%E7%9F%A5%E5%BE%84/beta-20270102-0219/android/Zhijing-Android-20270102-0219.apk) · [iPhone 测试版](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20270102-0219/%E7%9F%A5%E5%BE%84/beta-20270102-0219/Zhijing-iPhone-20270102-0219.zip) · [iPhone 安装说明](./beta-20270102-0219/) · [手机互传说明](./iOS/README.md#怎么选)

点「笔记树」可按文件夹、文件和标题逐层浏览。点「背景」可选择本机图片并调整浓度。更新前建议先备份。安卓和 iPhone 的检索页底部都可直接点「随记」。打开即进入随记页，可只记问题，也能补充回答。追加后标绿，废弃后标红并排在搜索末尾。两端更新后可自动选择中转线路。安卓可创建 ZJR1 中转码，iPhone 扫码或粘贴后自动识别，授权后才连接。同一 Wi-Fi 默认直连，VPN 隔开局域网时可授权使用加密中转，也可手动传递离线加密包。iPhone 导入 Scriptable 后点「知径悦读版」。

## 正式版 1.11.0

- [Android 1.11.0 共存版 APK](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-v1.11.0/%E7%9F%A5%E5%BE%84/Android/Zhijing-Android-1.11.0.apk)
- [Windows 20270102-0219 同步版 ZIP](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20270102-0219/%E7%9F%A5%E5%BE%84/Windows/Zhijing-Windows-LAN-Sync.zip)
- [iPhone 安装说明](./iOS/)

[使用手册 · 导入、搜索、编辑和备份](./使用手册.md)

安卓 1.11.0 使用独立包名和新签名，可与 1.10.6 共存。请保留旧版，先在旧版「我的笔记 → 导出文件」选择「全库原始文件」，再打开「知径 1.11」导入并核对笔记和附件。需要同步时在新版重新配对。

## 在指定章节末尾追加子标题

1. 在阅读页确认文件名，点「章节与笔记操作 → 追加子标题」。默认选中正在阅读的标题。
2. 选择父标题级别，输入关键词筛选本文件里的标题或上级路径。同名标题可以按路径和行号区分。
3. 选中 H3 后，直接填写子标题和正文会生成 H4。选「先新建分组，再追加子标题」则会生成 H4 分组和分组里的 H5 标题。标题栏无需填写井号。
4. 点「追加并查看」。新内容排在这个 H3 已有的所有分支之后、下一个 H3 或更高级标题之前。可在「我的笔记」撤销最近更新。

Markdown 最深为 H6。H5 只能直接追加 H6。若文件中还没有标题，请先编辑整篇笔记。修改保存在知径笔记库中，需要外部文件时再导出。
