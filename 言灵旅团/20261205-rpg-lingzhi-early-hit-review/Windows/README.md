# 铃枝 Windows 隔离试玩文件

先读[操作手册](../操作手册.md)。从本目录下载表内文件，放在同一个文件夹。有了 [Windows 正式基准 ZIP](https://github.com/yangbaoliang980-sudo/mobile-projects/releases/download/downloads-2026-12-07/YanlingBrigade-Windows-20261202-230324.zip)，即可用 PowerShell 组装。本版的 `ReviewData` 素材由三个分卷组成，三个 ZIP 均需下载，保留文件名即可。

| 文件 | 用途 |
| --- | --- |
| [Prepare-Review.ps1](./Prepare-Review.ps1?raw=1) | 解包指定正式 ZIP 到新目录并组装试玩 |
| [Review.py](./Review.py?raw=1) · [review_game.pyw](./review_game.pyw?raw=1) | 构建差量、生成独立试玩入口及启动游戏 |
| [manifest.json](./manifest.json?raw=1) | 基准和文件散列 |
| [Runtime-Overlay.zip](./Runtime-Overlay.zip?raw=1) | Unity 程序集和离线后端差量 |
| [Review-Data-1.zip](./Review-Data-1.zip?raw=1) · [Review-Data-2.zip](./Review-Data-2.zip?raw=1) · [Review-Data-3.zip](./Review-Data-3.zip?raw=1) | 铃枝实际动作、UB、可编辑稿与试玩素材 |
