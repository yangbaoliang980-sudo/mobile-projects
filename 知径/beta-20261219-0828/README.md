# 知径手机互传测试版 20261219-0828

[苹果完整版 ZIP](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0828/%E7%9F%A5%E5%BE%84/beta-20261219-0828/Zhijing-iPhone-20261219-0828.zip) · [安卓 APK](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0828/%E7%9F%A5%E5%BE%84/beta-20261219-0828/android/Zhijing-Android-20261219-0828.apk) · [苹果本机菜单小包](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0828/%E7%9F%A5%E5%BE%84/beta-20261219-0828/Zhijing-Local-20261219-0828.zip)

先备份笔记，退出旧卡片，保留 Scriptable。iPhone 用 Safari 下载完整版 ZIP，在「文件」里解压，导入 **知径双线互传.scriptable**。旧卡片不会自动更新。安卓建议用同签名 APK 覆盖安装。**两端均需更新到 0828 才能使用新增的 443 线路。**

## 加密中转

1. 安卓打开「手机互传」，选择「加密中转（跨网络）」，勾选授权并点「创建中转配对码」。应看到 **ZJR1** 开头的码。若看到 ZJM1，请关闭旧码后重新创建。
2. iPhone 运行「知径双线互传」，打开「手机互传」，扫码或粘贴。收到有效中转码后自动选择加密中转，无需重复扫码。勾选本次授权，点「开始加密双向同步」。
3. 安卓核对笔记数量，在 40 秒内点「允许本次互传」。双方保持前台直到完成。只需一台创建配对码。

完整版建立连接时可以点「取消连接」，最长等待约 18 秒。两条线路都没连上时会保留输入的配对码，请重新勾选授权再试。若已进入等待对方确认的阶段，请在另一台手机上操作。网络同时限制两条线路时，可改用离线加密包。

两端都用 0828 时，iPhone 完整版也能创建中转码，由安卓粘贴加入。如果 iPhone 全屏界面无法打开，可从 ZIP 的「备用」文件夹导入 **知径本机双线.scriptable**，或解压本机菜单小包并导入 Zhijing.scriptable。点「知径本机双线 → 手机互传」，粘贴安卓的 ZJR1 码，点「开始双向同步」并选「同意并开始中转」。两个入口共用笔记库，请勿同时运行。

授权后同时连接 EMQX（8084）和 shiftr.io（443）两个公共测试服务，笔记只通过一条线路发送。两端需至少有一条共同可用的线路。笔记在设备上加密，服务方可看到 IP、时间和流量，密文可能被第三方保存。配对码含密钥，请勿公开。默认直连不连接中转。单端删除不传播，冲突保留副本。若连接中断，先核对两端笔记，再重新配对。

| 开头 | 用途 |
| --- | --- |
| ZJR1 | 跨网络加密中转，需单独授权 |
| ZJM1 | 同一 Wi-Fi 直连，不能转换成中转码 |
| ZJF1 | 离线加密包口令，需另行传递文件 |
| ZJ1 | Windows 电脑配对 |

[全部互传方式](../iOS/README.md#怎么选) · [测试与构建](开发手册.md) · [校验值](SHA256SUMS)
