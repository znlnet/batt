"""Apply the Simplified Chinese overlay to a clean upstream release."""
import json
import re
import subprocess
from pathlib import Path

# Reuse the project's own translation, pinned independently of upstream HEAD.
base = '38f1961bb57ba2ed14119b6996d247fcd4abc94b'
resource = 'pkg/gui/zh-CN.lproj/Localizable.strings'
raw = subprocess.check_output(['git', 'show', base + ':' + resource], text=True)
zh = {}
for line in raw.splitlines():
    if line.startswith('"'):
        a, b = line.rstrip(';').split('" = "', 1)
        zh[json.loads(a + '"')] = json.loads('"' + b).replace('上限制', '上限')
assert len(zh) >= 140
zh.update({
    'Restores to %d%% in %s': '恢复至 %d%% 还需 %s',
    'Restores power adapter in ': '恢复外接电源还需 ',
    'State: ': '状态：', 'Status: Error - ': '状态：错误 — ', 'Version: ': '版本：',
    'Failed to register login item: %@': '注册登录项失败：%@',
    'Failed to unregister login item: %@': '移除登录项失败：%@',
    'SMAppService not available on this macOS version': '此 macOS 版本不支持 SMAppService',
    'Charge to Limit Now': '立即充至上限', 'Restoring power adapter…': '正在恢复外接电源…',
    'Restoring %d%% limit…': '正在恢复 %d%% 上限…',
    'Charge to %d%% Now': '立即充至 %d%%', 'Charging to %d%%…': '正在充至 %d%%…',
    'Charging to %d%%, now %d%%': '正在充至 %d%%，当前 %d%%',
})
# Match complete UI literals. Never translate command names, API fields or socket traffic.
cli = {}
for line in r'''
Basic:|基本命令：
Advanced:|高级命令：
Installation:|安装与卸载：
batt is a tool to control battery charging on Apple Silicon MacBooks|管理 Apple 芯片 MacBook 的电池充电和充电上限
Run batt daemon in the foreground|在前台运行 batt 守护进程
Print version|显示版本
Set upper charge limit|设置充电上限
Disable batt|停用充电限制
Enable or disable power input|控制外接电源供电
Disable power adapter|断开外接电源，改用电池
Enable power adapter|恢复外接电源
Get the current status of power adapter|查看电源适配器状态
Set the delta between lower and upper charge limit|设置充电下限与上限的差值
Charge once without changing the charge limit|单次充电，保留原有上限
Charge to the configured limit now|立即充至设定上限
Charge to 100% once|单次充至 100%
Cancel the one-time charge|取消单次充电
Manage automatic calibration schedule|管理自动校准计划
Disable the calibration schedule|停用校准计划
Disable the automatic calibration schedule.|停用自动校准计划。
Postpone the next scheduled calibration run|推迟下一次校准
Skip the next scheduled calibration run|跳过下一次校准
Skip the next scheduled calibration run.|跳过下一次校准。
Show the current calibration schedule|查看当前校准计划
Install batt (system-wide)|为所有用户安装 batt 守护进程
Uninstall batt (system-wide)|卸载系统级 batt 守护进程
Manage battery auto-calibration workflow|管理电池自动校准
Start a new calibration session using current configuration|按当前配置开始校准
Pause an in-progress calibration|暂停校准
Resume a paused calibration|继续校准
Show current calibration status|查看校准状态
Set the calibration discharge threshold percentage|设置校准放电阈值（百分比）
Set the calibration hold duration in minutes|设置校准时满电保持时间（分钟）
Set whether to prevent idle sleep during a charging session|充电时阻止闲置睡眠
Enable adapter charging control mode|适配器充电控制模式
Keep wall power above the native charge limit (macOS 27, experimental)|超过原生上限时保持外接供电（macOS 27，实验性）
Set whether to disable charging before sleep if charge limit is enabled|启用充电上限时在睡眠前停止充电
Set whether to prevent system sleep during a charging session (experimental)|充电时阻止系统睡眠（实验性）
Keep the Mac awake while the power adapter is disabled (experimental)|断开适配器时阻止睡眠（实验性）
Control MagSafe LED according to battery charging status|根据充电状态控制 MagSafe 指示灯
Disable MagSafe LED control.|停用 MagSafe 指示灯控制。
Force the MagSafe LED to stay off.|始终关闭 MagSafe 指示灯。
Enable |启用
Disable |停用
Get the current status of batt|查看运行状态
Get batt status, battery info, and configuration.|查看 batt 的运行状态、电池信息和当前配置。
Output status in JSON format|以 JSON 格式输出状态
config file path|配置文件路径
batt daemon unix socket path|守护进程 Unix 套接字路径
Allow non-root users to access batt daemon.|允许非 root 用户访问守护进程。
Always allow non-root users to access the daemon.|始终允许非 root 用户访问守护进程。
less than a minute|不到一分钟
you must run this command as root|请以 root 身份执行此命令
installation succeeded|安装成功
successfully uninstalled|卸载成功
successfully set battery charge limit to %d%%|已将充电上限设为 %d%%
failed to set limit: %v|设置充电上限失败：%v
successfully enabled %s|已启用 %s
successfully disabled %s|已停用 %s
failed to enable %s: %v|启用 %s 失败：%v
failed to disable %s: %v|停用 %s 失败：%v
power adapter is enabled|外接电源已启用
power adapter is disabled|外接电源已停用
Calibration paused.|已暂停校准。
Calibration resumed.|已继续校准。
Calibration canceled and state restored.|已取消校准并恢复原有状态。
Calibration schedule disabled.|已停用校准计划。
Calibration schedule is not set.|尚未设置校准计划。
Next scheduled run skipped.|已跳过下一次校准。
native macOS charge limit|macOS 原生充电上限
adapter (wall power)|适配器（外接供电）
active (wall power above the limit)|已启用（超过上限时使用外接电源）
waiting for other apps' sleep prevention|正在等待其他应用解除睡眠保护
unavailable; regular native limit restored|不可用，已恢复常规原生上限
always off|始终熄灭
Charging status:|充电状态：
Battery status:|电池状态：
Battery configuration:|电池配置：
Hardware compatibility:|硬件兼容性：
Calibration status:|校准状态：
Control mode:|控制模式：
Charge limit active:|充电限制生效：
Charge limit configured:|已设置充电上限：
Notice:|提示：
Allow charging:|允许充电：
Use power adapter:|使用外接电源：
Current charge: %s|当前电量：%s
Time to limit|距充电上限
Time to one-time target|距单次目标
~%d minutes|约 %d 分钟
State: %s|状态：%s
Full capacity: %s / %d mAh (%d%%)|满充容量：%s / %d mAh（%d%%）
Charge rate: %s|充电功率：%s
Voltage: %s|电压：%s
Upper limit: %s|充电上限：%s
Lower limit: %s|充电下限：%s
Charge limit: %s|充电上限：%s
100%% (batt disabled)|100%%（未启用限制）
Restoring %d%% limit: %s|恢复 %d%% 上限：%s
One-time charge: %s|单次充电：%s
Prevent idle-sleep when charging: %s|充电时阻止闲置睡眠：%s
Disable charging before sleep if charge limit is enabled: %s|限制充电时在睡眠前停止充电：%s
Prevent system-sleep when charging: %s|充电时阻止系统睡眠：%s
Legacy sleep controls:|旧版睡眠控制：
unsupported/not required|不支持或无需启用
Prevent sleep while adapter is disabled: %s|断开适配器时阻止睡眠：%s
Allow non-root users to access the daemon: %s|允许普通用户访问守护进程：%s
No-drain (powerd): %s|防掉电（powerd）：%s
Control MagSafe LED: %s|控制 MagSafe 指示灯：%s
Control MagSafe LED:|控制 MagSafe 指示灯：
Charge control mode: %s|充电控制模式：%s
Supported charge limits: %s|支持的充电上限：%s
Sleep hooks: %s|睡眠事件处理：%s
MagSafe LED control: %s|MagSafe 指示灯控制：%s
Power adapter control: %s|电源适配器控制：%s
Auto calibration: %s|自动校准：%s
Phase: %s|阶段：%s
Start: %s|开始：%s
Schedule: %s|计划：%s
Schedule: %s (%s)|计划：%s（%s）
Client: %s|客户端：%s
Daemon: %s|守护进程：%s
Charge: %s|电量：%s
Plugged In: %v|已接电源：%v
Hold Remaining: %s|剩余保持时间：%s
Discharge Target: %s|放电目标：%s
Started: %s (%s ago)|开始时间：%s（%s 前）
Paused: %v|已暂停：%v
Can Pause: %v  Can Cancel: %v|可暂停：%v  可取消：%v
Message: %s|消息：%s
Error: batt daemon is not running|错误：batt 守护进程未运行
Is the daemon running? Have you installed it?|请检查守护进程是否已安装并正在运行。
Error: Permission Denied|错误：权限不足
'''.strip().splitlines():
    key, value = line.split('|', 1)
    cli[key] = value

