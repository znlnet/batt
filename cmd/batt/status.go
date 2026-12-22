package main

import (
	"fmt"
	"time"

	"github.com/fatih/color"
	"github.com/spf13/cobra"

	"github.com/charlie0129/batt/pkg/calibration"
	"github.com/charlie0129/batt/pkg/client"
	"github.com/charlie0129/batt/pkg/compatibility"
	"github.com/charlie0129/batt/pkg/config"
	"github.com/charlie0129/batt/pkg/powerinfo"
)

type statusData struct {
	charging      bool
	pluggedIn     bool
	adapter       bool
	currentCharge int
	batteryInfo   *powerinfo.Battery
	config        *config.RawFileConfig
	capabilities  compatibility.Capabilities
	noDrain       *client.NoDrainStatus
}

// chargeTarget returns the percentage batt is charging the battery towards. A
// running one-time charge overrides the configured limit until it ends. The
// second result is false when batt steers nothing: no limit and no one-time
// charge.
func chargeTarget(cfg *config.File) (int, bool) {
	if target := cfg.ChargeOnceTarget(); target > 0 {
		return target, true
	}
	limit := cfg.UpperLimit()
	return limit, limit < 100
}

// computeTimeToLimit calculates the estimated minutes until the charge target
// is reached. Returns nil when not applicable (not charging, no target, charge
// already at/above the target, or result is zero).
func computeTimeToLimit(data *statusData, cfg *config.File) *int {
	if data.batteryInfo.FullChargeOverrideActive() {
		return nil
	}
	target, ok := chargeTarget(cfg)
	if !ok || data.batteryInfo.State != powerinfo.Charging || data.currentCharge >= target {
		return nil
	}

	// Work in mAh directly (no Wh conversions)
	maxCapacitymAh := float64(data.batteryInfo.MaxCapacity)
	targetCapacitymAh := float64(target) / 100.0 * maxCapacitymAh
	currentCapacitymAh := float64(data.currentCharge) / 100.0 * maxCapacitymAh
	capacityToChargemAh := targetCapacitymAh - currentCapacitymAh

	// Convert charge rate (mW) to mA using V: mA = mW / V
	var chargeRatemA float64
	if data.batteryInfo.DesignVoltage > 0 {
		chargeRatemA = float64(data.batteryInfo.ChargeRate) / data.batteryInfo.DesignVoltage
	}

	if chargeRatemA <= 0 || capacityToChargemAh <= 0 {
		return nil
	}

	timeToLimitHours := capacityToChargemAh / chargeRatemA
	minutes := int(timeToLimitHours * 60)
	if minutes <= 0 {
		return nil
	}

	return &minutes
}

// chargingNarration explains the legacy "Allow charging" line. It returns an
// empty string when there is nothing to add.
func chargingNarration(data *statusData, cfg *config.File) string {
	if data.charging {
		if !data.pluggedIn {
			return "允许充电，尚未连接电源。"
		}
		return "允许充电。"
	}

	if cfg.UpperLimit() >= 100 {
		return ""
	}

	// A one-time charge ignores the lower limit until it reaches its target, so
	// the hysteresis explanation below would contradict what batt is doing.
	if target := cfg.ChargeOnceTarget(); target > 0 {
		if data.capabilities.AdapterControl && data.pluggedIn && !data.adapter {
			return fmt.Sprintf("外接电源已停用，无法充至单次目标 %d%%。", target)
		}
		return fmt.Sprintf("下次刷新时将开始单次充电至 %d%%。", target)
	}

	sentence := "不会充电"
	low := cfg.LowerLimit()
	switch {
	case data.currentCharge >= cfg.UpperLimit():
		sentence += "，因为电量已达到上限。"
	case data.currentCharge >= low:
		sentence += "，直到电量低于下限才会恢复。"
	}
	if data.capabilities.AdapterControl && data.pluggedIn && data.currentCharge < low && !data.adapter {
		sentence += "，因为外接电源已停用。"
	}
	return sentence
}

