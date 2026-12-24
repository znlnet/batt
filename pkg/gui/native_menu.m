#import "native_internal.h"

static const NSTimeInterval BattMenuUpdateInterval = 60.0;

static NSMenuItem *ActionItem(BattMenuController *controller,
                              NSString *title,
                              NSString *key,
                              BattMenuItem identifier) {
    NSMenuItem *item = [[[NSMenuItem alloc] initWithTitle:title
                                                  action:@selector(menuAction:)
                                           keyEquivalent:key] autorelease];
    item.target = controller;
    item.tag = identifier;
    [controller rememberItem:item as:identifier];
    return item;
}

static NSMenuItem *DisplayItem(BattMenuController *controller,
                               NSString *title,
                               BattMenuItem identifier,
                               BOOL enabled) {
    NSMenuItem *item = [[[NSMenuItem alloc] initWithTitle:title
                                                  action:@selector(noop:)
                                           keyEquivalent:@""] autorelease];
    item.target = controller;
    item.tag = identifier;
    item.enabled = enabled;
    [controller rememberItem:item as:identifier];
    return item;
}

static NSMenu *AddSubmenu(BattMenuController *controller,
                          NSMenu *parent,
                          NSString *title,
                          BattMenuItem identifier) {
    NSMenu *submenu = [[[NSMenu alloc] initWithTitle:title] autorelease];
    submenu.autoenablesItems = NO;
    NSMenuItem *item = [[[NSMenuItem alloc] initWithTitle:title
                                                  action:nil
                                           keyEquivalent:@""] autorelease];
    item.submenu = submenu;
    [controller rememberItem:item as:identifier];
    [parent addItem:item];
    return submenu;
}

@implementation BattMenuController

- (instancetype)initWithHandle:(uintptr_t)handle version:(NSString *)version {
    self = [super init];
    if (self) {
        _handle = handle;
        _items = [[NSMutableDictionary alloc] init];
        _menu = [[NSMenu alloc] initWithTitle:@"batt"];
        _menu.autoenablesItems = NO;
        _menu.delegate = self;
        _statusItem = [[[NSStatusBar systemStatusBar]
            statusItemWithLength:NSVariableStatusItemLength] retain];

        BattBuildMenu(self, version);
        BattApplyTooltips(self);
        _statusItem.menu = _menu;
        _motion = [[BattMotion alloc] initWithItem:_statusItem menu:_menu];
        [self setStatusIconInstalled:NO capable:NO needsUpgrade:NO];
    }
    return self;
}

- (void)dealloc {
    [_motion stop];
    [_motion release];
    [_timer invalidate];
    [_timer release];
    _menu.delegate = nil;
    [[NSStatusBar systemStatusBar] removeStatusItem:_statusItem];
    [_statusItem release];
    [_menu release];
    [_items release];
    [super dealloc];
}

- (NSMenuItem *)item:(BattMenuItem)item {
    return [_items objectForKey:[NSNumber numberWithInteger:item]];
}

- (void)rememberItem:(NSMenuItem *)item as:(BattMenuItem)identifier {
    [_items setObject:item forKey:[NSNumber numberWithInteger:identifier]];
}

- (void)menuAction:(NSMenuItem *)sender {
    BattMenuItem identifier = (BattMenuItem)sender.tag;
    switch (identifier) {
        case BattItemMagSafeEnabled:
        case BattItemMagSafeDisabled:
        case BattItemMagSafeAlwaysOff:
            [self item:BattItemMagSafeEnabled].state = identifier == BattItemMagSafeEnabled
                ? NSControlStateValueOn : NSControlStateValueOff;
            [self item:BattItemMagSafeDisabled].state = identifier == BattItemMagSafeDisabled
                ? NSControlStateValueOn : NSControlStateValueOff;
            [self item:BattItemMagSafeAlwaysOff].state = identifier == BattItemMagSafeAlwaysOff
                ? NSControlStateValueOn : NSControlStateValueOff;
            break;
        case BattItemPreventIdleSleep:
        case BattItemDisableChargingPreSleep:
        case BattItemPreventSystemSleep:
        case BattItemPreventSleepOnAdapterDisable:
        case BattItemNoDrain:
            sender.state = sender.state == NSControlStateValueOff
                ? NSControlStateValueOn : NSControlStateValueOff;
            break;
        default:
            break;
    }
    battMenuAction(_handle, identifier, sender.state == NSControlStateValueOn);
    [_motion refresh];
}

