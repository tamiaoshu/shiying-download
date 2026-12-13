# 拾影下载

拾影是本地视频下载工具。macOS 版使用 SwiftUI，Windows 版构建说明见 [windows/README.md](windows/README.md)。

## 构建 macOS 版

在 Apple 芯片 Mac 上安装 Xcode 命令行工具、Python 3.11 和 Node.js。当前应用运行时复用这台机器的 Hermes Python 环境和本机工具。对应平台的组件及版本见 [TikTok 来源](TIKTOK-SOURCES.md)、[移动端来源](MOBILE-SOURCES.md) 和 [产品说明](PRODUCT.md)。

```sh
./build.sh
```

首次构建会从 `requirements.txt` 和 Node 锁文件安装依赖。产物在 `build/拾影下载.app`。本机组件依照现有项目配置安装。运行 `./build.sh --install` 可安装到本机应用目录。

需要跨版本保留 macOS 隐私授权时，通过 `SHIYING_SIGN_IDENTITY` 指定拾影的固定代码签名身份。首次改用固定签名后，由用户在系统对话框授权。安装器会检查新版是否符合已安装版本的签名要求。

## 下载列表

TikTok 和 DramaGo 的同剧分集在主列表合并显示。点击剧名进入分集列表，可按集号查看和处理下载任务。

macOS 的「作品合集」支持粘贴抖音和 TikTok 的合集页，也可从一条作品链接识别它所属的公开合集。确认作品数后下载，合集在主列表独立显示。运行 `./build.sh --preview` 可单独构建预览版，预览版使用自己的队列和下载目录。

## 测试

```sh
python3 -m unittest discover
swiftc -parse-as-library Models.swift CollectionPage.swift tests/DownloadListTests.swift -o /tmp/shiying-download-list-tests
/tmp/shiying-download-list-tests
```
