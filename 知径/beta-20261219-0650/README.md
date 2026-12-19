# 知径 iPhone 测试版 20261219-0650

[完整版 ZIP](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0650/%E7%9F%A5%E5%BE%84/beta-20261219-0650/Zhijing-iPhone-20261219-0650.zip) · [本机直开小包](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0650/%E7%9F%A5%E5%BE%84/beta-20261219-0650/Zhijing-Local-20261219-0650.zip)

原有 Scriptable 请保留，卸载可能丢失本地笔记。先退出旧卡片。两个入口共用原来的本机笔记，避免同时打开。安卓已装 0612 时无需再更新。

- 想打开完整界面时，请在「文件」里解压完整版，导入 **知径启动版.scriptable**，点「知径启动版」。先显示启动页，自动进入完整版。没有选择 HTML 的步骤。若仍白屏，请直接点左上角的叉。在页面没有收到操作时，关闭窗口会回到本机菜单。
- 如果连启动页也打不开，请导入「备用」文件夹的 **知径本机直开.scriptable**。也可以单独下载小包，解压后点 **Zhijing.scriptable** 导入。卡片名为「知径本机直开」，可先选「导出备份」。
- 本机直开使用 Scriptable 的列表或弹窗。支持查看、章节检索、随记、追加子标题、导入文本、备份、安卓 ZJM1 直连和 ZJF1 离线加密包。完整版另有二维码、加密中转和 Windows 同步。

[安装及互传说明](../iOS/README.md) · [校验值](SHA256SUMS) · [测试记录](tests/results.txt)

## 开发与验证

复用 0634 页面和 0612 手机互传协议。完整版先展示轻量启动页，窗口出现后再载入笔记界面。两个页面共用安全策略，避免 WebKit 继承不兼容的页面限制。单独的小卡片不包含网页或加载器，首次显示菜单不需要访问文件和网络。

完整保留仓库中的相邻构建目录。安装 Python 3、Node.js、Playwright 和 WebKit 后在本目录运行以下命令。安卓页面仅用于互传回归。

```sh
out="$(mktemp -d)"
python3 ../beta-20261219-0612/build.py "$out" --web-only
python3 build.py "$out"
node tests/local.cjs "$out"
node tests/check-local.cjs "$out"
node tests/window.cjs "$out"
sha256sum -c SHA256SUMS
```

验证使用模拟 Scriptable 接口和 WebKit，覆盖窗口不可用、内容丢失、直接关闭、完整启动、写入笔记和本机菜单。额外运行跨端回归和隔离中转测试。未在真实 iPhone 上确认故障原因。
