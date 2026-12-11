# 手机短剧应用下载探索

核对日期：2026-10-30。以下是研究结果，尚未作为已支持站点发布。

## 红果

候选：[zhenyong97/hongguo-downloader](https://github.com/zhenyong97/hongguo-downloader)。完整源码为 Electron、React、Node.js，当前打包面向 Windows；原生 API、分享链接解析和媒体处理在 `src/native/hongguo.js`。可考虑只移植后端，复用拾影下载的 Mac 窗口，无需运行 Windows 版本。

需要验证的关键条件：官方 App 的实际分享链接能否解析出剧集及分集 ID，当前 App 接口是否返回有效数据，账号可访问的分集能否生成完整视频。源码使用固定设备参数、旧 App 版本和接口，不能仅据 README 判定可用。代码还有一个自称官网的 `hongguoduanju.com` 兜底数据源，目前没有核实它与官方 App 的关系，不应把该站下载成功当作官方红果 App 实测。

官方身份核对基准：[App Store 红果短剧](https://apps.apple.com/cn/app/id6451407032)，开发者 Beijing Bimo Liuxiang Technology Co., Ltd.，隐私政策位于 reading.snssdk.com。

## PineDrama

官方入口：[shortdrama.tiktok.com](https://shortdrama.tiktok.com/)，目前是手机应用下载页。不能把第三方同名网站当作这个应用。

候选：[SysAdminDoc/HushFeed](https://github.com/SysAdminDoc/HushFeed)。README 明确列出 PineDrama 47.5.3（`com.ss.android.ttmd.video`）及适用的 95 个安卓补丁；下载相关功能包括 Downloads、Advanced downloads。它是安卓应用补丁，并非能直接嵌入 Mac 的网页下载器；安装涉及重新签名及应用数据处理，当前未安装、未替换任何手机应用。

可行路线：在安卓设备内获取当前可播放内容的保存能力，再通过 USB 导入 Mac；先核验具体下载补丁对 PineDrama 当前版本是否实际可用。第三方解析 API 服务需要额外账号、可能收费，未接入。

## 设备与备用路线

本机有 adb，实测 `adb devices -l` 没有已连接安卓设备。因此尚不能验证手机 App 的下载文件、缓存格式或保存位置。离线缓存可能分片或加密，不能承诺直接改扩展名就是 MP4。

备用是手机播放后录屏，再传入 Mac，或使用 [scrcpy](https://github.com/Genymobile/scrcpy) 对已授权的安卓设备镜像录制。需要设备连接、USB 调试授权以及相应录音支持，当前未做设备配置或录屏实测。录制须按实际播放时长进行，画质、音轨和应用是否允许录制均需验证。

建议顺序：红果先验证真实 App 分享链接及可访问分集接口；PineDrama 优先验证安卓端保存并导入；录屏作为备用，不把它描述成直接下载源文件。
