package main

import (
	"fmt"
	"log/slog"

	"github.com/pkg/errors"
	"github.com/spf13/cobra"

	"github.com/charlie0129/batt/pkg/compatibility"
	"github.com/charlie0129/batt/pkg/version"
)

// getVersion fetches the version of both the client and the daemon.
func getVersion() (string, string, error) {
	daemonVersion, err := apiClient.GetVersion()
	if err != nil {
		return version.Version, "", errors.Wrap(err, "failed to get version")
	}
	return version.Version, daemonVersion, nil
}

func NewVersionCommand() *cobra.Command {
	return &cobra.Command{
		Use:   "version",
		Short: "显示版本",
		Run: func(cmd *cobra.Command, _ []string) {
			clientVersion, daemonVersion, err := getVersion()
			if err != nil {
				cmd.Printf("客户端：%s\n", clientVersion)
				slog.Error("failed to get daemon version", "error", err)
				return
			}
			cmd.Printf("客户端：%s\n", clientVersion)
			cmd.Printf("守护进程：%s\n", daemonVersion)
		},
	}
}

func NewLimitCommand() *cobra.Command {
	return annotateCapability(&cobra.Command{
		Use:     "limit [percentage]",
		Short:   "设置充电上限",
		GroupID: gBasic,
		Long: "设置充电上限（10 至 100）。100 表示取消限制。部分机型仅支持固定档位，请先运行 batt status。",
		RunE: func(_ *cobra.Command, args []string) error {
			limit, err := parseIntArg(args, "limit")
			if err != nil {
				return err
			}

			ret, err := apiClient.SetLimit(limit)
			if err != nil {
				return fmt.Errorf("设置充电上限失败：%v", err)
			}

			if ret != "" {
				slog.Info(fmt.Sprintf("daemon responded: %s", ret))
			}

			slog.Info(fmt.Sprintf("已将充电上限设为 %d%%", limit))

			return nil
		},
	}, compatibility.FeatureChargingControl)
}

func NewDisableCommand() *cobra.Command {
	var forDuration string

	cmd := &cobra.Command{
		Use:     "disable",
		Short:   "停用充电限制",
		GroupID: gBasic,
		Long: "允许充至 100%。用 --for 临时停用，例如 batt disable --for=2h。期间重新设置上限会取消自动恢复。",
		Example: `  batt disable
  batt disable --for=1d
  batt disable --for=30m`,
		Args: cobra.NoArgs,
		RunE: func(_ *cobra.Command, _ []string) error {
			if forDuration == "" {
				ret, err := apiClient.SetLimit(100)
				if err != nil {
					return fmt.Errorf("failed to disable batt: %v", err)
				}

				if ret != "" {
					slog.Info(fmt.Sprintf("daemon responded: %s", ret))
				}

				slog.Info("successfully disabled batt. Charge limit has been reset to 100%. To re-enable batt, just set a charge limit using \"batt limit\".")

				return nil
			}

			d, err := parseDuration(forDuration)
			if err != nil {
				return err
			}

			if d <= 0 {
				return fmt.Errorf("duration must be positive, got %s", d)
			}

			ret, err := apiClient.DisableFor(d)
			if err != nil {
				return fmt.Errorf("failed to disable batt: %v", err)
			}

			if ret != "" {
				slog.Info(fmt.Sprintf("daemon responded: %s", ret))
			}

			slog.Info(fmt.Sprintf("successfully disabled batt for %s. The charge limit will be restored automatically.", d))

			return nil
		},
	}

	cmd.Flags().StringVar(&forDuration, "for", "", "临时停用，例如 30m、2h、1d、1w")

	return annotateCapability(cmd, compatibility.FeatureChargingControl)
}

