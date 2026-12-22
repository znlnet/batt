#import <Cocoa/Cocoa.h>

#include "native.h"

static NSString *AlertString(const char *value) {
    return value == NULL ? @"" : [NSString stringWithUTF8String:value];
}

void batt_show_alert(const char *message, const char *body) {
    @autoreleasepool {
        NSAlert *alert = [[[NSAlert alloc] init] autorelease];
        alert.icon = [NSImage imageWithSystemSymbolName:@"exclamationmark.triangle"
                              accessibilityDescription:@"警告"];
        alert.alertStyle = NSAlertStyleWarning;
        alert.messageText = AlertString(message);
        alert.informativeText = AlertString(body);
        [alert runModal];
    }
}

bool batt_show_confirmation(int confirmation) {
    @autoreleasepool {
        NSAlert *alert = [[[NSAlert alloc] init] autorelease];
        alert.alertStyle = NSAlertStyleInformational;
        if (confirmation == BattConfirmationForceDischarge ||
            confirmation == BattConfirmationForceDischargeIndefinitely) {
            alert.icon = [NSImage imageWithSystemSymbolName:@"note.text"
                                  accessibilityDescription:@"注意事项"];
            alert.messageText = @"注意事项";
            NSString *text =
                @"1. 除非启用\"关闭适配器时阻止休眠\"，否则请保持盖子打开。若合盖使用该选项，请留意 Mac 状态，切勿放入包内。\n2. 强制放电会切断外部供电，使 Mac 像拔掉电源一样使用电池供电。若电量耗尽，Mac 将关机。";
            if (confirmation == BattConfirmationForceDischargeIndefinitely) {
                text = [text stringByAppendingString:
                    @"\n3. 无限期强制放电将持续到你手动停止。除非确有需要，建议选择限时时长。"];
            }
            alert.informativeText = text;
        } else if (confirmation == BattConfirmationStartCalibration) {
            alert.icon = [NSImage imageWithSystemSymbolName:@"battery.100"
                                  accessibilityDescription:@"校准"];
            alert.messageText = @"开始自动校准？";
            alert.informativeText =
                @"此操作将：\n1. 默认放电至 15%。\n2. 充至 100%。\n3. 保持满电（默认 2 小时）。\n4. 放电回先前的充电上限。\n\n注意：\n• batt 会阻止闲置休眠，直到校准完成、取消或失败。\n• 可随时从菜单暂停或取消。\n• 强烈建议全程保持 Mac 连接电源，避免电量低于阈值而无法及时充电。\n• 除非启用\"关闭适配器时阻止休眠\"，合盖或主动选择\"睡眠\"仍可能强制休眠。合盖使用该选项时，请留意 Mac 状态，切勿放入包内。";
        } else if (confirmation == BattConfirmationPreventSleepOnAdapterDisable) {
            alert.alertStyle = NSAlertStyleWarning;
            alert.icon = [NSImage imageWithSystemSymbolName:@"exclamationmark.triangle"
                                  accessibilityDescription:@"警告"];
            alert.messageText = @"启用\"关闭适配器时阻止休眠\"？";
            alert.informativeText =
                @"这会在适配器供电关闭期间启用 macOS 的全局禁止休眠设置。Mac 可能在合盖状态下保持唤醒、在包内过热或耗尽电量。仅在有人看管时使用。是否继续？";
        } else if (confirmation == BattConfirmationNoDrain) {
            alert.alertStyle = NSAlertStyleWarning;
            alert.icon = [NSImage imageWithSystemSymbolName:@"exclamationmark.triangle"
                                  accessibilityDescription:@"警告"];
            alert.messageText = @"启用\"不放电\"？";
            alert.informativeText =
                @"更改此策略时 batt 必须重启 powerd。batt 会等其它应用停止阻止休眠后再重启，但重启仍可能中断电源相关活动。在策略生效前将使用常规原生上限。是否继续？";
        } else {
            return false;
        }
        if (confirmation == BattConfirmationPreventSleepOnAdapterDisable ||
            confirmation == BattConfirmationNoDrain) {
            [alert addButtonWithTitle:@"继续"];
            [alert addButtonWithTitle:@"取消"];
        } else {
            [alert addButtonWithTitle:@"开始"];
            [alert addButtonWithTitle:@"取消"];
        }
        return [alert runModal] == NSAlertFirstButtonReturn;
    }
}
