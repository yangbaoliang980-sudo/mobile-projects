# 知径 Windows 同步版

[下载 Windows 同步整包](https://github.com/yangbaoliang980-sudo/mobile-projects/releases/download/zhijing-windows-sync-1.10.6/Zhijing-Windows-LAN-Sync.zip)

全部解压后双击 `启动知径局域网同步.cmd`，它会启动接收程序并打开浏览器。同步地址是 `http://127.0.0.1:47276/app`。同步时保持电脑端页面和接收程序开启。

在电脑的「局域网同步」面板点击「复制手机配对码」。让 Android 1.10.6 手机接入同一局域网，在手机版粘贴配对码并保存，然后选「全部设备双向同步」。支持笔记文件、随记和接收状态双向交换。[查看完整使用手册](../使用手册.md#和-android-手机版同步)

开发调试可在此目录用 Node.js 运行 `node --test tests/bidirectional.cjs`。Windows ZIP 已附运行时。配对设置和同步缓存由程序写入当前 Windows 用户的 `%LOCALAPPDATA%\ZhijingLanSync`。
