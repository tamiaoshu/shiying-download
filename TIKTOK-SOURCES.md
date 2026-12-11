# TikTok 下载来源与验证

核对日期：2026-11-03。

- [JoeanAmier/TikTokDownloader](https://github.com/JoeanAmier/TikTokDownloader)：当前名称 DouK-Downloader，采用 5.8。已有普通 TikTok 视频和图集下载能力，本次明确展示在窗口中。
- [yt-dlp/yt-dlp](https://github.com/yt-dlp/yt-dlp)：项目当前已内置 2026.10.26，官方含 TikTok 解析器，供多网站下载使用；本次 TikTok 短剧没有使用其尚未提供的短剧解析功能。
- [hatienl0i2612/tiktok-crawler](https://github.com/hatienl0i2612/tiktok-crawler)：新增 v1.1.9 macOS ARM64 组件，安装于 `/Users/mac/Applications/TikTok-Crawler/tiktok_crawler`。MIT 许可，原始 LICENSE 与组件一起保留。

官方二进制 SHA-256：`b4e07d8f4d49ef6a619c532fdd3bf0c54595c461be84bb41615fda6abf35dc70`，安装前已校验。

支持 `https://www.tiktok.com/shortdrama/episode/<剧集ID>/<集号>`，仅下载指定单集，不把剧集 ID 当作普通视频 ID。普通视频仍调用原有 DouK，失败时尝试新增组件。官方短链接先检查跳转目标为 TikTok 单个作品，过期跳到主页的短链接会提示重新复制。

用户在本次对话已明确授权读取 Chrome Default 的 TikTok Cookie，仅用于 TikTok 官方服务。仅读取 TikTok 域名 Cookie，不显示明文；新增组件使用私有临时目录中的 0600 Cookie 文件，子进程以 0077 权限掩码运行，结束或停止后删除。菜单自动登录开关现包含 TikTok，可关闭。

验证记录：

- 普通作品 `6742501081818877190`：540×960、27.466667 秒、2,748,647 字节，含音轨，下载成功。
- 用户窗口原链接 `https://www.tiktok.com/shortdrama/episode/7699120637272429620/1`：1080×1924、121.672789 秒、10,404,552 字节，含音轨，下载成功。
- 长链接、官方 vm/vt/t 短链接和分享文本的路由检查通过；同链接去重、主页拦截、短剧集号必须大于零的检查通过。
- 上游测试样例 `https://www.tiktok.com/t/ZTRC5xgJp` 当前跳转到首页，未下载成功，不将其算作有效短链接实测。
- 已安装拾影下载 1.3.0，原生窗口混合下载普通视频与用户短剧单集，结果 2/2 成功，真实字节和速度显示正常，下载结果与最近下载均已记录。新增组件的实际下载停止测试通过，返回 130 与 cancelled；已下载短剧通过完整音视频解码，应用签名检查通过。

TikTok 短剧接口在首轮曾返回失败，随后同一授权会话解析和下载成功；不保证所有作品、所有网络或未来平台版本都能下载。
