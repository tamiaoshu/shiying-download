# Downie本机参考与实现边界

2026-11-03，原件 `/Applications/Downie 4.app`，4.12.14 (5250)，arm64主程序SHA256 `945cfe72ebfe1cb169388a018101e108b312b06278c10f6c6112298a9bfb57cc`。

实际使用REA检查Info.plist和编译界面。REA证据：Info `ev_f291d8ff9ee3fc81e20ae4091b8959f729c61c6a6342cd0d88e6dba5e033f198`；四份目标NIB `ev_17603f872caf95a9bb2146cea3c3204010164e6921b74d7e7d7bdc5795d3f253`。本机未配置可用的原生函数反编译provider，因此不声称复原Downie网络提取算法。

目标NIB为XUDownloadCollectionViewItem、XUFilePreferencesViewController、XUGeneralPreferencesViewController、XUHistoryCollectionViewItem，共122/75/208/94个对象。资源子集仅用于分析，6个原件逐字节哈希一致，出处见 `/tmp/shiying-downie-ui-reference-provenance.json`。工具最初有界面文档上限，只看到framework，后来通过明确资源子集取到目标界面，不将局部结果冒充完整清单。

CUA真实窗口观察：大拖放区、底部添加及提取入口、中央下载状态、右侧搜索/清完成/历史。已据此用自有SwiftUI重建下载列表、底部工具栏、添加面板、历史与设置；具体下载由已有各平台引擎和本轮红果适配承担。Downie自己的用户自定义提取窗口中的登录动画不算目标视频下载证据。

REA会话已关闭。关闭后导出的会话bundle为空，不作为原证据；原工具返回记录另外保存在 `.rea/downie-*.json`。这是交互与界面资源参考，未复制Downie品牌资源、二进制或声称所有隐藏功能与网站均已复刻。
