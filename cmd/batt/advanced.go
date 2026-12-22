package main

import (
	"fmt"
	"log/slog"

	"github.com/charlie0129/batt/pkg/compatibility"
	"github.com/charlie0129/batt/pkg/config"
	"github.com/spf13/cobra"
)

func NewSetPreventIdleSleepCommand() *cobra.Command {
	return annotateCapability(newEnableDisableCommand(
		"prevent-idle-sleep",
		"充电时阻止闲置睡眠",
		"启用上限且正在充电时阻止闲置睡眠。无法阻止合盖或手动睡眠，可配合 disable-charging-pre-sleep。",
		func() (string, error) { return apiClient.SetPreventIdleSleep(true) },
		func() (string, error) { return apiClient.SetPreventIdleSleep(false) },
	), compatibility.FeatureSleepHooks)
}

func NewAdapterModeCommand() *cobra.Command {
	return newEnableDisableCommand(
		"adapter-mode",
		"适配器充电控制模式",
		"当固件限制 SMC 控制时，在上下限之间切换外接供电和电池供电。启用后立即生效。",
		func() (string, error) { return apiClient.SetAdapterMode(true) },
		func() (string, error) { return apiClient.SetAdapterMode(false) },
	)
}

func NewNoDrainCommand() *cobra.Command {
	return newEnableDisableCommand(
		"no-drain",
		"超过原生上限时保持外接供电（macOS 27，实验性）",
		"macOS 27 实验功能。更改策略需重启 powerd，可能中断其他应用的睡眠保护。batt 会等其他应用释放保护后再重启。期间使用原生上限。此模式无下限，macOS 仍可能因电池维护充至 100%。",
		func() (string, error) { return apiClient.SetNoDrain(true) },
		func() (string, error) { return apiClient.SetNoDrain(false) },
	)
}

func NewSetDisableChargingPreSleepCommand() *cobra.Command {
	return annotateCapability(newEnableDisableCommand(
		"disable-charging-pre-sleep",
		"启用充电上限时在睡眠前停止充电",
		"系统睡眠时 batt 会暂停。启用后，只要设有充电上限，睡眠前即停止充电，即使电量尚未达到上限。",
		func() (string, error) { return apiClient.SetDisableChargingPreSleep(true) },
		func() (string, error) { return apiClient.SetDisableChargingPreSleep(false) },
	), compatibility.FeatureSleepHooks)
}

func NewSetPreventSystemSleepCommand() *cobra.Command {
	return annotateCapability(newEnableDisableCommand(
		"prevent-system-sleep",
		"充电时阻止系统睡眠（实验性）",
		"已接电源、启用充电上限且正在充电时，阻止系统睡眠（包括手动睡眠）。请同时关闭 disable-charging-pre-sleep 和 prevent-idle-sleep。",
		func() (string, error) { return apiClient.SetPreventSystemSleep(true) },
		func() (string, error) { return apiClient.SetPreventSystemSleep(false) },
	), compatibility.FeatureSleepHooks)
}

func NewSetPreventSleepOnAdapterDisableCommand() *cobra.Command {
	return annotateCapability(newEnableDisableCommand(
		"prevent-sleep-on-adapter-disable",
		"断开适配器时阻止睡眠（实验性）",
		"断开适配器期间使用系统设置 SleepDisabled 保持合盖外接显示器工作。警告：即使合盖也不会睡眠，可能过热或耗尽电量。仅限有人看管时使用，切勿放入包内。恢复供电后恢复原设置。",
		func() (string, error) { return apiClient.SetPreventSleepOnAdapterDisable(true) },
		func() (string, error) { return apiClient.SetPreventSleepOnAdapterDisable(false) },
	), compatibility.FeatureAdapterSleepPolicy)
}

func NewSetControlMagSafeLEDCommand() *cobra.Command {
	use := "magsafe-led"
	cmd := &cobra.Command{
		Use:     use,
		GroupID: gAdvanced,
		Short:   "根据充电状态控制 MagSafe 指示灯",
	}

	enable := &cobra.Command{
		Use: "enable",
		Short: "绿灯表示停止充电，橙灯表示正在充电。强制熄灯或唤醒后可能不亮。",
		RunE: func(_ *cobra.Command, _ []string) error {
			ret, err := apiClient.SetControlMagSafeLED(config.ControlMagSafeModeEnabled)
			if err != nil {
				return fmt.Errorf("failed to set to %s: %v", use, err)
			}
			if ret != "" {
				slog.Info(fmt.Sprintf("daemon responded: %s", ret))
			}
			slog.Info(fmt.Sprintf("successfully set to %s", use))
			return nil
		},
	}

	disable := &cobra.Command{
		Use:   "disable",
		Short: "停用 MagSafe 指示灯控制。",
		RunE: func(_ *cobra.Command, _ []string) error {
			ret, err := apiClient.SetControlMagSafeLED(config.ControlMagSafeModeDisabled)
			if err != nil {
				return fmt.Errorf("failed to set to %s: %v", use, err)
			}
			if ret != "" {
				slog.Info(fmt.Sprintf("daemon responded: %s", ret))
			}
			slog.Info(fmt.Sprintf("successfully set to %s", use))
			return nil
		},
	}

	alwaysOff := &cobra.Command{
		Use:   "always-off",
		Short: "始终关闭 MagSafe 指示灯。",
		RunE: func(_ *cobra.Command, _ []string) error {
			ret, err := apiClient.SetControlMagSafeLED(config.ControlMagSafeModeAlwaysOff)
			if err != nil {
				return fmt.Errorf("failed to set to %s: %v", use, err)
			}
			if ret != "" {
				slog.Info(fmt.Sprintf("daemon responded: %s", ret))
			}
			slog.Info(fmt.Sprintf("successfully set to %s", use))
			return nil
		},
	}

	cmd.AddCommand(enable, disable, alwaysOff)
	return annotateCapability(cmd, compatibility.FeatureMagSafeLED)
}
