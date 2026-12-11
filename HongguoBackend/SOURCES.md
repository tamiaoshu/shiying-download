# 红果后端来源与适配

检查日期：2026-11-03。

用户提供的 `红果视频下载技能包.zip` 包含 Windows 红果鉴工作流与匿名设备注册修复，并非完整的下载内核。本适配未执行其 repair.cjs，也未读取或改写任何既有红果软件配置。

上游：[jackotom/hongguo-drama](https://github.com/jackotom/hongguo-drama)，读取 main 分支的以下源码。各文件原始 Git blob SHA：

```json
{
  "hongguo.js": "fb4282d7a05b7cd61190345afd2e861d04319582",
  "app-source.js": "8e43897991c794f59b90b9bcabc0b0d7c70e277a",
  "sm3.js": "ee331445ca923b1e72313338cd06bcab724e4b17",
  "playback-device.js": "70c9473801fd29420ccf2476844ca122954b537d",
  "download-quality.js": "7e99de94a6b323842eacf349bcc21e8531f704f0",
  "web-media-guard.js": "af5d000cf1bd06a43117fb8fe2360f3f11308d18",
  "hongguo-app-search.js": "f9b103748d696913385e6d87d04e950e45d9b250"
}
```

GPL-3.0-only；原项目 NOTICE、THIRD-PARTY-NOTICES、GPL 正文及涉及的第三方许可证随目录保留。playback-device.js 为技能包原模块的上游来源；app-source.js 自身注释还记录 drpys 和 hongguoTV 的改编归属。

本地修改：

- 新增 bridge.cjs，提供逐行 JSON 的解析、单集/整剧下载、真实传输进度和分集结果。
- app-source.js 的官方签名器增加白名单内的 preload 分集接口；新增 fetchAppEpisodes，仅接受请求剧集的对应分集，不取字典第一项冒充目标。
- 下载取流仅调用红果官方 fqnovel.com/snssdk.com App 接口和 qznovelvod.com、fqnovelvod.com、douyinvod.com 媒体域名，不使用账号 Cookie 或真实设备身份。新建匿名设备仅保留在进程内。
- 普通系统 DNS 优先。若且仅若硬白名单媒体域名的返回仅含 Fake-IP（198.18/19）与正常公网地址，则使用 `https://1.1.1.1/dns-query` 或 `https://223.5.5.5/resolve` 的 HTTPS DNS 返回真实公网 A 地址；仍拒绝私网地址，保留 TLS 证书校验，不修改系统代理。仅用于媒体域名，未放宽分享网页的地址检查。
- 没有启用上游其他站源、账号同步、登录窗口、第三方备用解析服务或 Electron 自动更新/统计功能。
- 编码和 MP4 解密复用上游原实现，不把文件传输成功当作可播放验证。
- Native 模块需要 Node 18+；本机使用 /opt/homebrew/bin/node 24.1.0。唯一 npm 运行依赖固定为 axios 1.20.0，保留 package-lock.json。

整剧链接下载对应剧集；通过 `episode`、`episode_index`、`vid_index` 查询参数指定单集，通过 `vid` 或 `/player/<series>/<vid>` 指定准确分集。内部桥接可用独立 episode 整数字段选集。账号和付费等权限仍由平台决定，业务拒绝时返回明确失败。

拾影下载内部明确地址：`hongguo://series/<seriesid>?episode=<N>`。剧集号为 6–30 位数字，N 为 1–9999 的正整数；省略 episode 表示对应整剧。内部协议不联网，只在解析后将剧集号交给同一官方 App API。拒绝第 0 集、重复 episode、未知查询参数、账号密码、端口及片段。

## 本次真实验证

通过官方 App 搜索接口取得《分家只给破船，我靠出海打渔暴富》（series_id `7686141621909326873`，70 集），明确只请求第 6 集 `7686196680818953240`。官方加签分集、匿名设备注册、取流、CDN 下载与 MP4 解密链路成功，输出文件：

`分家只给破船，我靠出海打渔暴富 第6集 [7686196680818953240].mp4`

本地验证：14,346,128 字节、145.641995 秒、1080×1920、HEVC 画面与 AAC 音轨；ffprobe 检查及完整 FFmpeg 解码均通过。该样本与包内 Windows 工作流中的 90.42 秒样本不同，不能混写。

另验证源码语法、拒绝非允许站源、拒绝第 0 集，以及明确剧集 ID / 第 6 集的离线参数解析。手机分享短链接的实际重定向尚无用户样本，未声称所有分享格式均已通过实测。
