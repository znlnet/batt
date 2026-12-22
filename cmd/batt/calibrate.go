package main

import (
	"encoding/json"
	"fmt"
	"time"

	"github.com/fatih/color"
	"github.com/spf13/cobra"

	"github.com/charlie0129/batt/pkg/calibration"
	"github.com/charlie0129/batt/pkg/compatibility"
)

func NewCalibrationCommand() *cobra.Command {
	cmd := &cobra.Command{
		Use:     "calibration",
		Aliases: []string{"calibrate", "cali"},
		Short:   "管理电池自动校准",
		Long:    "启动、查看和管理多阶段电池自动校准。",
		GroupID: gAdvanced,
	}

	// start
	startCmd := &cobra.Command{
		Use:   "start",
		Short: "按当前配置开始校准",
		Long: "按当前阈值开始校准。期间会阻止闲置睡眠，但合盖和手动睡眠仍可能中断校准，请保持开盖。",
		RunE: func(_ *cobra.Command, _ []string) error {
			_, err := apiClient.StartCalibration()
			if err != nil {
				return fmt.Errorf("failed to start calibration: %w", err)
			}
			fmt.Println("Calibration started. batt will prevent idle sleep until the session ends.")
			fmt.Println("Warning: closing the lid or explicitly choosing Sleep can still force sleep; keep the lid open during calibration.")
			return nil
		},
	}

	// pause
	pauseCmd := &cobra.Command{
		Use:   "pause",
		Short: "暂停校准",
		RunE: func(_ *cobra.Command, _ []string) error {
			_, err := apiClient.PauseCalibration()
			if err != nil {
				return fmt.Errorf("failed to pause calibration: %w", err)
			}
			fmt.Println("已暂停校准。")
			return nil
		},
	}

	// resume
	resumeCmd := &cobra.Command{
		Use:   "resume",
		Short: "继续校准",
		RunE: func(_ *cobra.Command, _ []string) error {
			_, err := apiClient.ResumeCalibration()
			if err != nil {
				return fmt.Errorf("failed to resume calibration: %w", err)
			}
			fmt.Println("已继续校准。")
			return nil
		},
	}

	// cancel
	cancelCmd := &cobra.Command{
		Use:   "cancel",
		Short: "取消校准并恢复原有设置",
		RunE: func(_ *cobra.Command, _ []string) error {
			_, err := apiClient.CancelCalibration()
			if err != nil {
				return fmt.Errorf("failed to cancel calibration: %w", err)
			}
			fmt.Println("已取消校准并恢复原有状态。")
			return nil
		},
	}

	// status
	statusCmd := &cobra.Command{
		Use:   "status",
		Short: "查看校准状态",
		RunE: func(_ *cobra.Command, _ []string) error {
			tr, err := apiClient.GetTelemetry(false, true)
			if err != nil {
				return fmt.Errorf("failed to fetch calibration status: %w", err)
			}
			if tr.Calibration == nil {
				fmt.Println("No calibration data (idle or unavailable).")
				return nil
			}
			printCalibrationStatus(tr.Calibration)
			return nil
		},
	}

	// discharge-threshold
	dischargeThresholdCmd := &cobra.Command{
		Use:   "discharge-threshold <percentage>",
		Short: "设置校准放电阈值（百分比）",
		Long: "设置校准时的放电阈值（10 至 50）。",
		Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			var threshold int
			if _, err := fmt.Sscanf(args[0], "%d", &threshold); err != nil {
				return fmt.Errorf("invalid threshold: %w", err)
			}
			if threshold < 10 || threshold > 50 {
				return fmt.Errorf("threshold must be between 10 and 50, got %d", threshold)
			}
			msg, err := apiClient.SetCalibrationDischargeThreshold(threshold)
			if err != nil {
				return fmt.Errorf("failed to set discharge threshold: %w", err)
			}
			fmt.Println(msg)
			return nil
		},
	}

	// hold-duration
	holdDurationCmd := &cobra.Command{
		Use:   "hold-duration <minutes>",
		Short: "设置校准时满电保持时间（分钟）",
		Long: "设置校准时维持满电的分钟数（10 至 1440）。",
		Args: cobra.ExactArgs(1),
		RunE: func(_ *cobra.Command, args []string) error {
			var minutes int
			if _, err := fmt.Sscanf(args[0], "%d", &minutes); err != nil {
				return fmt.Errorf("invalid duration: %w", err)
			}
			if minutes < 10 || minutes > 1440 {
				return fmt.Errorf("duration must be between 10 and 1440 minutes (24 hours), got %d", minutes)
			}
			msg, err := apiClient.SetCalibrationHoldDurationMinutes(minutes)
			if err != nil {
				return fmt.Errorf("failed to set hold duration: %w", err)
			}
			fmt.Println(msg)
			return nil
		},
	}

	cmd.AddCommand(startCmd, pauseCmd, resumeCmd, cancelCmd, statusCmd, dischargeThresholdCmd, holdDurationCmd)
	return annotateCapability(cmd, compatibility.FeatureCalibration)
}

func printCalibrationStatus(st *calibration.Status) {
	bold := func(format string, a ...interface{}) string { return color.New(color.Bold).Sprintf(format, a...) }
	fmt.Printf("阶段：%s\n", bold("%s", string(st.Phase)))
	fmt.Printf("电量：%s\n", bold("%d%%", st.ChargePercent))
	fmt.Printf("已接电源：%v\n", st.PluggedIn)
	if st.Phase == calibration.PhaseHold && st.RemainingHoldSecs > 0 {
		fmt.Printf("剩余保持时间：%s\n", bold("%dm%ds", st.RemainingHoldSecs/60, st.RemainingHoldSecs%60))
	}
	if st.TargetPercent > 0 && st.Phase == calibration.PhasePostHold {
		fmt.Printf("放电目标：%s\n", bold("%d%%", st.TargetPercent))
	}
	if !st.StartedAt.IsZero() {
		fmt.Printf("开始时间：%s（%s 前）\n", st.StartedAt.Format(time.RFC3339), time.Since(st.StartedAt).Round(time.Second))
	}
	fmt.Printf("已暂停：%v\n", st.Paused)
	fmt.Printf("可暂停：%v  可取消：%v\n", st.CanPause, st.CanCancel)
	if st.Message != "" {
		fmt.Printf("消息：%s\n", st.Message)
	}
	// Raw JSON (debug flag maybe later). For now always show if error phase.
	if st.Message != "" {
		b, _ := json.MarshalIndent(st, "", "  ")
		fmt.Println("-- raw --")
		fmt.Println(string(b))
	}
}