# Long help paragraphs vary between versions. Only match known introductions.
help_text = {
    'batt is a tool to control': '管理 Apple 芯片 MacBook 的充电上限。\n\n简体中文版：https://github.com/znlnet/batt\n上游项目：https://github.com/charlie0129/batt',
    'Set upper charge limit.': '设置充电上限（10 至 100）。100 表示取消限制。部分机型仅支持固定档位，请先运行 batt status。',
    'Disable batt.': '允许充至 100%。用 --for 临时停用，例如 batt disable --for=2h。期间重新设置上限会取消自动恢复。',
    'Cut or restore power': '模拟拔插电源。合盖使用外接显示器时，断电会触发睡眠。若启用防睡眠，务必有人看管，切勿将电脑放入包内，以免过热或耗尽电量。',
    'Disable power input': '断开外接供电并使用电池。用 --for 指定时长，到期自动恢复。手动切换会取消定时恢复。',
    'Set the delta between lower and upper charge limit.': '高于上限停止充电，低于下限开始充电，中间保持原状态。默认相差 2 个百分点。上限为 60 时，batt lower-limit-delta 5 将下限设为 55。原生模式不支持下限。',
    'Charge the battery once': '单次充电结束后自动恢复原有上限。',
    'Charge to the configured upper limit': '无需等到电量低于下限，立即充至上限。原生模式由 macOS 决定何时充电，可使用 batt charge full。',
    'Charge to 100% once.': '单次充至 100% 后自动恢复原上限。',
    'Cancel a running one-time': '取消单次充电并立即恢复上限。原生模式下可能需要几分钟才能生效。',
    'Manage automatic calibration schedule.': '用 cron 表达式设置校准计划（分 时 日 月 星期）。用 show 查看、postpone 推迟、skip 跳过、disable 停用。',
    'Postpone the next scheduled calibration run by': '推迟下一次校准，默认推迟一小时。',
    'Show the current calibration schedule and': '查看当前计划和下一次校准时间。',
    'Install batt daemon to launchd': '以 root 身份将守护进程注册到 launchd，开机自动启动。默认仅 root 可访问。--allow-non-root-access 允许其他本机用户控制充电。',
    'Uninstall batt daemon from': '以 root 身份停止守护进程并从 launchd 移除。',
    'Start, monitor, and control': '启动、查看和管理多阶段电池自动校准。',
    'Start a new calibration session using current': '按当前配置开始校准',
    'Start a new calibration session using the': '按当前阈值开始校准。期间会阻止闲置睡眠，但合盖和手动睡眠仍可能中断校准，请保持开盖。',
    'Cancel (abort)': '取消校准并恢复原有设置',
    'Set the battery discharge threshold': '设置校准时的放电阈值（10 至 50）。',
    'Set the duration to hold': '设置校准时维持满电的分钟数（10 至 1440）。',
    'Set whether to prevent idle sleep during a charging session.': '启用上限且正在充电时阻止闲置睡眠。无法阻止合盖或手动睡眠，可配合 disable-charging-pre-sleep。',
    'Enable adapter charging control mode.': '当固件限制 SMC 控制时，在上下限之间切换外接供电和电池供电。启用后立即生效。',
    'Keep the battery from draining': 'macOS 27 实验功能。更改策略需重启 powerd，可能中断其他应用的睡眠保护。batt 会等其他应用释放保护后再重启。期间使用原生上限。此模式无下限，macOS 仍可能因电池维护充至 100%。',
    'Set whether to disable charging before sleep if charge limit is enabled.': '系统睡眠时 batt 会暂停。启用后，只要设有充电上限，睡眠前即停止充电，即使电量尚未达到上限。',
    'This option tells macOS': '已接电源、启用充电上限且正在充电时，阻止系统睡眠（包括手动睡眠）。请同时关闭 disable-charging-pre-sleep 和 prevent-idle-sleep。',
    'Disabling the power adapter': '断开适配器期间使用系统设置 SleepDisabled 保持合盖外接显示器工作。警告：即使合盖也不会睡眠，可能过热或耗尽电量。仅限有人看管时使用，切勿放入包内。恢复供电后恢复原设置。',
    'Enable MagSafe LED control.': '绿灯表示停止充电，橙灯表示正在充电。强制熄灯或唤醒后可能不亮。',
    'log level (': '日志级别（trace, debug, info, warn, error, fatal, panic）',
    'enable pprof HTTP': '在指定地址启用 pprof HTTP 服务（例如 localhost:6060）',
    'disable batt temporarily': '临时停用，例如 30m、2h、1d、1w',
    'disable power adapter temporarily': '临时断开外接供电，例如 30m、2h、1d、1w',
    'Duration to postpone': '推迟时长，例如 1h、90m',
    'Do not reset charging limits': '卸载时保留充电限制',
    'Your Mac will charge, but': '允许充电，尚未连接电源。',
    'Your Mac will charge.': '允许充电。',
    'Your Mac will not charge to its': '外接电源已停用，无法充至单次目标 %d%%。',
    'Your Mac will charge to': '下次刷新时将开始单次充电至 %d%%。',
    'Your Mac will not charge': '不会充电',
    ', because your current charge is above the limit': '，因为电量已达到上限。',
    ', because your current charge is above the lower': '，直到电量低于下限才会恢复。',
    ', because adapter': '，因为外接电源已停用。',
    'The firmware decides': '固件决定充电时机，睡眠期间仍可限制充电。',
    'The battery can take': '新目标可能需要一分钟或更久才能生效。',
    'macOS decides': 'macOS 决定充电时机，睡眠时保留上限。',
    'batt sets the limit built': 'batt 设置系统设置 → 电池中的原生上限。macOS 决定充电时机，睡眠时保留上限。',
    'batt holds the limit': '到达上限时断开外接供电，降至下限时恢复。仅在唤醒时有效，睡眠前停止充电。',
}

