package main

import (
	"log/slog"

	"github.com/spf13/cobra"

	"github.com/charlie0129/batt/pkg/daemon"
	"github.com/charlie0129/batt/pkg/version"
)

var (
	// alwaysAllowNonRootAccess indicates whether to always allow non-root users to access the batt daemon.
	alwaysAllowNonRootAccess = false
)

// NewDaemonCommand .
func NewDaemonCommand() *cobra.Command {
	cmd := &cobra.Command{
		Use:     "daemon",
		Hidden:  true,
		Short:   "在前台运行 batt 守护进程",
		GroupID: gAdvanced,
		RunE: func(_ *cobra.Command, _ []string) error {
			slog.Info("batt daemon starting",
				"version", version.Version,
				"commit", version.GitCommit,
			)
			return daemon.Run(configPath, unixSocketPath, alwaysAllowNonRootAccess)
		},
	}

	f := cmd.Flags()

	f.BoolVar(&alwaysAllowNonRootAccess, "always-allow-non-root-access", false,
		"始终允许非 root 用户访问守护进程。")

	return cmd
}
