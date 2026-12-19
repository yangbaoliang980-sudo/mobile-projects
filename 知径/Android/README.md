# 知径 Android

## 测试版 20261219-1007

[下载安卓测试版 APK](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-beta-20261219-1007/%E7%9F%A5%E5%BE%84/beta-20261219-1007/android/Zhijing-Android-20261219-1007.apk) · [iPhone 互传说明](../beta-20261219-1007/) · [测试版构建和验证](../beta-20261219-1007/开发手册.md)

请在 1.11.0 先导出备份再覆盖安装。安卓和 iPhone 的检索页底部都可直接点「随记」。打开即进入随记页，可只记标题，或同时写回答。测试版支持安卓与 iPhone 双向互传，也支持两台安卓互传。

## 正式版 1.11.0

[下载 1.11.0 共存版](https://raw.githubusercontent.com/yangbaoliang980-sudo/mobile-projects/refs/tags/zhijing-v1.11.0/%E7%9F%A5%E5%BE%84/Android/Zhijing-Android-1.11.0.apk) · [安装与迁移](../使用手册.md#安装或打开)

目录中的 1.10.6 APK 是构建基底。构建脚本校验其 SHA-256，在内置页面上应用 branch.patch，保留原生代码，并为共存版设置独立包名 app.zhijing.offline.branch。

在本目录使用 Python 3、GNU patch、Node.js 和 Android SDK 的 apksigner 构建。输出文件必须是新文件。要更新已安装的共存版，须使用同一份发布密钥。请将签名材料放在仓库外。

```sh
out=$(mktemp -d)
python3 build.py "$out/unsigned.apk"
unzip -p "$out/unsigned.apk" assets/index.html > "$out/index.html"
ZHIJING_ANDROID_HTML="$out/index.html" node --test ../Windows/tests/*.cjs
apksigner sign --ks "$KEYSTORE" --out "$out/Zhijing-Android-1.11.0.apk" "$out/unsigned.apk"
apksigner verify --verbose --print-certs "$out/Zhijing-Android-1.11.0.apk"
```

1.11.0 发布证书 SHA-256 为 `0db4d368a685e29a30b8b67957fb7a0ecde5e4cb1e405041771535588ee9dc01`。
