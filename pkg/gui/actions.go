package gui

import (
	"fmt"
	"log/slog"
	"os"
	"strings"
	"time"

	pkgerrors "github.com/pkg/errors"

	"github.com/charlie0129/batt/pkg/client"
	"github.com/charlie0129/batt/pkg/config"
)

func (c *menuController) handleAction(item menuItem, checked bool) {
	switch item {
	case itemInstall, itemUpgrade:
		c.installOrUpgrade()
	case itemLimit50, itemLimit60, itemLimit70, itemLimit80, itemLimit90:
		c.setLimit(quickLimitForItem(item))
	case itemChargeOnceLimit:
		c.callChargeOnce(c.api.ChargeOnceToLimit, "开始充至上限失败")
	case itemChargeOnceFull:
		c.callChargeOnce(c.api.ChargeOnceToFull, "开始充至 100% 失败")
	case itemChargeOnceCancel:
		c.callChargeOnce(c.api.CancelChargeOnce, "取消一次性充电失败")
	case itemMagSafeEnabled:
		c.setMagSafeMode(config.ControlMagSafeModeEnabled)
	case itemMagSafeDisabled:
		c.setMagSafeMode(config.ControlMagSafeModeDisabled)
	case itemMagSafeAlwaysOff:
		c.setMagSafeMode(config.ControlMagSafeModeAlwaysOff)
	case itemPreventIdleSleep:
		c.setPreventIdleSleep(checked)
	case itemDisableChargingPreSleep:
		c.setDisableChargingPreSleep(checked)
	case itemPreventSystemSleep:
		c.setPreventSystemSleep(checked)
	case itemPreventSleepOnAdapterDisable:
		c.setPreventSleepOnAdapterDisable(checked)
	case itemNoDrain:
		c.setNoDrain(checked)
	case itemForceDischargeStop:
		c.stopForceDischarge()
	case itemForceDischargeIndefinitely:
		c.startForceDischarge(0)
	case itemForceDischarge1Hour,
		itemForceDischarge2Hours,
		itemForceDischarge4Hours,
		itemForceDischarge8Hours:
		c.startForceDischarge(temporaryDisableDuration(item))
	case itemCalibrationStart:
		c.startCalibration()
	case itemCalibrationPause:
		c.pauseCalibration()
	case itemCalibrationResume:
		c.resumeCalibration()
	case itemCalibrationCancel:
		c.cancelCalibration()
	case itemUninstall:
		c.uninstall()
	case itemDisableLimitIndefinitely:
		c.disableLimit()
	case itemDisableLimit1Hour,
		itemDisableLimit2Hours,
		itemDisableLimit4Hours,
		itemDisableLimit8Hours,
		itemDisableLimit12Hours,
		itemDisableLimit24Hours,
		itemDisableLimit2Days,
		itemDisableLimit3Days,
		itemDisableLimit7Days:
		c.disableLimitFor(temporaryDisableDuration(item))
	case itemQuit:
		c.quit()
	}
}

func (c *menuController) installOrUpgrade() {
	executable, err := os.Executable()
	if err != nil {
		slog.Error("获取可执行文件路径失败", "error", err)
		showAlert("获取可执行文件路径失败", err.Error())
		return
	}
	if err := installDaemon(executable); err != nil {
		slog.Error("Failed to install daemon", "error", err)
		showAlert("安装失败", err.Error())
		return
	}
	if err := startAppAtBoot(); err != nil {
		slog.Error("设置开机启动失败", "error", err)
		showAlert("设置开机启动失败", err.Error())
		return
	}
	c.menu.setStatusIcon(true, true, false)
}

func (c *menuController) setLimit(limit int) {
	response, err := c.api.SetLimit(limit)
	if err != nil {
		slog.Error("设置上限失败", "error", err)
		showAlert("设置上限失败", response+err.Error())
	}
}

func (c *menuController) callChargeOnce(call func() (string, error), failure string) {
	response, err := call()
	if err != nil {
		slog.Error(failure, "error", err)
		showAlert(failure, response+err.Error())
	}
}

// chargeOnceLimitTitle labels the action that charges to the configured limit
// right away.
func chargeOnceLimitTitle(limit int) string {
	if limit <= 0 || limit >= 100 {
		return "立即充至上限"
	}
	return fmt.Sprintf("立即充至 %d%%", limit)
}

