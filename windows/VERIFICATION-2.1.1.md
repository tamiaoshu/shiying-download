# Windows 2.1.1 逐平台窗口复验

2026-11-03，Windows 11 ARM 虚拟机运行 x64 成品。五个平台均从软件窗口实际提交并下载；结果不沿用 Mac 历史记录。

| 平台 | 分辨率 | 时长 | 文件字节 | 画面／声音完整检查 |
|---|---|---:|---:|---|
| 红果 | 1080×1920 | 145.64 秒 | 14346128 | 通过 |
| B站 | 1280×720 | 90.30 秒 | 12285806 | 通过 |
| 快手 | 720×1280 | 75.50 秒 | 16079409 | 通过 |
| YouTube | 320×240 | 18.95 秒 | 629172 | 通过 |
| 抖音 | 1920×1080 | 300.01 秒 | 11066075 | 通过 |

红果使用添加窗口的剧集编号 7686141621909326873、第 6 集；B站 BV1bK411W797；快手 3x2initstp6sw2m；YouTube jNQXAC9IVRw；抖音使用用户此前分享的 Jq_u1wQhj-Q 官方短链。所有成片都经过 Windows FFmpeg 完整音视频解码。

修复：

- 快手启动变量拼写错误导致组件不能启动，改为实际二进制路径。
- Netscape 导入中的无值 Cookie 曾使整组登录拼接失败；只保留可序列化条目，并验证对应域名隔离。
- 全新 DouK 只输入 q 会停在首次语言流程，下载菜单编号会被误读；按同版本既有使用流程完成中文初始化后再执行下载。
- 上游会清理 folder_name 开头的点，导致文件落在隐藏临时目录外、成片被误报失败；改为任务根目录内固定 media 子目录，再统一平铺发布。

依据：DouK 5.8 官方源码 [首次启动](https://github.com/JoeanAmier/TikTokDownloader/blob/5.8/src/application/TikTokDownloader.py)、[参数清理](https://github.com/JoeanAmier/TikTokDownloader/blob/5.8/src/config/parameter.py)。

按用户本次明确授权，将 Mac 对应站点会话临时导入本机 Windows 复测。测试后已在软件设置移除导入，删除 Windows 私有中转文件与 Mac 共享盘副本；原 Mac Chrome 数据未修改，浏览器自动读取开关仍关闭。构建运行环境没有 cookies.txt 或用户 settings.json。

新增 Cookie 无值／跨域隔离回归测试通过；原界面唯一编号回归测试通过。没有改变 Mac 已安装应用、系统代理或证书。失败测试留下的非隐藏临时目录已归档到项目 .backups，未移动历史成片。

窗口完成截图：../.impeccable/review/windows-retest/all-five-success.jpg；红果单独完成截图：hongguo-complete.jpg。原始数值记录 verification-2.1.1.json。

本次只确认上述五个真实样本；站点和账号状态仍会影响其他链接。视频号、PineDrama 未新增可用声明。
