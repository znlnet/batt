# batt 简体中文版

适用于 Apple 芯片 MacBook 的菜单栏和命令行充电管理工具。基于 [charlie0129/batt](https://github.com/charlie0129/batt) 正式版制作，属于非官方汉化分支。保留原项目许可、命令名称和 JSON 接口。

## 安装与升级

1. 从 [最新版下载页](https://github.com/znlnet/batt/releases/latest) 下载 DMG 和 SHA256SUMS。在下载目录运行 shasum -a 256 -c SHA256SUMS，核对 DMG 对应行。
2. 打开磁盘映像，把 batt.app 拖入“应用程序”。本分支只做本地临时签名，未经 Apple 公证。请先核实来源。
3. 启动应用，从菜单栏安装或升级守护进程。控制充电需要管理员权限。避免同时运行多个充电管理工具。
4. 在快捷上限中选择目标电量。macOS 26.4 及以上也可先查看系统自带的充电上限是否满足需要。

## 命令行

使用应用内的 /Applications/batt.app/Contents/MacOS/batt 或下载独立命令行压缩包。以下示例假设 batt 已在 PATH 中。

    batt status                # 查看电池、充电模式与支持的上限
    batt limit 80              # 设为 80%
    batt charge full           # 单次充满后恢复限制
    batt disable --for=2h      # 暂停两小时
    batt disable               # 取消充电上限

部分命令受硬件和系统版本限制。卸载前先在高级菜单中卸载守护进程，再移除应用。

## 版本同步

每 6 小时检查一次上游正式发布。首次同步最新正式版，之后只接受更高版本，忽略开发提交、单独的标签、草稿和预发布。手动运行也会检查版本。构建失败可重试，成功后不会重复发布。源码与版本记录由 Actions 更新。菜单译文基于上游简体中文资源，开发日志、系统提示及部分错误可能为英文。

[上游说明](README.upstream.md) · [更新记录](https://github.com/charlie0129/batt/releases) · [构建记录](https://github.com/znlnet/batt/actions)
