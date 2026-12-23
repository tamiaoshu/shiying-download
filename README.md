# 黑喵下崽

原「拾影下载」，适用于 Windows 和 Apple 芯片 Mac 的本地视频下载工具。

**[打开下载页](https://tamiaoshu.github.io/shiying-download/)**

## 下载安装

| 系统 | 推荐下载 | 其他下载 |
| --- | --- | --- |
| Windows 10 / 11 · x64 | [2.1.17 安装程序 EXE](https://github.com/tamiaoshu/shiying-download/releases/download/windows-v2.1.17/HeiMiao-2.1.17-Windows-x64-Setup.exe) | [免安装 ZIP](https://github.com/tamiaoshu/shiying-download/releases/download/windows-v2.1.17/HeiMiao-2.1.17-Windows-x64-Portable.zip) · [校验值](https://github.com/tamiaoshu/shiying-download/releases/download/windows-v2.1.17/SHA256SUMS-Windows-2.1.17.txt) |
| macOS 14 及以上 · Apple 芯片 · 抖音修复版（预发布） | [2.0.14 修复版 DMG](https://github.com/tamiaoshu/shiying-download/releases/download/macos-v2.0.14-repair/HeiMiao-2.0.14-macOS-arm64-Repair.dmg) | [备用 ZIP](https://github.com/tamiaoshu/shiying-download/releases/download/macos-v2.0.14-repair/HeiMiao-2.0.14-macOS-arm64-Repair.zip) · [校验值](https://github.com/tamiaoshu/shiying-download/releases/download/macos-v2.0.14-repair/SHA256SUMS-macOS-2.0.14-Repair.txt) |
| macOS 14 及以上 · Apple 芯片 · 原版 | [2.0.13 安装程序 DMG](https://github.com/tamiaoshu/shiying-download/releases/download/macos-v2.0.13/HeiMiao-2.0.13-macOS-arm64.dmg) | [备用 ZIP](https://github.com/tamiaoshu/shiying-download/releases/download/macos-v2.0.13/HeiMiao-2.0.13-macOS-arm64.zip) · [校验值](https://github.com/tamiaoshu/shiying-download/releases/download/macos-v2.0.13/SHA256SUMS-macOS-2.0.13.txt) |
| Windows · Chrome / Edge 扩展 | [1.0.5 扩展 ZIP](https://github.com/tamiaoshu/shiying-download/releases/download/windows-v2.1.17/HeiMiaoBrowserExtension-1.0.5.zip) | [安装说明](windows/README.md#本机登录) |

**在 Mac 上下载抖音公开视频**，请选择 [2.0.14 修复版](https://github.com/tamiaoshu/shiying-download/releases/tag/macos-v2.0.14-repair)。打开 DMG，把「黑喵下崽修复版」拖入「应用程序」。它与原版各自保存队列和历史，默认下载到 `~/Downloads/黑喵下崽修复版`。

升级原版前请退出旧版。Windows 用户运行安装程序，或完整解压免安装版后打开 `ShiyingDownload.exe`。Mac 用户打开 DMG，把「黑喵下崽」拖入「应用程序」。新版沿用原有数据，请勿同时启动「拾影下载」和「黑喵下崽」。

首次同步浏览器登录时，在 Windows 版的「下载设置」选择 Chrome 或 Edge，点「安装浏览器扩展」，在浏览器中完成确认。手动安装时解压扩展 ZIP，选择直接包含 `manifest.json` 的 `HeiMiaoBrowserExtension` 文件夹。安装后回到黑喵下崽，选择要同步的网站。已经安装的「拾影下载」扩展仍可使用。

Mac 在「下载设置 → 登录状态」优先使用外部 Chrome，无需安装扩展。登录后，回到应用点「检查 TikTok 登录」或「更新抖音登录」。更新抖音时请使用 Chrome 默认个人资料。

Windows 安装程序未做发布者签名。Mac 原版使用固定本地签名，修复版使用临时签名，两者均未经 Apple 公证。可通过表内的 SHA-256 校验值核对文件。

Mac 发布包内含 Python、Node.js、FFmpeg、FFprobe 和 TikTok 短剧组件。快手等功能仍需 wx_channels_download。若需要借用 Chrome 会话，请在「系统设置 → 隐私与安全性 → 文件与文件夹」检查黑喵下崽对 Google Chrome 的授权。

### Mac 版抖音下载

- **2.0.14 修复版**可直接粘贴抖音公开单条视频的分享链接。没有安装、初始化或登录 DouK 时，黑喵会先尝试官方分享页。这条路径不读取浏览器登录信息，画质、水印和片尾以平台提供的内容为准。
- 已同步登录时优先使用 DouK。若 DouK 提示刷新登录，黑喵会先尝试公开分享页。关闭「下载时使用浏览器登录状态」后，抖音重试不会自动从 Chrome 刷新登录。
- **2.0.13 原版**下载抖音，以及修复版的图集、合集和登录同步功能，需要另装 [DouK 5.8 macOS ARM64](https://github.com/JoeanAmier/TikTokDownloader/releases/tag/5.8)。解压后确认主程序位于 `~/Applications/DouK-Downloader/DouK-Downloader`，先打开 DouK 并按提示完成初始化。

请只下载有权保存的内容。分享页不可用或作品限制下载时，部分链接可能无法保存。

## 构建 macOS 版

在 Apple 芯片 Mac 上安装 Xcode 命令行工具、Python 3.11 和 Node.js。开发构建默认使用当前用户的 Hermes Python 环境和本机工具，可用 `SHIYING_PYTHON` 指定解释器。对应平台的组件及版本见 [TikTok 来源](TIKTOK-SOURCES.md)、[移动端来源](MOBILE-SOURCES.md) 和 [产品说明](PRODUCT.md)。

```sh
./build.sh
```

运行 `swift Icon.swift` 可从 `AppIcon.png` 生成 Mac、Windows、扩展和下载页图标。

首次构建会从 `requirements.txt` 和 Node 锁文件安装依赖。产物在 `build/黑喵下崽.app`。本机组件依照现有项目配置安装。运行 `./build.sh --install` 可安装到本机应用目录。

运行 `./build.sh --repair` 会生成 `build/黑喵下崽修复版.app`。修复版有单独的应用标识、队列、历史和默认下载目录，可以与原版并存。已安装的外部 DouK 仍使用本机原有配置。

需要跨版本保留 macOS 隐私授权时，通过 `SHIYING_SIGN_IDENTITY` 指定黑喵下崽的固定代码签名身份。更换签名或电脑后，可能需要在系统设置中重新授权。安装器会检查新版是否符合已安装版本的签名要求。

发布构建时将 `SHIYING_MAC_RUNTIME` 指向独立的运行目录。其 `bin/` 下需要可重定位的 `python3.11`、`node`、`ffmpeg`、`ffprobe` 和 `tiktok_crawler`，`lib/python3.11/` 下需要标准库和相应的 browser-cookie3、lz4 依赖。运行目录会整体打包，须只包含分发所需的程序、依赖和许可。2.0.14 修复版沿用 2.0.13 的运行组件，版本和构建选项见包内 `Contents/Resources/runtime/licenses/SOURCES.txt`。

## 下载列表

在「添加下载 → 短剧整剧」中粘贴 TikTok、DramaGo、NetShort、DramaBox、GoodShort 或 ShortMax 任意一集的链接，确认剧名和总集数后添加整剧。主界面直接粘贴分集链接只添加当前一集。后三个平台从 Mac 2.0.13、Windows 2.1.17 起支持。

NetShort、DramaBox、GoodShort 和 ShortMax 也支持剧集目录链接。下载集数留空表示整剧，输入 14 表示第 14 集，输入 14-35 表示连续选集。GoodShort 按官网目录顺序编号。整剧重试时会检查同剧同集的本地视频，校验通过后复用。

这四个平台均通过官网识别目录。NetShort、DramaBox 和 GoodShort 优先使用官网提供的视频，缺少可用视频时尝试第三方片源 DramaFren。ShortMax 使用 DramaFren 匹配视频。匹配请求使用剧集编号、集号或分集编号等信息，不发送浏览器登录状态。实际可用集数和画质取决于片源。详见 [NetShort 下载原理和排查方法](NETSHORT.md)。

同剧分集在主列表合并显示。点击剧名进入分集列表，可按集号查看和处理下载任务。

macOS 的「作品合集」支持粘贴抖音和 TikTok 的合集页，也可从一条作品链接识别它所属的公开合集。确认作品数后下载，合集在主列表独立显示。运行 `./build.sh --preview` 可单独构建预览版，预览版使用自己的队列和下载目录。

## 测试

```sh
python3 -m unittest discover
swiftc -parse-as-library Models.swift CollectionPage.swift tests/DownloadListTests.swift -o /tmp/shiying-download-list-tests
/tmp/shiying-download-list-tests
```
