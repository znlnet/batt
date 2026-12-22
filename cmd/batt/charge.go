package main

import (
	"fmt"
	"log/slog"

	"github.com/spf13/cobra"

	"github.com/charlie0129/batt/pkg/compatibility"
)

// NewChargeCommand returns the one-time charge commands. A one-time charge
// charges the battery once and then hands control straight back to the
// configured charge limit, which it never changes.
func NewChargeCommand() *cobra.Command {
	cmd := &cobra.Command{
		Use:     "charge",
		Short:   "单次充电，保留原有上限",
		GroupID: gBasic,
		Long: "单次充电结束后自动恢复原有上限。",
		Example: `  batt charge now
  batt charge full
  batt charge cancel`,
	}

	cmd.AddCommand(
		&cobra.Command{
			Use:   "now",
			Short: "立即充至设定上限",
			Long: "无需等到电量低于下限，立即充至上限。原生模式由 macOS 决定何时充电，可使用 batt charge full。",
			Args: cobra.NoArgs,
			RunE: func(_ *cobra.Command, _ []string) error {
				return runChargeOnce(
					apiClient.ChargeOnceToLimit,
					"failed to start charging to the charge limit",
					"successfully started charging to the charge limit",
				)
			},
		},
		&cobra.Command{
			Use:   "full",
			Short: "单次充至 100%",
			Long: "单次充至 100% 后自动恢复原上限。",
			Args: cobra.NoArgs,
			RunE: func(_ *cobra.Command, _ []string) error {
				return runChargeOnce(
					apiClient.ChargeOnceToFull,
					"failed to start charging to 100%",
					"successfully started charging to 100%. The charge limit will be restored automatically",
				)
			},
		},
		&cobra.Command{
			Use:   "cancel",
			Short: "取消单次充电",
			Long: "取消单次充电并立即恢复上限。原生模式下可能需要几分钟才能生效。",
			Args: cobra.NoArgs,
			RunE: func(_ *cobra.Command, _ []string) error {
				return runChargeOnce(
					apiClient.CancelChargeOnce,
					"failed to cancel the one-time charge",
					"successfully cancelled the one-time charge",
				)
			},
		},
	)

	return annotateCapability(cmd, compatibility.FeatureChargingControl)
}

func runChargeOnce(call func() (string, error), failure, success string) error {
	ret, err := call()
	if err != nil {
		return fmt.Errorf("%s: %v", failure, err)
	}

	if ret != "" {
		slog.Info(fmt.Sprintf("daemon responded: %s", ret))
	}

	slog.Info(success)

	return nil
}
