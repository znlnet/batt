//go:build !brew

package main

import (
	"errors"
	"fmt"
	"log/slog"
	"os"
	"path/filepath"

	pkgerrors "github.com/pkg/errors"
	"github.com/spf13/cobra"

	"github.com/charlie0129/batt/pkg/config"
	"github.com/charlie0129/batt/pkg/daemon"
	"github.com/charlie0129/batt/pkg/smc"
	daemonutils "github.com/charlie0129/batt/pkg/utils/daemon"
)

func init() {
	// Only non-homebrew version has install and uninstall commands.
	commandGroups = append(commandGroups, gInstallation)
}

// NewInstallCommand .
func NewInstallCommand() *cobra.Command {
	allowNonRootAccess := false

	cmd := &cobra.Command{
		Use:     "install",
		Short:   "为所有用户安装 batt 守护进程",
		GroupID: gInstallation,
		Long: "以 root 身份将守护进程注册到 launchd，开机自动启动。默认仅 root 可访问。--allow-non-root-access 允许其他本机用户控制充电。",
		RunE: func(cmd *cobra.Command, _ []string) error {
			conf, err := config.NewFile(configPath)
			if err != nil {
				return err
			}

			conf.SetAllowNonRootAccess(allowNonRootAccess)
			if allowNonRootAccess {
				slog.Info("non-root users are allowed to access the batt daemon.")
			} else {
				slog.Info("only root user is allowed to access the batt daemon.")
			}

			err = daemonutils.Install()
			if err != nil {
				// check if current user is root
				if os.Geteuid() != 0 {
					slog.Error("请以 root 身份执行此命令")
				}
				return fmt.Errorf("failed to install daemon: %v. Are you root?", err)
			}

			err = conf.Save()
			if err != nil {
				return pkgerrors.Wrapf(err, "failed to save config")
			}

			slog.Info("安装成功")

			exePath, _ := os.Executable()

			cmd.Printf("`launchd' will use current binary (%s) at startup so please make sure you do not move this binary. Once this binary is moved or deleted, you will need to run ``batt install'' again.\n", exePath)

			return nil
		},
	}

	cmd.Flags().BoolVar(&allowNonRootAccess, "allow-non-root-access", false, "允许非 root 用户访问守护进程。")

	return cmd
}

type uninstallHardware interface {
	IsChargingControlCapable() bool
	ResetChargeControl() error
	IsAdapterControlCapable() bool
	EnableAdapter() error
}

// restoreUninstallState puts the Mac back into its normal state once the daemon
// is gone: wall power first, then the system sleep setting. Nothing restores the
// sleep setting after this command, so a failed charge-limit reset must not skip
// it. Every failure is reported after all steps ran. An adapter that stays cut
// is the exception: sleep stays held then, because the Mac still runs on battery.
func restoreUninstallState(hardware uninstallHardware, resetCharging bool, recoverSleep func() error) error {
	var resetErr error
	if resetCharging && hardware.IsChargingControlCapable() {
		slog.Info("resetting charge limits")
		resetErr = hardware.ResetChargeControl()
	}
	if hardware.IsAdapterControlCapable() {
		if err := hardware.EnableAdapter(); err != nil {
			return fmt.Errorf("failed to enable adapter (charge-limit reset: %v): %w", resetErr, err)
		}
	}

	var errs []error
	if resetErr != nil {
		errs = append(errs, fmt.Errorf("failed to reset charge control: %w", resetErr))
	}
	if err := recoverSleep(); err != nil {
		errs = append(errs, fmt.Errorf("failed to restore system sleep setting: %w", err))
	}
	return errors.Join(errs...)
}

// NewUninstallCommand .
func NewUninstallCommand() *cobra.Command {
	noResetCharging := false

	cmd := &cobra.Command{
		Use:     "uninstall",
		Short:   "卸载系统级 batt 守护进程",
		GroupID: gInstallation,
		Long: "以 root 身份停止守护进程并从 launchd 移除。",
		RunE: func(cmd *cobra.Command, _ []string) error {
			err := daemonutils.Uninstall()
			if err != nil {
				// check if current user is root
				if os.Geteuid() != 0 {
					slog.Error("请以 root 身份执行此命令")
				}
				return fmt.Errorf("failed to uninstall daemon: %v", err)
			}

			// Wall power must be restored before recovering SleepDisabled, even
			// when --no-reset-charging skips the charge-limit reset.
			smcC := smc.New()
			if err := smcC.Open(); err != nil {
				return fmt.Errorf("failed to open SMC: %w", err)
			}
			defer func() { _ = smcC.Close() }()

			sleepStatePath := "/etc/batt.sleep.json"
			if configPath != "" {
				sleepStatePath = filepath.Join(filepath.Dir(configPath), "batt.sleep.json")
			}
			err = restoreUninstallState(smcC, !noResetCharging, func() error {
				return daemon.RecoverSleepDisabled(sleepStatePath)
			})
			if err != nil {
				return err
			}

			fmt.Println("卸载成功")

			cmd.Printf("Your config is kept in %s, in case you want to use `batt' again. If you want a complete uninstall, you can remove both config file and batt itself manually.\n", configPath)

			return nil
		},
	}

	cmd.Flags().BoolVar(&noResetCharging, "no-reset-charging", false, "卸载时保留充电限制")

	return cmd
}
