# 小红书视频下载（2026-11-17）

本机 Mac 版 2.0.1 已安装。复用现有 yt-dlp 下载、进度、发布和媒体检查，新增 Xiaohongshu.py 适配公开移动分享页；未添加第三方解析服务或读取小红书 Cookie。

支持 xhslink.cn / xhslink.com 短链及单篇笔记地址，保留分享令牌，兼容移动版 noteData.data.noteData 和桌面版 note.noteDetailMap。图文笔记及登录验证返回明确失败说明。只按页面返回的视频流下载，不承诺原始画质或所有笔记均可访问。

参考项目：
- https://github.com/yt-dlp/yt-dlp/blob/master/yt_dlp/extractor/xiaohongshu.py ：现有依赖有桌面版解析器，本次补公开移动版结构。
- https://github.com/JoeanAmier/XHS-Downloader ：独立小红书下载项目，支持 API 与命令行，GPL-3.0；本次未引入。

验收：4 项小红书回归及已有 Cookie 筛选测试通过；Swift 编译、安装后严格签名检查通过；用户给定短链在原生窗口重试成功，26,333,872 字节、720×996、644.278 秒、有音轨。适配器下载样本完整音视频解码通过。安装时保留安装版其他平台已有补丁，更新前备份位于本次聊天 work 目录。

Windows 仅更新后续打包的模块清单，本次未构建或验收 Windows 成品。