// fetchStatusData gathers all data required for the status command from the daemon.
func fetchStatusData() (*statusData, error) {
	capabilities := compatibility.Permissive()
	if detected, err := apiClient.GetCompatibility(); err == nil {
		capabilities = *detected
	}

	pluggedIn, err := apiClient.GetPluggedIn()
	if err != nil {
		return nil, fmt.Errorf("failed to check if you are plugged in: %w", err)
	}

	currentCharge, err := apiClient.GetCurrentCharge()
	if err != nil {
		return nil, fmt.Errorf("failed to get current charge: %w", err)
	}

	bat, err := apiClient.GetBatteryInfo()
	if err != nil {
		return nil, fmt.Errorf("failed to get battery info: %w", err)
	}

	conf, err := apiClient.GetConfig()
	if err != nil {
		return nil, fmt.Errorf("failed to get config: %w", err)
	}
	// Older daemons do not have this endpoint. Their status remains usable.
	noDrain, _ := apiClient.GetNoDrain()

	charging := false
	if capabilities.ChargeControlMode == compatibility.ChargeControlLegacy {
		charging, err = apiClient.GetCharging()
		if err != nil {
			return nil, fmt.Errorf("failed to get charging status: %w", err)
		}
	}

	adapter := false
	if capabilities.AdapterControl {
		adapter, err = apiClient.GetAdapter()
		if err != nil {
			return nil, fmt.Errorf("failed to get power adapter status: %w", err)
		}
	}

	return &statusData{
		charging:      charging,
		pluggedIn:     pluggedIn,
		adapter:       adapter,
		currentCharge: currentCharge,
		batteryInfo:   bat,
		config:        conf,
		capabilities:  capabilities,
		noDrain:       noDrain,
	}, nil
}

