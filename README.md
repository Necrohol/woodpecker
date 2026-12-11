# Woodpecker CI Gentoo Overlay

A specialized Gentoo overlay for [Woodpecker CI](https://woodpecker-ci.org), providing pre-compiled binaries for **amd64**, **arm**, **arm64**, and **riscv64**.

This overlay is automatically updated daily via GitHub Actions to ensure the latest releases are always available.

## 🚀 Quick Install (The Lean Way)

You can add this overlay directly to Portage without installing extra tools like `eselect-repository`.

```bash
# 1. Download the repository configuration
sudo wget https://githubusercontent.com -O /etc/portage/repos.conf/woodpecker.conf

# 2. Sync the overlay
sudo emaint sync -r woodpecker
```

## Converting systemd timer schedules

The optional `.github/scripts/systemd-timer-to-cron.py` helper converts supported
`OnCalendar` entries to five-field cron expressions:

```bash
python3 .github/scripts/systemd-timer-to-cron.py example.timer
```

It intentionally rejects schedules that cron cannot represent faithfully,
including non-zero seconds, explicit years, persistent timers, and relative
timer triggers. It does not create crontab entries or infer the command to run;
review the output and attach the schedule to the appropriate command yourself.
