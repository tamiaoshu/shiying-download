# Windows 2.1.0 本机验收

日期：2026-11-03。环境：Windows 11 ARM，Parallels虚拟机，x64成品兼容运行；没有声明物理x64或Windows10实测。

- 自带Python3.13.9，不依赖系统Python。官方组件SHA256已校验并记录sources.lock.json，Windows wheel依赖单独安装，Mac原生二进制与账号配置未打包。
- Windows真实公开MP4下载成功，960×540、5.055秒、1,128,375字节、有音轨；重复下载自动编号并保留原件。
- Windows原生窗口添加公开MP4，正常显示真实缩略图和完成状态，默认系统下载目录在本虚拟机映射到Mac共享下载目录，已成功平铺发布，无覆盖。
- Windows原生窗口直接粘贴TikTok普通作品6742501081818877190成功，540×960、27.466667秒、2,748,647字节、含音轨；完整FFmpeg解码通过。
- Windows已安装内核调用红果官方来源，第6集7686196680818953240下载及解密成功，1080×1920、145.641995秒、14,346,128字节、含声音；Windows FFmpeg完整解码通过。
- Windows实际停止测试返回130/cancelled，任务隐藏目录已清理，DouK/TikTok子进程无残留。
- 初次TikTok测试出现网络超时，Windows普通作品改为直接交crawler且上限600秒后上述原生窗口复验成功。Mac原有分流和超时保持。
- 首轮界面发现SVG图标与控件id冲突，已统一icon-前缀并新增编号唯一回归测试。修复后真实任务恢复显示，添加红果编号面板及主窗口直接粘贴已操作验证。
- 安装程序/免安装ZIP已生成，最终安装Exit=0；独立测试目录中安装、卸载通过，额外放入的合成user-note.txt保留；最后重新安装到当前Windows用户的Programs目录，桌面快捷方式可用。
- 完成评审唯一文档项已修复并得到ship，该复核仅覆盖原列文档问题。根PRODUCT.md、DESIGN.md已同步Mac/Windows归属及权限边界，旧sidecar漂移未擅自修复。
- 共享Mac下载核心真实公开MP4回归通过，Mac已安装2.0.0应用未替换。

截图：../.impeccable/review/windows/desktop.png、hongguo.jpg、final.jpg。匿名Windows测试未读取Chrome Cookie；新用户需要登录时须主动开启或导入。B站/YouTube/快手/抖音已移植入口与组件，但本轮未把Mac历史成功记录当作Windows逐站实测。TikTok短剧也未在Windows单独实测。视频号和PineDrama未接通。