//nolint:gocyclo
func NewStatusCommand() *cobra.Command {
	var jsonOutput bool

	cmd := &cobra.Command{
		Use:     "status",
		GroupID: gBasic,
		Short:   "查看运行状态",
		Long:    "查看 batt 的运行状态、电池信息和当前配置。",
		RunE: func(cmd *cobra.Command, _ []string) error {
			// Get various info first.
			data, err := fetchStatusData()
			if err != nil {
				return err
			}

			cfg := config.NewFileFromConfig(data.config, "")

			if jsonOutput {
				return printStatusJSON(cmd, data, cfg)
			}

			// Charging status.
			cmd.Println(bold("充电状态："))

			switch data.capabilities.ChargeControlMode {
			case compatibility.ChargeControlFirmware:
				cmd.Println("  控制模式： " + bold("firmware-managed"))
				cmd.Println("  充电限制生效： " + bool2Text(cfg.UpperLimit() < 100))
				cmd.Println("    固件决定充电时机，睡眠期间仍可限制充电。")
			case compatibility.ChargeControlNative:
				cmd.Println("  控制模式： " + bold("native macOS charge limit"))
				if data.capabilities.NativeExactTargets {
					cmd.Println("  已设置充电上限： " + bool2Text(cfg.UpperLimit() < 100))
					cmd.Println("    新目标可能需要一分钟或更久才能生效。")
					cmd.Println("    macOS 决定充电时机，睡眠时保留上限。")
				} else {
					cmd.Println("  充电限制生效： " + bool2Text(cfg.UpperLimit() < 100 && !data.batteryInfo.FullChargeOverrideActive()))
					cmd.Println("    batt 设置系统设置 → 电池中的原生上限。macOS 决定充电时机，睡眠时保留上限。")
				}
				if cfg.UpperLimit() < 100 && data.batteryInfo.FullChargeOverrideActive() {
					notice := powerinfo.FullChargeOverrideNotice
					if data.batteryInfo.FullChargeOverrideAtFull(data.currentCharge) {
						notice = powerinfo.FullChargeOverrideAtFullNotice
					}
					cmd.Println("  提示： " + notice)
				} else if cfg.UpperLimit() < 100 && data.batteryInfo.ChargeLimitPendingActive() {
					cmd.Println("  提示： " + powerinfo.ChargeLimitPendingNotice)
				}
			case compatibility.ChargeControlAdapter:
				cmd.Println("  控制模式： " + bold("adapter (wall power)"))
				cmd.Println("  充电限制生效： " + bool2Text(cfg.UpperLimit() < 100))
				cmd.Println("    到达上限时断开外接供电，降至下限时恢复。仅在唤醒时有效，睡眠前停止充电。")
			case compatibility.ChargeControlUnsupported:
				cmd.Println("  控制模式： " + bold("unsupported"))
			default:
				additionalMsg := " (refreshes can take up to 2 minutes)"
				cmd.Println("  允许充电： " + bool2Text(data.charging) + additionalMsg)
				if narration := chargingNarration(data, cfg); narration != "" {
					cmd.Println("    " + narration)
				}
			}

			if data.capabilities.AdapterControl {
				cmd.Println("  使用外接电源： " + bool2Text(data.adapter))
				if until := cfg.AdapterDisableUntil(); !until.IsZero() {
					cmd.Printf("  Re-enabling power adapter: %s\n", bold("in %s (%s)", formatRestoreDelay(time.Until(until)), until.Local().Format(time.DateTime)))
				}
			}

			cmd.Println()

			// Battery Info.
			cmd.Println(bold("电池状态："))

			cmd.Printf("  当前电量：%s\n", bold("%d%%", data.currentCharge))

			if ttl := computeTimeToLimit(data, cfg); ttl != nil {
				target, _ := chargeTarget(cfg)
				label := "距充电上限"
				if cfg.ChargeOnceTarget() > 0 {
					label = "距单次目标"
				}
				cmd.Printf("  %s (%d%%): %s\n", label, target, bold("约 %d 分钟", *ttl))
			}

			var displayState string
			switch data.batteryInfo.State {
			case powerinfo.Charging:
				displayState = color.GreenString("充电中")
			case powerinfo.Discharging:
				if data.batteryInfo.ChargeRate != 0 {
					displayState = color.RedString("放电中")
				} else {
					displayState = "未充电"
				}
			case powerinfo.Full:
				displayState = "已充满"
			default:
				displayState = "未充电"
			}
			cmd.Printf("  状态：%s\n", bold("%s", displayState))
			batteryHealth := 0.0
			if data.batteryInfo.DesignCapacity > 0 {
				batteryHealth = float64(data.batteryInfo.MaxCapacity) / float64(data.batteryInfo.DesignCapacity) * 100
			}
			cmd.Printf("  满充容量：%s / %d mAh（%d%%）\n",
				bold("%d mAh", data.batteryInfo.MaxCapacity),
				data.batteryInfo.DesignCapacity,
				int(batteryHealth),
			)
			// Show charge rate in Watts with sign (+ charging, - discharging) and bright color (bold)
			watts := float64(data.batteryInfo.ChargeRate) / 1e3
			var rateStr string
			switch {
			case watts > 0:
				rateStr = color.New(color.Bold, color.FgGreen).Sprintf("%+.1f W", watts)
			case watts < 0:
				rateStr = color.New(color.Bold, color.FgRed).Sprintf("%+.1f W", watts)
			default:
				rateStr = bold("%+.1f W", watts)
			}
			cmd.Printf("  充电功率：%s\n", rateStr)
			cmd.Printf("  电压：%s\n", bold("%.2f V", data.batteryInfo.DesignVoltage))

			cmd.Println()

			// Config.
			cmd.Println(bold("电池配置："))
			if cfg.UpperLimit() < 100 {
				cmd.Printf("  充电上限：%s\n", bold("%d%%", cfg.UpperLimit()))
				if data.capabilities.Supports(compatibility.FeatureLowerLimit) {
					cmd.Printf("  充电下限：%s\n", bold("%d%%", cfg.LowerLimit()))
				}
			} else {
				cmd.Printf("  充电上限：%s\n", bold("100%%（未启用限制）"))
				if until := cfg.DisableUntil(); !until.IsZero() {
					cmd.Printf("  恢复 %d%% 上限：%s\n", cfg.PreDisableLimit(), bold("in %s (%s)", formatRestoreDelay(time.Until(until)), until.Local().Format(time.DateTime)))
				}
			}
			if target := cfg.ChargeOnceTarget(); target > 0 {
				cmd.Printf("  单次充电：%s\n", bold("to %d%% (now %d%%)", target, data.currentCharge))
			}
			if data.capabilities.SleepHooks {
				cmd.Printf("  充电时阻止闲置睡眠：%s\n", bool2Text(cfg.PreventIdleSleep()))
				cmd.Printf("  限制充电时在睡眠前停止充电：%s\n", bool2Text(cfg.DisableChargingPreSleep()))
				cmd.Printf("  充电时阻止系统睡眠：%s\n", bool2Text(cfg.PreventSystemSleep()))
			} else {
				cmd.Println("  旧版睡眠控制： " + bold("不支持或无需启用"))
			}
			if data.capabilities.Supports(compatibility.FeatureAdapterSleepPolicy) {
				cmd.Printf("  断开适配器时阻止睡眠：%s\n", bool2Text(cfg.PreventSleepOnAdapterDisable()))
			}
			cmd.Printf("  允许普通用户访问守护进程：%s\n", bool2Text(cfg.AllowNonRootAccess()))
			if data.noDrain != nil && data.capabilities.NativeExactTargets {
				label := "已停用"
				switch data.noDrain.Phase {
				case "active":
					label = "active (wall power above the limit)"
				case "waiting":
					label = "waiting for other apps' sleep prevention"
				case "error":
					label = "unavailable; regular native limit restored"
				case "off":
					if data.noDrain.Enabled {
						label = "已启用"
					}
				}
				cmd.Printf("  防掉电（powerd）：%s\n", bold("%s", label))
				if data.noDrain.Message != "" && data.noDrain.Phase != "active" {
					cmd.Printf("    %s\n", data.noDrain.Message)
				}
			}

			if data.capabilities.MagSafeLED {
				mode := cfg.ControlMagSafeLED()
				enabled := mode != config.ControlMagSafeModeDisabled
				ledStatus := bool2Text(enabled)
				if mode == config.ControlMagSafeModeAlwaysOff {
					ledStatus += " (" + bold("always off") + ")"
				}
				cmd.Printf("  控制 MagSafe 指示灯：%s\n", ledStatus)
			} else {
				cmd.Println("  控制 MagSafe 指示灯： " + bold("unsupported"))
			}

			cmd.Println()
			cmd.Println(bold("硬件兼容性："))
			cmd.Printf("  充电控制模式：%s\n", bold("%s", data.capabilities.ChargeControlMode))
			if limits := data.capabilities.SupportedLimits; len(limits) > 0 && !data.capabilities.NativeExactTargets {
				cmd.Printf("  支持的充电上限：%s\n", bold("%s", compatibility.FormatLimits(limits)))
			}
			cmd.Printf("  睡眠事件处理：%s\n", bool2Text(data.capabilities.SleepHooks))
			cmd.Printf("  MagSafe 指示灯控制：%s\n", bool2Text(data.capabilities.MagSafeLED))
			cmd.Printf("  电源适配器控制：%s\n", bool2Text(data.capabilities.AdapterControl))
			cmd.Printf("  自动校准：%s\n", bool2Text(data.capabilities.Calibration))

			cmd.Println()

			tr, err := apiClient.GetTelemetry(false, true)
			if data.capabilities.Calibration && err == nil && tr.Calibration != nil {
				cmd.Println(bold("校准状态："))
				cmd.Printf("  阶段：%s\n", bold("%s", string(tr.Calibration.Phase)))
				if tr.Calibration.Phase != calibration.PhaseIdle {
					cmd.Printf("  开始：%s\n", bold("%s", tr.Calibration.StartedAt.Format(time.DateTime)))
				}

				cron := cfg.Cron()
				if cron == "" {
					cmd.Printf("  计划：%s\n", bold("已停用"))
				} else {
					cmd.Printf("  计划：%s（%s）\n", bold("%s", tr.Calibration.ScheduledAt.Format(time.DateTime)), cfg.Cron())
				}
			}

			return nil
		},
	}

	cmd.Flags().BoolVar(&jsonOutput, "json", false, "以 JSON 格式输出状态")

	return cmd
}

func bool2Text(b bool) string {
	if b {
		return color.New(color.Bold, color.FgGreen).Sprint("✔")
	}
	return color.New(color.Bold, color.FgRed).Sprint("✘")
}

func bold(format string, a ...interface{}) string {
	return color.New(color.Bold).Sprintf(format, a...)
}
