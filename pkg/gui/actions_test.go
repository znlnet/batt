package gui

import (
	"testing"
	"time"
)

func TestTemporaryDisableDuration(t *testing.T) {
	tests := []struct {
		item menuItem
		want time.Duration
	}{
		{item: itemDisableLimit1Hour, want: time.Hour},
		{item: itemDisableLimit2Hours, want: 2 * time.Hour},
		{item: itemDisableLimit4Hours, want: 4 * time.Hour},
		{item: itemDisableLimit8Hours, want: 8 * time.Hour},
		{item: itemDisableLimit12Hours, want: 12 * time.Hour},
		{item: itemDisableLimit24Hours, want: 24 * time.Hour},
		{item: itemDisableLimit2Days, want: 2 * 24 * time.Hour},
		{item: itemDisableLimit3Days, want: 3 * 24 * time.Hour},
		{item: itemDisableLimit7Days, want: 7 * 24 * time.Hour},
		{item: itemForceDischarge1Hour, want: time.Hour},
		{item: itemForceDischarge2Hours, want: 2 * time.Hour},
		{item: itemForceDischarge4Hours, want: 4 * time.Hour},
		{item: itemForceDischarge8Hours, want: 8 * time.Hour},
	}

	for _, tt := range tests {
		if got := temporaryDisableDuration(tt.item); got != tt.want {
			t.Errorf("temporaryDisableDuration(%d) = %s, want %s", tt.item, got, tt.want)
		}
	}
}

func TestTemporaryAdapterDisableCountdownTitle(t *testing.T) {
	tests := []struct {
		remaining time.Duration
		want      string
	}{
		{remaining: 2*time.Hour + time.Minute, want: "恢复外接电源还需 2 小时 1 分钟"},
		{remaining: 30 * time.Second, want: "恢复外接电源还需 1 分钟"},
		{remaining: 0, want: "正在恢复外接电源…"},
	}
	for _, tt := range tests {
		if got := temporaryAdapterDisableCountdownTitle(tt.remaining); got != tt.want {
			t.Errorf("temporaryAdapterDisableCountdownTitle(%s) = %q, want %q", tt.remaining, got, tt.want)
		}
	}
}

func TestTemporaryDisableCountdownTitle(t *testing.T) {
	tests := []struct {
		name      string
		remaining time.Duration
		want      string
	}{
		{name: "days", remaining: 7 * 24 * time.Hour, want: "恢复至 80% 还需 7 天"},
		{name: "composite", remaining: 49*time.Hour + time.Minute, want: "恢复至 80% 还需 2 天 1 小时 1 分钟"},
		{name: "rounds up partial minute", remaining: 30 * time.Second, want: "恢复至 80% 还需 1 分钟"},
		{name: "elapsed", remaining: 0, want: "正在恢复 80% 上限…"},
	}

	for _, tt := range tests {
		t.Run(tt.name, func(t *testing.T) {
			if got := temporaryDisableCountdownTitle(80, tt.remaining); got != tt.want {
				t.Errorf("temporaryDisableCountdownTitle() = %q, want %q", got, tt.want)
			}
		})
	}
}

func TestChargeOnceLimitTitle(t *testing.T) {
	tests := []struct {
		limit int
		want  string
	}{
		{limit: 70, want: "立即充至 70%"},
		{limit: 50, want: "立即充至 50%"},
		// Without a limit there is nothing to charge to, so the item keeps a
		// neutral label until the daemon reports one.
		{limit: 100, want: "立即充至上限"},
		{limit: 0, want: "立即充至上限"},
	}

	for _, tt := range tests {
		if got := chargeOnceLimitTitle(tt.limit); got != tt.want {
			t.Errorf("chargeOnceLimitTitle(%d) = %q, want %q", tt.limit, got, tt.want)
		}
	}
}

func TestChargeOnceStatusTitle(t *testing.T) {
	tests := []struct {
		target        int
		currentCharge int
		want          string
	}{
		{target: 70, currentCharge: 58, want: "正在充至 70%，当前 58%"},
		{target: 100, currentCharge: 71, want: "正在充至 100%，当前 71%"},
		{target: 100, currentCharge: 0, want: "正在充至 100%…"},
	}

	for _, tt := range tests {
		if got := chargeOnceStatusTitle(tt.target, tt.currentCharge); got != tt.want {
			t.Errorf("chargeOnceStatusTitle(%d, %d) = %q, want %q", tt.target, tt.currentCharge, got, tt.want)
		}
	}
}
