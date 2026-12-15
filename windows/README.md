# 拾影下载 Windows 版

适用于 Windows 10/11 x64。当前版本 2.1.10。Mac 版继续使用原生界面。

## 使用

下载并运行 [安装程序](https://github.com/tamiaoshu/shiying-download/releases/download/windows-v2.1.10/ShiyingDownload-2.1.10-Windows-x64-Setup.exe)，按提示安装后打开桌面快捷方式。也可完整解压 [免安装 ZIP](https://github.com/tamiaoshu/shiying-download/releases/download/windows-v2.1.10/ShiyingDownload-2.1.10-Windows-x64-Portable.zip)，在解压目录中双击 ShiyingDownload.exe。安装程序未做发布者签名，可用发布页的 SHA-256 文件核对安装包。

粘贴或拖入作品网址即可加入队列。Ctrl+N添加多个分享链接，Ctrl+Shift+V粘贴并下载。红果可在添加窗口输入剧集编号，默认只下指定单集，勾选全部剧集才下整剧。

下载抖音或 TikTok 作品合集时，在添加窗口选择「作品合集」，粘贴合集中的任意作品或合集页链接。识别后会显示合集名称和作品数量。下载列表中每个合集占一行，点开可按合集顺序查看作品和重试失败项。成片统一放在「合集名 [合集 ID]」文件夹。

新成片默认统一放在系统「下载／拾影下载」，设置中可以更改。重名自动编号，历史文件保持原位；停止、重试和清空列表不会删除已保存的视频。暂停队列会先让当前任务完成。

包括抖音、TikTok 与短剧、快手、B站、YouTube、红果及其他 yt-dlp 支持的网站。网站本身的登录、网络与访问状态仍会影响结果。视频号和 PineDrama 尚未接通。

下载 TikTok 或 DramaGo 整剧时，在添加窗口切换到「短剧整剧」，粘贴任意一集的链接。点击「下载 … 集」后，同一部剧在主列表只占一行。点开可按集号查看、播放、重试分集，也可以重试这一部剧的失败分集。同剧最多同时下载 3 集，成片统一保存到「剧名 [剧集 ID]」文件夹。重试 TikTok 短剧时，会先检查下载目录，复用验证通过的同剧同集视频。

也可输入剧名或关键词并点击「搜剧名」。搜索使用本机队列记录、红果云搬的双语公开目录和 APIShort 的 PineDrama 目录。在线目录只用于查剧名和剧集 ID，点选结果后由 TikTok 校验分集链接与总集数。搜不到时仍可粘贴分集链接。

## 本机登录

已有 Chrome 或 Edge 登录时，在下载设置点「同步抖音」或「同步 TikTok」。在对应浏览器的网页标签点「拾影下载」扩展，选择「授权并同步」。同步成功后回到软件重试。若系统默认浏览器与已登录的浏览器不同，在已登录的 Chrome 或 Edge 打开同站点网页并点击扩展。

首次使用在「首次使用或其他登录方式」点「打开扩展文件夹」。在 Chrome 的 `chrome://extensions` 或 Edge 的 `edge://extensions` 中启用开发者模式，选择「加载已解压的扩展程序」，选中拾影打开的文件夹。扩展只请求本次同步的站点权限。同步后的会话保留在拾影进程内，可在设置清除，重开软件后按需再次同步。

「应用内登录抖音」与「应用内登录 TikTok」也可使用。TikTok 短剧的目录和实际播放权限分别判断。遇到会话问题时，登录后点「重试失败分集」。

Windows 默认关闭读取 Chrome，按需在设置启用。Chrome 保护机制可能使自动读取失败，也可从本机导入 Netscape 格式的 Cookie 文本。导入文件保存在当前用户应用数据目录，可在设置中移除。

运行组件随程序提供，不需要另外安装Python、Node或FFmpeg。不改系统代理或安装证书。

## 构建与来源

组件固定版本和下载SHA256见组件来源.json及源码目录的 sources.lock.json。Windows专用wheel在构建时由PyPI安装；Mac的vendor、Cookie、设置与下载历史不参与打包。GPL组件和适配源代码、许可证随软件「源码与许可」目录及运行组件提供。

开发源码位于 douk-video-tool/windows。安装固定版本 npm 依赖与 Go，执行 scripts/fetch.py、scripts/prepare.py、npm run package。使用 NSIS 生成当前用户安装包，卸载保留下载和用户设置。

## 2.1.1 修复

修复快手组件启动变量、Netscape空值Cookie处理、抖音首次启动流程及临时目录名称被组件改写的问题。Windows逐平台复验记录见源码中的 VERIFICATION-2.1.1.md。临时授权测试登录不进入安装包。