func NewAdapterCommand() *cobra.Command {
	cmd := &cobra.Command{
		Use:     "adapter",
		Short:   "控制外接电源供电",
		GroupID: gBasic,
		Long: "模拟拔插电源。合盖使用外接显示器时，断电会触发睡眠。若启用防睡眠，务必有人看管，切勿将电脑放入包内，以免过热或耗尽电量。",
	}

	var forDuration string
	disableCmd := &cobra.Command{
		Use:   "disable",
		Short: "断开外接电源，改用电池",
		Long: "断开外接供电并使用电池。用 --for 指定时长，到期自动恢复。手动切换会取消定时恢复。",
		Example: `  batt adapter disable
  batt adapter disable --for=2h
  batt adapter disable --for=1d`,
		Args: cobra.NoArgs,
		RunE: func(_ *cobra.Command, _ []string) error {
			if forDuration != "" {
				d, err := parseDuration(forDuration)
				if err != nil {
					return err
				}
				if d <= 0 {
					return fmt.Errorf("duration must be positive, got %s", d)
				}

				ret, err := apiClient.DisableAdapterFor(d)
				if err != nil {
					return fmt.Errorf("failed to disable power adapter: %v", err)
				}
				if ret != "" {
					slog.Info(fmt.Sprintf("daemon responded: %s", ret))
				}
				slog.Info(fmt.Sprintf("successfully disabled power adapter for %s. The power adapter will be enabled automatically.", d))
				return nil
			}

			ret, err := apiClient.SetAdapter(false)
			if err != nil {
				return fmt.Errorf("failed to disable power adapter: %v", err)
			}

			if ret != "" {
				slog.Info(fmt.Sprintf("daemon responded: %s", ret))
			}

			slog.Info("successfully disabled power adapter")

			return nil
		},
	}
	disableCmd.Flags().StringVar(&forDuration, "for", "", "临时断开外接供电，例如 30m、2h、1d、1w")

	cmd.AddCommand(
		disableCmd,
		&cobra.Command{
			Use:   "enable",
			Short: "恢复外接电源",
			RunE: func(_ *cobra.Command, _ []string) error {
				ret, err := apiClient.SetAdapter(true)
				if err != nil {
					return fmt.Errorf("failed to enable power adapter: %v", err)
				}

				if ret != "" {
					slog.Info(fmt.Sprintf("daemon responded: %s", ret))
				}

				slog.Info("successfully enabled power adapter")

				return nil
			},
		},
		&cobra.Command{
			Use:   "status",
			Short: "查看电源适配器状态",
			RunE: func(_ *cobra.Command, _ []string) error {
				ret, err := apiClient.GetAdapter()
				if err != nil {
					return fmt.Errorf("failed to get power adapter status: %v", err)
				}

				if ret {
					slog.Info("外接电源已启用")
				} else {
					slog.Info("外接电源已停用")
				}

				return nil
			},
		},
	)

	return annotateCapability(cmd, compatibility.FeatureAdapterControl)
}

func NewLowerLimitDeltaCommand() *cobra.Command {
	cmd := &cobra.Command{
		Use:     "lower-limit-delta",
		Short:   "设置充电下限与上限的差值",
		GroupID: gAdvanced,
		Long: "高于上限停止充电，低于下限开始充电，中间保持原状态。默认相差 2 个百分点。上限为 60 时，batt lower-limit-delta 5 将下限设为 55。原生模式不支持下限。",
		RunE: func(_ *cobra.Command, args []string) error {
			delta, err := parseIntArg(args, "delta")
			if err != nil {
				return err
			}

			ret, err := apiClient.SetLowerLimitDelta(delta)
			if err != nil {
				return fmt.Errorf("failed to set lower limit delta: %v", err)
			}

			if ret != "" {
				slog.Info(fmt.Sprintf("daemon responded: %s", ret))
			}

			slog.Info(fmt.Sprintf("successfully set lower limit delta to %d%%", delta))

			return nil
		},
	}

	return annotateCapability(cmd, compatibility.FeatureLowerLimit)
}