# Keep independent expectations for the translated human-readable output.
expected = {
    'Time to limit': '距充电上限',
    'drops below the lower limit': '低于下限', 'lower limit': '下限',
    'Your Mac will charge.': '允许充电。',
    'Your Mac will charge, but you are not plugged in yet.': '允许充电，尚未连接电源。',
    'Your Mac will not charge, because your current charge is above the limit.': '不会充电，因为电量已达到上限。',
    'Your Mac will not charge, because your current charge is above the lower limit. Charging will be allowed after current charge drops below the lower limit.': '不会充电，直到电量低于下限才会恢复。',
    'Your Mac will not charge, because adapter is disabled.': '不会充电，因为外接电源已停用。',
    'Your Mac will not charge': '不会充电',
    'Your Mac will charge to 100% once, starting with the next refresh.': '下次刷新时将开始单次充电至 100%。',
    'Your Mac will not charge to its 100% one-time target, because adapter is disabled.': '外接电源已停用，无法充至单次目标 100%。',
    'Limit paused by macOS': '上限被 macOS 暂停',
    'Battery full; waiting for macOS': '电池已满，等待 macOS 响应',
    'Waiting for macOS to apply limit': '等待 macOS 应用上限',
}

def localize(v, path):
    if path.name in ('status_test.go', 'controller_test.go'):
        return expected.get(v, v)
    if path.name == 'status.go' and v == 'unsupported':
        return '不支持'
    if path.parts[0] == 'cmd':
        if path.name == 'status.go' and v in ('charging','discharging','full','not charging','disabled','enabled'):
            return dict(charging='充电中', discharging='放电中', full='已充满', disabled='已停用', enabled='已启用').get(v,'未充电')
        if v in cli:
            return cli[v]
        key = v.strip()
        if key in cli:
            return v.replace(key, cli[key])
        for prefix, value in help_text.items():
            if key.startswith(prefix):
                return v.replace(key, value)
        return v
    if v.startswith('Set whether to prevent idle sleep during a charging session.'):
        return help_text['Set whether to prevent idle sleep during a charging session.']
    if path.name == 'actions_test.go':
        v = re.sub(r'^Restores power adapter in (.*)$', r'恢复外接电源还需 \1', v)
        v = re.sub(r'^Restores to (\d+%) in (.*)$', r'恢复至 \1 还需 \2', v)
        if v.startswith('恢复'):
            for unit, label in zip('dhm','天时分'):
                v = re.sub(r'(\d+)' + unit, r'\1 ' + {'天':'天','时':'小时','分':'分钟'}[label], v)
        v = re.sub(r'^Restoring (\d+%) limit…$', r'正在恢复 \1 上限…', v)
        v = re.sub(r'^Charge to (\d+%) Now$', r'立即充至 \1', v)
        v = re.sub(r'^Charging to (\d+%), now (\d+%)$', r'正在充至 \1，当前 \2', v)
        v = re.sub(r'^Charging to (\d+%)…$', r'正在充至 \1…', v)
    return zh.get(v, v)