// chargeOnceStatusTitle shows what a running one-time charge is doing.
func chargeOnceStatusTitle(target, currentCharge int) string {
	if currentCharge <= 0 {
		return fmt.Sprintf("正在充至 %d%%…", target)
	}
	return fmt.Sprintf("正在充至 %d%%，当前 %d%%", target, currentCharge)
}

func (c *menuController) setMagSafeMode(mode config.ControlMagSafeMode) {
	if _, err := c.api.SetControlMagSafeLED(mode); err != nil {
		slog.Error("Failed to set control mag safe LED", "error", err)
		showAlert("设置 MagSafe 指示灯控制失败", err.Error())
	}
}

func (c *menuController) setPreventIdleSleep(checked bool) {
	if _, err := c.api.SetPreventIdleSleep(checked); err != nil {
		slog.Error("设置防止闲置休眠失败", "error", err)
		showAlert("设置防止闲置休眠失败", err.Error())
	}
}

func (c *menuController) setDisableChargingPreSleep(checked bool) {
	if _, err := c.api.SetDisableChargingPreSleep(checked); err != nil {
		slog.Error("Failed to set disable charging pre sleep", "error", err)
		showAlert("设置防止闲置休眠失败", err.Error())
	}
}

func (c *menuController) setPreventSystemSleep(checked bool) {
	if _, err := c.api.SetPreventSystemSleep(checked); err != nil {
		showAlert("设置阻止系统休眠失败", err.Error())
	}
}

func (c *menuController) setPreventSleepOnAdapterDisable(checked bool) {
	if checked {
		if !showConfirmation(confirmPreventSleepOnAdapterDisable) {
			slog.Info("User cancelled prevent sleep on adapter disable")
			c.menu.setChecked(itemPreventSleepOnAdapterDisable, false)
			return
		}
	}
	if _, err := c.api.SetPreventSleepOnAdapterDisable(checked); err != nil {
		c.menu.setChecked(itemPreventSleepOnAdapterDisable, !checked)
		showAlert("设置关闭适配器时阻止休眠失败", err.Error())
	}
}

func (c *menuController) setNoDrain(checked bool) {
	if checked && !showConfirmation(confirmNoDrain) {
		c.menu.setChecked(itemNoDrain, false)
		return
	}
	response, err := c.api.SetNoDrain(checked)
	if err != nil {
		c.menu.setChecked(itemNoDrain, !checked)
		showAlert("设置不放电模式失败", err.Error())
		return
	}
	// A deferred restart or a fallback is useful information, but a normal
	// enable/disable response does not need to interrupt the menu interaction.
	if strings.Contains(response, "turned off") || strings.Contains(response, "could not be applied safely") {
		// The daemon rejected the policy and restored regular native control.
		c.menu.setChecked(itemNoDrain, false)
	}
	if checked && (strings.Contains(response, "deferred") || strings.Contains(response, "could not")) {
		showAlert("不放电", response)
	}
}

func (c *menuController) startForceDischarge(duration time.Duration) {
	confirmation := confirmForceDischarge
	if duration == 0 {
		confirmation = confirmForceDischargeIndefinitely
	}
	if !showConfirmation(confirmation) {
		slog.Info("User cancelled force discharge")
		return
	}
	var err error
	if duration == 0 {
		_, err = c.api.SetAdapter(false)
	} else {
		_, err = c.api.DisableAdapterFor(duration)
	}
	if err != nil {
		showAlert("开启强制放电失败", err.Error())
	}
}

func (c *menuController) stopForceDischarge() {
	if _, err := c.api.SetAdapter(true); err != nil {
		showAlert("停止强制放电失败", err.Error())
	}
}

func (c *menuController) startCalibration() {
	if !showConfirmation(confirmStartCalibration) {
		slog.Info("User cancelled auto calibration")
		return
	}
	if _, err := c.api.StartCalibration(); err != nil {
		showAlert("开始校准失败", err.Error())
		return
	}
	c.menu.setTitle(itemCalibrationStatus, "状态：进行中")
}

func (c *menuController) pauseCalibration() {
	if _, err := c.api.PauseCalibration(); err != nil {
		showAlert("暂停校准失败", err.Error())
	}
}

