#!/usr/bin/bash
systemctl enable zro-killswitch.service
systemctl --global enable zro-center.service zro-brief.timer zro-backup.timer zro-retention.timer
