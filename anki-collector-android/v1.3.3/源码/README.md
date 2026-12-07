# Anki 采词

Android v1.3.3。用于整理单词、语法、短句和整句待办，按分类模板生成可以复制的学习材料。项目包括 Android 分享入口与设置中的 X 自动采词功能。

源码从原开发记录中的补丁恢复，已验证 Android 资源链接、Java 和 DEX 编译。应用包名为 `com.ankicollector.app`。

构建需要 JDK、Android SDK Platform 34 或更高版本，以及 Android Build Tools 34 或更高版本。将项目放在纯英文路径下，按 [build.ps1](./build.ps1) 的参数传入 `-AndroidSdk` 和 `-JavaHome`。构建脚本会使用本地签名材料生成 APK。

[原版 v1.3.3 APK](../Android/AnkiCollector-1.3.3.apk) 取自红米 K60 上已安装的应用，签名校验通过。
