#import "native_internal.h"

static void SetTooltip(BattMenuController *controller, BattMenuItem item, NSString *tooltip) {
    [controller item:item].toolTip = tooltip;
}

void BattApplyTooltips(BattMenuController *controller) {
    SetTooltip(controller, BattItemPowerFlow,
        @"蓝色为外接供电，橙色为电池供电，绿色为充电。功率约每 3 秒刷新。");
    SetTooltip(controller, BattItemUpgrade,
        @"你的 batt 守护进程与当前客户端版本不兼容，需要升级。通常是新客户端版本要求新版守护进程所致。可运行以下命令升级 batt 守护进程。");
    SetTooltip(controller, BattItemInstall,
        @"安装 batt 守护进程。它是负责控制充电的组件。由于控制充电属于特权操作，安装时需要输入密码。");
    SetTooltip(controller, BattItemChargeOnce,
        @"一次性充电，不改变你的充电上限。\n\n\"立即充至 <上限>%\" 会立刻开始充电，即使当前电量处于上下限之间，并在达到上限时停止。\n\n\"充满一次\" 会充至 100%，然后自动恢复你的上限。\n\n一次性充电在重启后仍然有效。可在此取消，或设置一个充电上限来取消它。");
    SetTooltip(controller, BattItemMagSafe,
        @"让 batt 控制 MagSafe 指示灯以反映 MacBook 的充电状态（或强制关闭）。\n\n注意：MacBook 需配有 MagSafe 指示灯才能使用此功能。");
    SetTooltip(controller, BattItemMagSafeEnabled,
        @"开启 MagSafe 指示灯控制。指示灯将反映充电状态：\n\n- 绿色：已停止充电。\n- 橙色：正在充电。\n- 熄灭：被强制关闭，或唤醒后充电控制生效期间暂时熄灭。");
    SetTooltip(controller, BattItemMagSafeDisabled,
        @"关闭 MagSafe 指示灯控制。指示灯将保持默认状态（通常为橙色）。");
    SetTooltip(controller, BattItemMagSafeAlwaysOff,
        @"强制 MagSafe 指示灯始终熄灭，无论充电状态如何。");
    SetTooltip(controller, BattItemPreventIdleSleep,
        @"启用上限且正在充电时阻止闲置睡眠。无法阻止合盖或手动睡眠，可配合 disable-charging-pre-sleep。");
    SetTooltip(controller, BattItemDisableChargingPreSleep,
        @"设置启用充电上限时，是否在休眠前停止充电。\n\n如\"充电时防止闲置休眠\"所述，电脑休眠时 batt 会被 macOS 暂停，无法继续控制充电。此选项会在休眠前立即停止充电，避免休眠期间过度充电，即使当时电量仍低于上限。");
    SetTooltip(controller, BattItemPreventSystemSleep,
        @"设置充电期间是否阻止系统休眠（实验性）。\n\n此选项让 macOS 在满足以下全部条件时创建电源断言以阻止休眠：\n\n1) 正在充电\n2) 已启用充电上限\n3) 电脑已连接充电器。\n因此充电完成 / 断开充电器后，电脑即可正常休眠。\n\n作用类似\"防止闲置休眠\"，但对手动休眠同样有效。\n\n注意：使用此功能时，请关闭\"休眠前停止充电\"和\"充电时防止闲置休眠\"。");
    SetTooltip(controller, BattItemPreventSleepOnAdapterDisable,
        @"设置关闭适配器供电时，是否通过临时禁用系统休眠来保持合盖模式（Clamshell）运行。\n\n这会在适配器供电关闭期间阻止一切休眠（不仅是闲置休眠），让强制放电和自动校准可在合盖状态下继续。适配器供电恢复后，batt 会自动恢复原有的休眠设置。\n\n警告：Mac 可能在合盖状态下保持唤醒，在包内过热，或拔掉电源无人看管时耗尽电量至 0%。");
    SetTooltip(controller, BattItemNoDrain,
        @"macOS 27 原生模式下的实验性选项。电量高于上限时保持外部供电，而非使用电池放电。\n\n更改此策略会重启 powerd。batt 会先等待其他应用的休眠断言结束，期间使用常规原生上限。");
    SetTooltip(controller, BattItemForceDischarge,
        @"切断外部供电改用电池供电，可无限期或指定时长。临时强制放电结束后，batt 会自动恢复适配器供电。\n\n注意：如果使用合盖模式（MacBook 接外接显示器并合上盖子），*切断供电将导致 Mac 休眠*，除非启用\"关闭适配器时阻止休眠\"。这是 macOS 的限制。虽有办法规避，但不推荐大多数用户使用。");
    SetTooltip(controller, BattItemAutoCalibration,
        @"校准功能会按照最佳实践自动充放电，帮助你校准电池。\n\nbatt 会在整个校准过程中阻止闲置休眠。合上盖子或主动选择\"睡眠\"仍可能强制休眠。\n\n建议每隔几个月运行一次校准。");
    SetTooltip(controller, BattItemUninstall,
        @"卸载 batt 守护进程。此操作会从系统中移除 batt 守护进程，需要输入密码。\n\n卸载后，系统将不再控制充电，Mac 会正常充至 100%。菜单栏应用仍会保留，但所有选项将被禁用。可通过移到废纸篓删除菜单栏应用。");
    SetTooltip(controller, BattItemDisableLimit,
        @"关闭电池充电上限，让 Mac 充至 100%，可无限期或指定时长。临时关闭结束后，batt 会自动恢复你当前的上限。");
    SetTooltip(controller, BattItemQuit,
        @"退出 batt 菜单栏应用，但保持 batt 守护进程运行。\n\n由于守护进程仍在运行，batt 可继续控制充电。适用于不想显示菜单栏图标、但仍想使用 batt 的场景。客户端未运行时，可通过命令行 (batt) 修改设置。要阻止菜单栏应用开机自启，可在\"系统设置 → 通用 → 登录项与扩展\"中移除 batt.app（请勿移除 batt 守护进程）。\n\n如需 batt 停止控制充电，可使用\"关闭充电上限\"命令。如需卸载，可在\"高级\"菜单中使用\"卸载守护进程\"命令。");
}
