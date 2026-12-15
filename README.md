# 拾影下载

拾影是本地视频下载工具。macOS 版使用 SwiftUI，Windows 版构建说明见 [windows/README.md](windows/README.md)。

## 下载安装

| 系统 | 安装包 | 其他下载 |
| --- | --- | --- |
| macOS 14 及以上 · Apple 芯片 | [2.0.9 DMG](https://github.com/tamiaoshu/shiying-download/releases/download/macos-v2.0.9/ShiyingDownload-2.0.9-macOS-arm64.dmg) | [ZIP](https://github.com/tamiaoshu/shiying-download/releases/download/macos-v2.0.9/ShiyingDownload-2.0.9-macOS-arm64.zip) · [说明和校验值](https://github.com/tamiaoshu/shiying-download/releases/tag/macos-v2.0.9) |
| Windows 10/11 · x64 | [2.1.10 安装程序](https://github.com/tamiaoshu/shiying-download/releases/download/windows-v2.1.10/ShiyingDownload-2.1.10-Windows-x64-Setup.exe) | [免安装 ZIP](https://github.com/tamiaoshu/shiying-download/releases/download/windows-v2.1.10/ShiyingDownload-2.1.10-Windows-x64-Portable.zip) · [扩展和校验值](https://github.com/tamiaoshu/shiying-download/releases/tag/windows-v2.1.10) |
| Windows · Chrome / Edge 扩展 | [浏览器扩展 1.0.2 ZIP（约 3 KB）](https://github.com/tamiaoshu/shiying-download/releases/download/windows-v2.1.13/ShiyingBrowserExtension-1.0.2.zip) | [扩展源码文件夹](windows/browser-extension) · [安装说明](windows/README.md#本机登录) |

手动安装扩展时，先解压扩展 ZIP，再在浏览器的「加载已解压的扩展程序」中选择直接包含 `manifest.json` 的 `ShiyingBrowserExtension` 文件夹。请保留该文件夹。

首次使用 Chrome 或 Edge 同步登录时，可试用 [Windows 2.1.13 预览版](https://github.com/tamiaoshu/shiying-download/releases/tag/windows-v2.1.13)。在「下载设置」选择浏览器，点「安装浏览器扩展」，按指引在浏览器中确认。暂停队列后可单独重试一集并检查具体错误。[2.1.11 预览版](https://github.com/tamiaoshu/shiying-download/releases/tag/windows-v2.1.11) 仍可下载，上表保留正式版入口。

升级前先退出拾影。Mac 请将应用拖到「应用程序」或替换原位置的旧版。Mac 包使用固定本地签名，未经 Apple 公证。Windows 安装程序未做发布者签名。请在发布页核对 SHA-256。

Mac 发布包内含 Python、Node.js、FFmpeg、FFprobe 和 TikTok 短剧组件。使用抖音或快手等功能仍需对应的 DouK 或 wx_channels_download 组件。若需要借用 Chrome 会话，请在「系统设置 → 隐私与安全性 → 文件与文件夹 → 拾影下载」检查 Google Chrome 授权。Windows 可在下载设置中同步 Chrome 或 Edge 登录，见 [Windows 使用说明](windows/README.md)。

## 构建 macOS 版

在 Apple 芯片 Mac 上安装 Xcode 命令行工具、Python 3.11 和 Node.js。开发构建默认使用当前用户的 Hermes Python 环境和本机工具，可用 `SHIYING_PYTHON` 指定解释器。对应平台的组件及版本见 [TikTok 来源](TIKTOK-SOURCES.md)、[移动端来源](MOBILE-SOURCES.md) 和 [产品说明](PRODUCT.md)。

```sh
./build.sh
```

首次构建会从 `requirements.txt` 和 Node 锁文件安装依赖。产物在 `build/拾影下载.app`。本机组件依照现有项目配置安装。运行 `./build.sh --install` 可安装到本机应用目录。

需要跨版本保留 macOS 隐私授权时，通过 `SHIYING_SIGN_IDENTITY` 指定拾影的固定代码签名身份。更换签名或电脑后，可能需要在系统设置中重新授权。安装器会检查新版是否符合已安装版本的签名要求。

发布构建时将 `SHIYING_MAC_RUNTIME` 指向独立的运行目录。其 `bin/` 下需要可重定位的 `python3.11`、`node`、`ffmpeg`、`ffprobe` 和 `tiktok_crawler`，`lib/python3.11/` 下需要标准库和相应的 browser-cookie3、lz4 依赖。运行目录会整体打包，须只包含分发所需的程序、依赖和许可。2.0.9 的组件版本和构建选项见包内 `Contents/Resources/runtime/licenses/SOURCES.txt`。

## 下载列表

在「添加下载 → 短剧整剧」中粘贴 TikTok 或 DramaGo 任意一集的链接，确认剧名和总集数后添加整剧。在主界面直接粘贴分集链接仅添加单集。TikTok 分集重试时会优先复用同剧同集且媒体校验通过的本地视频。目录可识别时，实际下载仍取决于每集的播放权限和网络状态。

TikTok 和 DramaGo 的同剧分集在主列表合并显示。点击剧名进入分集列表，可按集号查看和处理下载任务。

macOS 的「作品合集」支持粘贴抖音和 TikTok 的合集页，也可从一条作品链接识别它所属的公开合集。确认作品数后下载，合集在主列表独立显示。运行 `./build.sh --preview` 可单独构建预览版，预览版使用自己的队列和下载目录。

## 测试

```sh
python3 -m unittest discover
swiftc -parse-as-library Models.swift CollectionPage.swift tests/DownloadListTests.swift -o /tmp/shiying-download-list-tests
/tmp/shiying-download-list-tests
```