quote = r'"(?:\\.|[^"\\\n])*"'
tick = chr(96)
for directory in ('pkg/gui', 'cmd/batt'):
    for path in Path(directory).iterdir():
        if path.suffix not in ('.go', '.m') or path.name == 'status_json.go':
            continue
        if path.name.endswith('_test.go') and path.name not in ('actions_test.go', 'controller_test.go', 'status_test.go'):
            continue
        objc = path.suffix == '.m'
        pattern = '@' + quote + r'(?:\s*' + quote + ')*' if objc else quote + '|' + tick + '[^' + tick + ']*' + tick
        def replace(match):
            token = match.group()
            try:
                value = token[1:-1] if token.startswith(tick) else ''.join(json.loads(q) for q in re.findall(quote, token))
            except ValueError:
                return token
            result = localize(value, path)
            if result == value:
                return token
            formats = r'%(?:[+\-0-9.]*[dswvf@]|ld|%)'
            if re.findall(formats, value) != re.findall(formats, result):
                raise ValueError((path, value, result))
            return ('@' if objc else '') + json.dumps(result, ensure_ascii=False)
        source = re.sub(pattern, replace, path.read_text())
        path.write_text(source)

plist = Path('hack/boilerplates/batt.app/Contents/Info.plist')
plist.write_text(plist.read_text().replace('<string>en</string>', '<string>zh_CN</string>'))
assert '立即充至上限' in Path('pkg/gui/native_menu.m').read_text() or '立即充至上限' in Path('pkg/gui/actions.go').read_text()
assert '设置充电上限' in Path('cmd/batt/basic.go').read_text()

readme = Path('README.md')
Path('README.upstream.md').write_bytes(readme.read_bytes())
readme.write_text('''# batt 简体中文版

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
''')
