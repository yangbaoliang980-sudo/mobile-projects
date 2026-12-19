# 知径 iPhone 直开修复版 20261219-0634

[下载 iPhone ZIP](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-0634/%E7%9F%A5%E5%BE%84/beta-20261219-0634/Zhijing-iPhone-20261219-0634.zip) · [校验值](SHA256SUMS)

保留 Scriptable 和旧卡片，先退出正在运行的知径。能打开旧版时建议先备份。请勿卸载 Scriptable，以免丢失本地笔记。

1. 用 Safari 下载，在「文件」里点 ZIP 解压。
2. 点最外层的 **知径直开修复版.scriptable**，导入 Scriptable，运行 **知径直开修复版**。不用手选 HTML。
3. 如果只有叉和分享按钮，先等页面自动恢复一次。如果仍然空白，点叉退出，在解压目录的「备用」里导入 **知径兼容启动.scriptable**。它使用普通窗口，保留相同的完整版和互传功能。

新旧卡片共用本机笔记库，请勿同时运行。配对的安卓已经是 20261219-0612 时无需重装。[两端互传方法与中转隐私提示](../iOS/README.md#怎么选)

## 白屏处理

主卡片直接载入内置 HTML，失败后尝试本地文件。兼容卡片优先用本地文件。两种入口均在载入前设置导航限制，允许当前启动页及其片段。检查内置页面摘要，通过会话标记保护笔记接口。

弹出窗口后再次检查会话、首页控件布局和动画帧。如果启动期间页面丢失或控件持续不可见，最多重新加载一次，重新握手、重新读取本机库。收到用户输入后停止自动恢复。持续失败时尝试显示退出与本机恢复工具提示。系统未绘制窗口但仍正常返回页面布局数据的情况，脚本无法直接检测。

## 构建及验证

保留相邻的历史版本目录。用 Python 3 构建，使用 Node.js 和 Playwright WebKit 验证。以下命令从本目录运行，临时目录需能加载 Playwright。

```sh
out="$(mktemp -d)"
python3 ../beta-20261219-0612/build.py "$out" --web-only
python3 build.py "$out"
for test in presentation engine full native portrait
do
  node "tests/$test.cjs" "$out" || exit 1
done
sha256sum -c SHA256SUMS
```

[测试输出](tests/results.txt)包含窗口丢失、控件不可见、草稿编辑、兼容启动、离线启动及三种竖屏尺寸。跨端回归复用 [0612 测试](../beta-20261219-0612/开发手册.md)，卡片名称改为「知径直开修复版」。WebKit 通过模拟 Scriptable 接口运行，未在实体 iPhone 复现。测试中主动清空页面以对比两个版本的恢复行为，不能据此确定具体设备白屏的原因。
