# 知径

## 手机测试版 · iPhone 20261219-0221 / Android 20261218-0451

[安卓测试版 APK](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261218-0451/%E7%9F%A5%E5%BE%84/beta-20261218-0451/android/Zhijing-Android-beta-20261218-0451.apk) · [iPhone 测试版](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0221/%E7%9F%A5%E5%BE%84/beta-20261219-0221/Zhijing-iPhone-20261219-0221.zip) · [iPhone 安装说明](./beta-20261219-0221/) · [手机互传图解](./beta-20261218-0451/)

两台手机连同一 Wi-Fi，点首页「手机互传」。安卓创建配对码，iPhone 在「知径本机」中粘贴配对码或在「安卓风格界面」拍摄二维码，安卓确认后双向同步。iPhone 需要 Scriptable。安卓覆盖更新 1.11.0，先导出备份。在「我的笔记」里可追加子标题，iPhone 先选文件再点「追加子标题」。

## 正式版 1.11.0

- [Android 1.11.0 共存版 APK](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-v1.11.0/%E7%9F%A5%E5%BE%84/Android/Zhijing-Android-1.11.0.apk)
- [Windows 1.11.0 同步版 ZIP](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-v1.11.0/%E7%9F%A5%E5%BE%84/Windows/Zhijing-Windows-LAN-Sync.zip)
- [iPhone 安装说明](./iOS/)

[使用手册 · 导入、搜索、编辑和备份](./使用手册.md)

安卓 1.11.0 使用独立包名和新签名，可与 1.10.6 共存。请保留旧版，先在旧版「我的笔记 → 导出文件」选择「全库原始文件」，再打开「知径 1.11」导入并核对笔记和附件。需要同步时在新版重新配对。

## 在指定章节末尾追加子标题

1. 在阅读页确认文件名，点「章节与笔记操作 → 追加子标题」。默认选中正在阅读的标题。
2. 选择父标题级别，输入关键词筛选本文件里的标题或上级路径。同名标题可以按路径和行号区分。
3. 选中 H3 后，直接填写子标题和正文会生成 H4。选「先新建分组，再追加子标题」则会生成 H4 分组和分组里的 H5 标题。标题栏无需填写井号。
4. 点「追加并查看」。新内容排在这个 H3 已有的所有分支之后、下一个 H3 或更高级标题之前。可在「我的笔记」撤销最近更新。

Markdown 最深为 H6。H5 只能直接追加 H6。若文件中还没有标题，请先编辑整篇笔记。修改保存在知径笔记库中，需要外部文件时再导出。
