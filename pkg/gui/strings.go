package gui

const (
	fullChargeOverrideTooltip      = "macOS 可能为维护电池而充至 100%。"
	disableLimitTooltip            = "关闭电池充电上限，让 Mac 充至 100%，可无限期或指定时长。临时关闭结束后，batt 会自动恢复你当前的上限。"
	disableLimitScheduledTooltip   = "充电上限正被临时关闭。要取消该计划，请设置一个充电上限。"
	forceDischargeTooltip          = "切断电源适配器供电，改用电池供电，可无限期或指定时长。临时强制放电结束后，batt 会自动恢复适配器供电。"
	forceDischargeScheduledTooltip = "强制放电正在临时进行中。要取消计划并恢复外部供电，请选择\"停止强制放电\"。"
	quitTooltipInstalled           = "退出 batt 菜单栏应用，但保持 batt 守护进程运行。\n\n由于守护进程仍在运行，batt 可继续控制充电。适用于不想显示菜单栏图标、但仍想使用 batt 的场景。客户端未运行时，可通过命令行 (batt) 修改设置。要阻止菜单栏应用开机自启，可在\"系统设置 → 通用 → 登录项与扩展\"中移除 batt.app（请勿移除 batt 守护进程）。\n\n如需 batt 停止控制充电，可使用\"关闭充电上限\"命令。如需卸载，可在\"高级\"菜单中使用\"卸载守护进程\"命令。"
	quitTooltipNotInstalled = "退出 batt 菜单栏应用。"
)
