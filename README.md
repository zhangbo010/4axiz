# 4axiz

四独立 Z 轴 + 十字激光（PB3）多刀头 Klipper 扩展，适用于 FlyOS 混凝土 3D 打印机（拓维智造 TOPWAY IM）。

**不是完整 Klipper 发行版**，仅包含 2 个 Python 补丁 + 配套配置文件。

---

## 硬件前提

| 项目 | 说明 |
|------|------|
| 结构 | 龙门悬臂 Cartesian，四固定刀头，间距 **66 mm** |
| Z 轴 | 四独立螺杆，共用 **PB4** 上限限位（硬件 STOP_ON_ENDSTOP） |
| 测头 | **PB3** 十字激光（X/Y 并接），用于 XYZ 校准 |
| MCU | 双 MCU：C5 (XY/E0-E2) + D5 (Z×4/E3/probe) |

---

## 仓库结构

```
4axiz/
├── klipper/klippy/
│   ├── kinematics/cartesian_multiz.py   # 四 Z 运动学 + MULTIZ_* 命令
│   └── extras/laser_probe.py            # G38.2 / PROBE_Z_LASER 等
├── config/
│   ├── laser_calibrate.cfg              # 校准宏
│   ├── tools.cfg                        # T0–T3 换头 + save_variables
│   ├── macros_home.cfg                  # HOME_ALL
│   ├── variables.cfg.example            # 校准变量模板
│   └── printer.cfg.snippet              # printer.cfg 接入说明
├── scripts/install.sh                   # FlyOS 一键部署
└── docs/CALIBRATION.md                  # 校准流程详解
```

---

## 快速安装

### 1. 复制 Klipper 补丁

```bash
cp klipper/klippy/kinematics/cartesian_multiz.py  /data/klipper/klippy/kinematics/
cp klipper/klippy/extras/laser_probe.py           /data/klipper/klippy/extras/
```

### 2. 复制配置

```bash
cp config/laser_calibrate.cfg config/tools.cfg config/macros_home.cfg \
   /usr/share/printer_data/config/
cp config/variables.cfg.example /usr/share/printer_data/config/variables.cfg   # 首次
```

### 3. 修改 printer.cfg

参考 `config/printer.cfg.snippet`，确保：

```ini
[include laser_calibrate.cfg]
[include macros_home.cfg]
[include tools.cfg]

[printer]
kinematics: cartesian_multiz

[probe]
pin: ^mcu_d5:PB3
speed: 7.5
```

### 4. 重启 Klipper

```bash
sudo systemctl restart klipper
```

或使用一键脚本：

```bash
sudo bash scripts/install.sh
```

---

## 校准命令

| 命令 | 说明 |
|------|------|
| `TEST_CAL_T0` | **必须先做**：T0 全量 Z+XY 探测，保存 `ref_x/y/z_touch` |
| `TEST_CAL_T1` ~ `TEST_CAL_T3` | 单头全量校准，保存相对 T0 的 `tool_x/y/z_n` |
| `TEST_CAL_ALL` | 全量 T0–T3，**仅开头 HOME 一次** |
| `HOME_ALL` | 归零并重置活动刀头为 T0 |
| `T0` ~ `T3` | 换刀（Z 联动 + X 步进 66mm + offset） |
| `SHOW_TOOL_OFFSETS` | 查看当前 offset |

详细流程见 [docs/CALIBRATION.md](docs/CALIBRATION.md)。

---

## 核心设计

### 四 Z 换刀（cartesian_multiz）

```
MULTIZ_LIFT  → 非活动 Z 抬到 IDLE_Z(97mm)，gcode Z 保持工作高度
G1 X±66      → 龙门移动一个刀头间距
G92 X0       → 重置 gcode X 为 0
MULTIZ_LOWER → 目标 Z 降到工作高度并绑定为活动导轨
SET_GCODE_OFFSET → 应用 tool_y/z 校正
```

### 激光校准（laser_probe + 宏）

1. **Z**：`PROBE_Z_LASER` 下探至 PB3 触发
2. **XY**：`G38.2` 双向探测取中点（`CENTER=` 固定中心，**勿用** `toolhead.position`）
3. **T0** 结果存 `ref_*`；**Tn** 存 `tool_x_n = dx + n×66`、`tool_y_n`、`tool_z_n`

### 速度约定

| 用途 | 写法 | 单位 |
|------|------|------|
| G1 快速移动 | `F{speed × 60}` | mm/min |
| G38.2 / PROBE | `SPEED{probe_speed}` | mm/s（**无等号**） |

---

## 注意事项

- `variables.cfg` 含机器专属数据，**不要提交到 Git**（已在 `.gitignore`）
- 校 Tn 前宏会自动 `SET_GCODE_OFFSET X=0 Y=0 Z=0`，避免旧 offset 干扰
- Klipper 宏名含 `T0`/`T1` 会被截断，持久化宏命名为 `_SAVE_REF_VARS`
- PB4 仅用于 G28 Z 硬件归零，**不参与**激光校准

---

## 许可证

MIT — 见 [LICENSE](LICENSE)

---

## 作者

zhangbo312@gmail.com