- (void)noop:(NSMenuItem *)sender {
    (void)sender;
}

- (void)menuWillOpen:(NSMenu *)menu {
    (void)menu;
    battMenuWillOpen(_handle);
    [_motion refresh];
    self.timer = [NSTimer timerWithTimeInterval:BattMenuUpdateInterval
                                        target:self
                                      selector:@selector(timerTick:)
                                      userInfo:nil
                                       repeats:YES];
    [[NSRunLoop mainRunLoop] addTimer:self.timer forMode:NSRunLoopCommonModes];
}

- (void)menuDidClose:(NSMenu *)menu {
    (void)menu;
    [self.timer invalidate];
    self.timer = nil;
}

- (void)timerTick:(NSTimer *)timer {
    (void)timer;
    battMenuTimerFired(_handle);
}

- (void)setStatusIconInstalled:(BOOL)installed
                       capable:(BOOL)capable
                  needsUpgrade:(BOOL)needsUpgrade {
    if (_motion) {
        _motion.warning = !installed ? @"守护进程未安装或不可用" : !capable ? @"本机不支持充电控制" : needsUpgrade ? @"守护进程需要升级" : nil;
        [_motion refresh];
        return;
    }
    NSString *symbol = @"minus.plus.batteryblock";
    NSString *description = @"batt 图标";
    if (!installed) {
        symbol = @"batteryblock.slash";
        description = @"batt 守护进程未安装";
    } else if (!capable) {
        symbol = @"minus.plus.batteryblock.exclamationmark";
        description = @"本机无法运行 batt";
    } else if (needsUpgrade) {
        symbol = @"fluid.batteryblock";
        description = @"batt 需要升级";
    }
    self.statusItem.button.image = [NSImage imageWithSystemSymbolName:symbol
                                            accessibilityDescription:description];
}

- (void)setPowerItem:(BattMenuItem)item label:(NSString *)label value:(double)value {
    NSColor *color = NSColor.labelColor;
    char sign = ' ';
    if (![label isEqualToString:@"系统"]) {
        if (value > 0) {
            color = NSColor.systemGreenColor;
            sign = '+';
        } else if (value < 0) {
            color = NSColor.systemRedColor;
            sign = '-';
        }
    }

    NSString *labelWithColon = [label stringByAppendingString:@":"];
    NSString *text = [NSString stringWithFormat:@"%-8s %c%7.2fW",
                      labelWithColon.UTF8String, sign, fabs(value)];
    NSMutableAttributedString *attributed = [[[NSMutableAttributedString alloc]
        initWithString:text] autorelease];
    NSRange labelRange = NSMakeRange(0, 9);
    NSRange valueRange = NSMakeRange(9, text.length - 9);
    [attributed addAttribute:NSForegroundColorAttributeName
                       value:NSColor.secondaryLabelColor
                       range:labelRange];
    [attributed addAttribute:NSForegroundColorAttributeName value:color range:valueRange];
    [attributed addAttribute:NSFontAttributeName
                       value:[NSFont monospacedSystemFontOfSize:12 weight:NSFontWeightRegular]
                       range:NSMakeRange(0, text.length)];
    [self item:item].attributedTitle = attributed;
}

@end

