#!/bin/bash
# 4axiz 一键部署脚本（FlyOS / Klipper）
# 用法：sudo bash scripts/install.sh [KLIPPER_DIR] [CONFIG_DIR]
#
# 默认路径：
#   KLIPPER_DIR=/data/klipper
#   CONFIG_DIR=/usr/share/printer_data/config

set -e

KLIPPER_DIR="${1:-/data/klipper}"
CONFIG_DIR="${2:-/usr/share/printer_data/config}"
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
TS="$(date +%Y%m%d_%H%M%S)"

echo "== 4axiz install =="
echo "  Klipper: $KLIPPER_DIR"
echo "  Config:  $CONFIG_DIR"

backup() {
    local f="$1"
    if [ -f "$f" ]; then
        cp "$f" "${f}.bak_${TS}"
        echo "  backup: ${f}.bak_${TS}"
    fi
}

echo "-- Klipper patches --"
backup "$KLIPPER_DIR/klippy/kinematics/cartesian_multiz.py"
backup "$KLIPPER_DIR/klippy/extras/laser_probe.py"
cp "$REPO_DIR/klipper/klippy/kinematics/cartesian_multiz.py" \
   "$KLIPPER_DIR/klippy/kinematics/"
cp "$REPO_DIR/klipper/klippy/extras/laser_probe.py" \
   "$KLIPPER_DIR/klippy/extras/"
echo "  copied cartesian_multiz.py + laser_probe.py"

echo "-- Config files --"
for f in laser_calibrate.cfg tools.cfg macros_home.cfg; do
    backup "$CONFIG_DIR/$f"
    cp "$REPO_DIR/config/$f" "$CONFIG_DIR/"
    echo "  copied $f"
done

if [ ! -f "$CONFIG_DIR/variables.cfg" ]; then
    cp "$REPO_DIR/config/variables.cfg.example" "$CONFIG_DIR/variables.cfg"
    echo "  created variables.cfg from example"
fi

echo ""
echo "Done. 请确认 printer.cfg 中："
echo "  kinematics: cartesian_multiz"
echo "  [include laser_calibrate.cfg]"
echo "  [include macros_home.cfg]"
echo "  [include tools.cfg]"
echo "  [probe] pin: ^mcu_d5:PB3"
echo ""
echo "然后重启 Klipper：sudo systemctl restart klipper"
echo "首次校准：TEST_CAL_T0 → TEST_CAL_T1/T2/T3 或 TEST_CAL_ALL"