func (c *menuController) resumeCalibration() {
	if _, err := c.api.ResumeCalibration(); err != nil {
		showAlert("继续校准失败", err.Error())
	}
}

func (c *menuController) cancelCalibration() {
	if _, err := c.api.CancelCalibration(); err != nil {
		showAlert("取消校准失败", err.Error())
		return
	}
	c.menu.setTitle(itemCalibrationStatus, "状态：空闲")
}

func (c *menuController) uninstall() {
	executable, err := os.Executable()
	if err != nil {
		slog.Error("获取可执行文件路径失败", "error", err)
		showAlert("获取可执行文件路径失败", err.Error())
		return
	}
	if err := uninstallDaemon(executable); err != nil {
		slog.Error("卸载守护进程失败", "error", err)
		showAlert("卸载守护进程失败", err.Error())
		return
	}
	if err := UnregisterLoginItem(); err != nil {
		slog.Error("移除登录项失败", "error", err)
		showAlert("移除登录项失败", err.Error())
		return
	}
	c.menu.setStatusIcon(false, true, false)
}

func (c *menuController) disableLimit() {
	response, err := c.api.SetLimit(100)
	if err != nil && !pkgerrors.Is(err, client.ErrDaemonNotRunning) {
		showAlert("关闭充电上限失败", response+err.Error())
	}
}

func (c *menuController) disableLimitFor(duration time.Duration) {
	response, err := c.api.DisableFor(duration)
	if err != nil && !pkgerrors.Is(err, client.ErrDaemonNotRunning) {
		showAlert("关闭充电上限失败", response+err.Error())
	}
}

func temporaryDisableDuration(item menuItem) time.Duration {
	switch item {
	case itemForceDischarge1Hour:
		return time.Hour
	case itemForceDischarge2Hours:
		return 2 * time.Hour
	case itemForceDischarge4Hours:
		return 4 * time.Hour
	case itemForceDischarge8Hours:
		return 8 * time.Hour
	case itemDisableLimit1Hour:
		return time.Hour
	case itemDisableLimit2Hours:
		return 2 * time.Hour
	case itemDisableLimit4Hours:
		return 4 * time.Hour
	case itemDisableLimit8Hours:
		return 8 * time.Hour
	case itemDisableLimit12Hours:
		return 12 * time.Hour
	case itemDisableLimit24Hours:
		return 24 * time.Hour
	case itemDisableLimit2Days:
		return 2 * 24 * time.Hour
	case itemDisableLimit3Days:
		return 3 * 24 * time.Hour
	case itemDisableLimit7Days:
		return 7 * 24 * time.Hour
	default:
		panic("not a temporary disable menu item")
	}
}

func temporaryAdapterDisableCountdownTitle(remaining time.Duration) string {
	if remaining <= 0 {
		return "正在恢复外接电源…"
	}
	return "恢复外接电源还需 " + formatTemporaryDisableRemaining(remaining)
}

func temporaryDisableCountdownTitle(limit int, remaining time.Duration) string {
	if remaining <= 0 {
		return fmt.Sprintf("正在恢复 %d%% 上限…", limit)
	}

	return fmt.Sprintf("恢复至 %d%% 还需 %s", limit, formatTemporaryDisableRemaining(remaining))
}

func formatTemporaryDisableRemaining(remaining time.Duration) string {
	totalMinutes := int64(remaining / time.Minute)
	if remaining%time.Minute != 0 {
		totalMinutes++
	}

	days := totalMinutes / (24 * 60)
	hours := totalMinutes % (24 * 60) / 60
	minutes := totalMinutes % 60
	parts := make([]string, 0, 3)
	if days > 0 {
		parts = append(parts, fmt.Sprintf("%d 天", days))
	}
	if hours > 0 {
		parts = append(parts, fmt.Sprintf("%d 小时", hours))
	}
	if minutes > 0 {
		parts = append(parts, fmt.Sprintf("%d 分钟", minutes))
	}

	return strings.Join(parts, " ")
}

func (c *menuController) quit() {
	if c.eventCancel != nil {
		slog.Debug("Cancelling event subscription")
		c.eventCancel()
	}
	slog.Info("Quitting client")
	terminateNativeApp()
}