void BattBuildMenu(BattMenuController *controller, NSString *version) {
    NSMenu *root = controller.menu;
    NSMenu *power = AddSubmenu(controller, root, @"电量流向", BattItemPowerFlow);
    [power addItem:DisplayItem(controller, @"", BattItemPowerSystem, YES)];
    [power addItem:DisplayItem(controller, @"", BattItemPowerAdapter, YES)];
    [power addItem:DisplayItem(controller, @"", BattItemPowerBattery, YES)];
    [controller setPowerItem:BattItemPowerSystem label:@"系统" value:0];
    [controller setPowerItem:BattItemPowerAdapter label:@"电源适配器" value:0];
    [controller setPowerItem:BattItemPowerBattery label:@"电池" value:0];

    [root addItem:ActionItem(controller, @"升级守护进程…", @"u", BattItemUpgrade)];
    [root addItem:ActionItem(controller, @"安装守护进程…", @"i", BattItemInstall)];
    [root addItem:DisplayItem(controller, @"加载中…", BattItemState, NO)];
    [root addItem:DisplayItem(controller, @"加载中…", BattItemCurrentLimit, NO)];
    NSMenuItem *nativeLimitNotice = DisplayItem(controller, @"", BattItemNativeLimitNotice, NO);
    nativeLimitNotice.hidden = YES;
    [root addItem:nativeLimitNotice];
    [root addItem:[NSMenuItem separatorItem]];
    [root addItem:DisplayItem(controller, @"快捷上限", BattItemQuickLimits, NO)];

    const NSInteger limits[] = {50, 60, 70, 80, 90};
    const BattMenuItem limitItems[] = {
        BattItemLimit50, BattItemLimit60, BattItemLimit70, BattItemLimit80, BattItemLimit90,
    };
    for (NSUInteger index = 0; index < 5; index++) {
        NSInteger limit = limits[index];
        NSString *title = [NSString stringWithFormat:@"设为 %ld%% 上限", (long)limit];
        NSString *key = [NSString stringWithFormat:@"%ld", (long)limit];
        [root addItem:ActionItem(controller, title, key, limitItems[index])];
    }

    [root addItem:[NSMenuItem separatorItem]];
    [root addItem:DisplayItem(controller, @"一次性充电", BattItemChargeOnce, NO)];
    [root addItem:ActionItem(controller, @"立即充至上限", @"",
                              BattItemChargeOnceLimit)];
    [root addItem:ActionItem(controller, @"充满一次", @"",
                              BattItemChargeOnceFull)];
    NSMenuItem *chargeOnceStatus = DisplayItem(controller, @"", BattItemChargeOnceStatus, NO);
    chargeOnceStatus.hidden = YES;
    [root addItem:chargeOnceStatus];
    NSMenuItem *chargeOnceCancel = ActionItem(controller, @"取消一次性充电", @"",
                                              BattItemChargeOnceCancel);
    chargeOnceCancel.hidden = YES;
    [root addItem:chargeOnceCancel];

    [root addItem:[NSMenuItem separatorItem]];
    NSMenu *advanced = AddSubmenu(controller, root, @"高级", BattItemAdvanced);
    NSMenu *magSafe = AddSubmenu(controller, advanced, @"控制 MagSafe 指示灯", BattItemMagSafe);
    [magSafe addItem:ActionItem(controller, @"开启", @"", BattItemMagSafeEnabled)];
    [magSafe addItem:ActionItem(controller, @"关闭", @"", BattItemMagSafeDisabled)];
    [magSafe addItem:ActionItem(controller, @"始终关闭", @"", BattItemMagSafeAlwaysOff)];

    [advanced addItem:ActionItem(controller, @"充电时防止闲置休眠", @"",
                                  BattItemPreventIdleSleep)];
    [advanced addItem:ActionItem(controller, @"休眠前停止充电", @"",
                                  BattItemDisableChargingPreSleep)];
    [advanced addItem:ActionItem(controller,
                                  @"充电时阻止系统休眠（实验性）", @"",
                                  BattItemPreventSystemSleep)];
    [advanced addItem:ActionItem(controller,
                                  @"关闭适配器时阻止休眠", @"",
                                  BattItemPreventSleepOnAdapterDisable)];
    [advanced addItem:ActionItem(controller,
                                  @"高于原生上限时不放电（实验性）", @"",
                                  BattItemNoDrain)];
    NSMenu *forceDischarge = AddSubmenu(controller, advanced, @"强制放电…",
                                        BattItemForceDischarge);
    NSMenuItem *forceDischargeCountdown = DisplayItem(controller, @"",
                                                       BattItemForceDischargeCountdown, NO);
    forceDischargeCountdown.hidden = YES;
    [forceDischarge addItem:forceDischargeCountdown];
    [forceDischarge addItem:ActionItem(controller, @"停止强制放电", @"",
                                        BattItemForceDischargeStop)];
    [forceDischarge addItem:ActionItem(controller, @"无限期", @"",
                                        BattItemForceDischargeIndefinitely)];
    [forceDischarge addItem:[NSMenuItem separatorItem]];
    [forceDischarge addItem:ActionItem(controller, @"1 小时", @"",
                                        BattItemForceDischarge1Hour)];
    [forceDischarge addItem:ActionItem(controller, @"2 小时", @"",
                                        BattItemForceDischarge2Hours)];
    [forceDischarge addItem:ActionItem(controller, @"4 小时", @"",
                                        BattItemForceDischarge4Hours)];
    [forceDischarge addItem:ActionItem(controller, @"8 小时", @"",
                                        BattItemForceDischarge8Hours)];

    NSMenu *calibration = AddSubmenu(controller, advanced,
                                     @"自动校准（实验性）…",
                                     BattItemAutoCalibration);
    [calibration addItem:DisplayItem(controller, @"状态：空闲",
                                      BattItemCalibrationStatus, NO)];
    [calibration addItem:ActionItem(controller, @"开始", @"", BattItemCalibrationStart)];
    [calibration addItem:ActionItem(controller, @"暂停", @"", BattItemCalibrationPause)];
    [calibration addItem:ActionItem(controller, @"继续", @"", BattItemCalibrationResume)];
    [calibration addItem:ActionItem(controller, @"取消", @"", BattItemCalibrationCancel)];

    [advanced addItem:[NSMenuItem separatorItem]];
    NSString *versionTitle = [@"版本：" stringByAppendingString:version ?: @""];
    [advanced addItem:DisplayItem(controller, versionTitle, BattItemVersion, NO)];
    [advanced addItem:ActionItem(controller, @"卸载守护进程…", @"", BattItemUninstall)];

    [root addItem:[NSMenuItem separatorItem]];
    NSMenu *disableLimit = AddSubmenu(controller, root, @"关闭充电上限",
                                      BattItemDisableLimit);
    NSMenuItem *disableCountdown = DisplayItem(controller, @"",
                                                BattItemDisableLimitCountdown, NO);
    disableCountdown.hidden = YES;
    [disableLimit addItem:disableCountdown];
    [disableLimit addItem:ActionItem(controller, @"无限期", @"d",
                                      BattItemDisableLimitIndefinitely)];
    [disableLimit addItem:[NSMenuItem separatorItem]];
    [disableLimit addItem:ActionItem(controller, @"1 小时", @"",
                                      BattItemDisableLimit1Hour)];
    [disableLimit addItem:ActionItem(controller, @"2 小时", @"",
                                      BattItemDisableLimit2Hours)];
    [disableLimit addItem:ActionItem(controller, @"4 小时", @"",
                                      BattItemDisableLimit4Hours)];
    [disableLimit addItem:ActionItem(controller, @"8 小时", @"",
                                      BattItemDisableLimit8Hours)];
    [disableLimit addItem:ActionItem(controller, @"12 小时", @"",
                                      BattItemDisableLimit12Hours)];
    [disableLimit addItem:ActionItem(controller, @"24 小时", @"",
                                      BattItemDisableLimit24Hours)];
    [disableLimit addItem:ActionItem(controller, @"2 天", @"",
                                      BattItemDisableLimit2Days)];
    [disableLimit addItem:ActionItem(controller, @"3 天", @"",
                                      BattItemDisableLimit3Days)];
    [disableLimit addItem:ActionItem(controller, @"7 天", @"",
                                      BattItemDisableLimit7Days)];
    [root addItem:ActionItem(controller, @"退出菜单栏应用", @"q", BattItemQuit)];
}
