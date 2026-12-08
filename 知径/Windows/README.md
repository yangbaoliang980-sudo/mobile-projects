# 知径 Windows 同步版

[下载 Windows 同步整包](https://github.com/yangbaoliang980-sudo/mobile-projects/releases/download/zhijing-windows-sync-1.10.6-r2/Zhijing-Windows-LAN-Sync.zip)

[查看更新说明和真机验证结果](./更新说明.md)

全部解压后双击 `启动知径局域网同步.cmd`，它会启动接收程序并打开浏览器。同步地址是 `http://127.0.0.1:47276/app`。同步时保持电脑端页面和接收程序开启。

Windows 和 Android 1.10.6 可以使用同一局域网，也可以用数据线开启手机的「USB 网络共享」。在电脑的「局域网同步」面板选「电脑连接」，并点击「复制手机配对码」。在手机粘贴配对码并保存，然后选「全部设备双向同步」。支持笔记文件、随记和接收状态双向交换。[查看完整使用手册](../使用手册.md#和-android-手机版同步)

数据线已接通但网络配对超时时，开启并授权手机的 USB 调试，在电脑安装 Android Platform Tools，然后用「复制 USB 直连配对码」配对。[查看 USB 直连步骤](../使用手册.md#usb-网络共享超时时)

开发调试可在此目录用 Node.js 运行 `node --test tests/bidirectional.cjs`。Windows ZIP 已附运行时。配对设置和同步缓存由程序写入当前 Windows 用户的 `%LOCALAPPDATA%\ZhijingLanSync`。
