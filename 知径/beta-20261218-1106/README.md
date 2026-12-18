# 知径 iPhone 测试版 · 20261218-1106

## 在 iPhone 上打开

1. 先安装 [Scriptable](https://apps.apple.com/cn/app/scriptable/id1405459188)，安装后打开一次。已安装的用户直接继续，请勿卸载。
2. [下载知径 iPhone 安装包](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261218-1106/%E7%9F%A5%E5%BE%84/beta-20261218-1106/Zhijing-iPhone-20261218-1106.zip)。如果在聊天窗口预览，点「分享 → 存储到‘文件’」。
3. 在 iPhone 的「文件」App 里打开保存位置，点一次 ZIP 解压，再点 **知径测试版.scriptable**。如果没有自动进入 Scriptable，长按该文件，点「共享 → Scriptable」。
4. 确认导入后，在 Scriptable 首页点 **知径测试版** 卡片运行。点右上角的省略号会进入编辑界面，在编辑界面也可以点右下角的三角形运行。
5. 看到「章节检索」「我的笔记」和版本号 **20261218-1106** 就已打开。第一次可以先点「随记」，保存一条文字，关闭后重开核对。

## 如果导入不了或打开后停在白屏

[下载备用启动包](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261218-1106/%E7%9F%A5%E5%BE%84/beta-20261218-1106/Zhijing-Backup-20261218-1106.zip)。解压后，请先点 **知径备用启动.scriptable** 并导入，运行「知径备用启动」卡片。按提示选择同一文件夹里的 **知径页面.html**。只在第一次需要选择，以后直接点卡片即可。不要直接用浏览器打开 HTML。

如果系统无法识别任何 .scriptable 文件，可用备用包中「仅在无法导入时使用」文件夹的 **知径备用启动.js**。启用 iCloud 云盘并打开过 Scriptable 后，把该 JS 文件移到「文件 → iCloud 云盘 → Scriptable」，回到 Scriptable 点「知径备用启动」，选择同一份 HTML。

## 笔记和同步

沿用原 iPhone 测试版在 Scriptable 的本地资料库。新旧脚本不要同时运行。旧版能打开时可先在「我的笔记」中导出备份。卸载 Scriptable 会删除其中的本机笔记。

安卓继续使用 [20261218-0451 测试版 APK](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261218-0451/%E7%9F%A5%E5%BE%84/beta-20261218-0451/android/Zhijing-Android-beta-20261218-0451.apk)。两边连同一 Wi-Fi，安卓「手机互传」创建配对码，iPhone 拍摄二维码或粘贴、点「开始双向同步」。安卓确认后双方保持前台。iPhone 首次使用需同意本地网络权限。与 Windows 1.11.0 同步仍从「局域网同步」进入。

已使用 WebKit 和模拟的 Scriptable 系统接口验证首次启动、保存后重开、备用载入、二维码识别、安卓和 Windows 双向同步。没有在实体 iPhone 上验证系统导入和权限弹窗。遇到「知径未能启动」提示时，请记录上面的步骤和错误文字，避免在截图中露出笔记或配对码。

[开发手册](./开发手册.md) · [文件 SHA-256](./SHA256SUMS)

<img src="./home.png" width="300" alt="WebKit 联测时的首次启动首页">
