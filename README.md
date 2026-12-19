# 4axiz

**四独立 Z 轴 + 十字激光（PB3）多刀头 Klipper 扩展，适用于 FlyOS 混凝土 3D 打印机（拓维智造 TOPWAY IM）。**

[![GitHub stars](https://img.shields.io/github/stars/zhangbo010/4axiz?style=social)](https://github.com/zhangbo010/4axiz/stargazers)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![GitHub last commit](https://img.shields.io/github/last-commit/zhangbo010/4axiz)](https://github.com/zhangbo010/4axiz/commits)
![Python](https://img.shields.io/badge/Python-Klipper%20extension-blue.svg)

<p align="center">
  <a href="#快速开始">快速开始</a> ·
  <a href="docs/CALIBRATION.md">校准流程</a> ·
  <a href="#使用指南">使用指南</a>
</p>

---

## 功能概览

- **定位与边界**：四独立 Z 轴 + 十字激光（PB3）多刀头 Klipper 扩展，适用于 FlyOS 混凝土 3D 打印机（拓维智造 TOPWAY IM）；**不是完整 Klipper 发行版**，仅包含 2 个 Python 补丁 + 配套配置文件。
- **四独立 Z 轴**：`cartesian_multiz.py` 实现四 Z 运动学，提供 `MULTIZ_*` 命令。
- **十字激光校准**：`laser_probe.py` 提供 `G38.2` / `PROBE_Z_LASER` 等，用于 XYZ 校准。
- **多刀头换刀**：`tools.cfg` 提供 T0–T3 换头与 `save_variables`；换刀含 Z 联动 + X 步进 66 mm + offset。
- **校准命令齐全**：`laser_calibrate.cfg` 提供 `TEST_CAL_T0`～`TEST_CAL_T3`、`TEST_CAL_ALL`、`HOME_ALL`、`SHOW_TOOL_OFFSETS`。
- **双 MCU 硬件**：C5（XY/E0-E2）+ D5（Z×4/E3/probe）双 MCU；四独立螺杆共用 PB4 上限限位。
- **PB3 十字激光测头**：X/Y 并接，用于 XYZ 校准；PB4 仅用于 G28 Z 硬件归零，不参与激光校准。
- **速度约定**：G1 快速移动用 `F{speed × 60}`（mm/min）；G38.2 / PROBE 用 `SPEED{probe_speed}`（mm/s，无等号）。
- **FlyOS 一键部署**：`scripts/install.sh` 提供一键部署，也可按步骤手动复制补丁和配置。

---

## 支持状态

下表依据仓库 README 与 `docs/CALIBRATION.md` 整理；除文件存在外，行为均**未独立复核**。

| 形态 | 状态 | 说明 |
|------|------|------|
| 四 Z 运动学（`klipper/klippy/kinematics/cartesian_multiz.py`） | 文档所述，未独立复核 | 四 Z 运动学 + `MULTIZ_*` 命令。 |
| 激光探针（`klipper/klippy/extras/laser_probe.py`） | 文档所述，未独立复核 | `G38.2` / `PROBE_Z_LASER` 等。 |
| 校准宏（`config/laser_calibrate.cfg`） | 文档所述，未独立复核 | `TEST_CAL_T0`～`TEST_CAL_T3`、`TEST_CAL_ALL` 等。 |
| 换头与配置（`config/tools.cfg`、`config/macros_home.cfg`） | 已提供 | T0–T3 换头 + `save_variables`；`HOME_ALL`。 |
| FlyOS 一键部署（`scripts/install.sh`） | 已提供 | `sudo bash scripts/install.sh`。 |
| 适用机型 | FlyOS 混凝土 3D 打印机（拓维智造 TOPWAY IM） | 不是完整 Klipper 发行版，仅包含 2 个 Python 补丁 + 配套配置文件。 |

---

## 快速开始

在仓库根目录执行以下步骤（路径为原 README 使用的 FlyOS 路径，如实际不同请替换）。

```bash
cp klipper/klippy/kinematics/cartesian_multiz.py  /data/klipper/klippy/kinematics/
cp klipper/klippy/extras/laser_probe.py           /data/klipper/klippy/extras/

cp config/laser_calibrate.cfg config/tools.cfg config/macros_home.cfg \
   /usr/share/printer_data/config/
cp config/variables.cfg.example /usr/share/printer_data/config/variables.cfg   # 首次
```

参考 `config/printer.cfg.snippet`，在 `printer.cfg` 中确保：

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

然后重启 Klipper（也可用一键脚本）：

```bash
sudo systemctl restart klipper
# 或
sudo bash scripts/install.sh
```

首次使用先执行 `TEST_CAL_T0`；校准命令与完整流程见 [docs/CALIBRATION.md](docs/CALIBRATION.md) 和 [使用指南](#使用指南)。

---

## 技术栈

| 类别 | 技术 |
|------|------|
| 平台 | Klipper（FlyOS） |
| 实现语言 | Python（Klipper 运动学、extras）；Klipper G-code 宏 |
| 运动学 | `cartesian_multiz`（四 Z 运动学） |
| 探针 | `laser_probe`（PB3 十字激光，`G38.2` / `PROBE_Z_LASER`） |
| 配置 | Klipper `printer.cfg`、`save_variables` / `variables.cfg`、`.cfg` 宏 |
| 安装 | Shell（`scripts/install.sh`）、systemd 服务（`sudo systemctl restart klipper`） |
| 硬件 | 双 MCU：C5 (XY/E0-E2) + D5 (Z×4/E3/probe)；PB4 上限限位；PB3 十字激光 |

---

## 使用指南

### 硬件前提

| 项目 | 说明 |
|------|------|
| 结构 | 龙门悬臂 Cartesian，四固定刀头，间距 **66 mm** |
| Z 轴 | 四独立螺杆，共用 **PB4** 上限限位（硬件 STOP_ON_ENDSTOP） |
| 测头 | **PB3** 十字激光（X/Y 并接），用于 XYZ 校准 |
| MCU | 双 MCU：C5 (XY/E0-E2) + D5 (Z×4/E3/probe) |

### 仓库结构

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

### 安装步骤

#### 1. 复制 Klipper 补丁

```bash
cp klipper/klippy/kinematics/cartesian_multiz.py  /data/klipper/klippy/kinematics/
cp klipper/klippy/extras/laser_probe.py           /data/klipper/klippy/extras/
```

#### 2. 复制配置

```bash
cp config/laser_calibrate.cfg config/tools.cfg config/macros_home.cfg \
   /usr/share/printer_data/config/
cp config/variables.cfg.example /usr/share/printer_data/config/variables.cfg   # 首次
```

#### 3. 修改 printer.cfg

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

#### 4. 重启 Klipper

```bash
sudo systemctl restart klipper
```

或使用一键脚本：

```bash
sudo bash scripts/install.sh
```

### 校准命令

| 命令 | 说明 |
|------|------|
| `TEST_CAL_T0` | **必须先做**：T0 全量 Z+XY 探测，保存 `ref_x/y/z_touch` |
| `TEST_CAL_T1` ~ `TEST_CAL_T3` | 单头全量校准，保存相对 T0 的 `tool_x/y/z_n` |
| `TEST_CAL_ALL` | 全量 T0–T3，**仅开头 HOME 一次** |
| `HOME_ALL` | 归零并重置活动刀头为 T0 |
| `T0` ~ `T3` | 换刀（Z 联动 + X 步进 66mm + offset） |
| `SHOW_TOOL_OFFSETS` | 查看当前 offset |

详细流程见 [docs/CALIBRATION.md](docs/CALIBRATION.md)。

### 核心设计

#### 四 Z 换刀（cartesian_multiz）

```
MULTIZ_LIFT  → 非活动 Z 抬到 IDLE_Z(97mm)，gcode Z 保持工作高度
G1 X±66      → 龙门移动一个刀头间距
G92 X0       → 重置 gcode X 为 0
MULTIZ_LOWER → 目标 Z 降到工作高度并绑定为活动导轨
SET_GCODE_OFFSET → 应用 tool_y/z 校正
```

#### 激光校准（laser_probe + 宏）

1. **Z**：`PROBE_Z_LASER` 下探至 PB3 触发
2. **XY**：`G38.2` 双向探测取中点（`CENTER=` 固定中心，**勿用** `toolhead.position`）
3. **T0** 结果存 `ref_*`；**Tn** 存 `tool_x_n = dx + n×66`、`tool_y_n`、`tool_z_n`

#### 速度约定

| 用途 | 写法 | 单位 |
|------|------|------|
| G1 快速移动 | `F{speed × 60}` | mm/min |
| G38.2 / PROBE | `SPEED{probe_speed}` | mm/s（**无等号**） |

### 注意事项

- `variables.cfg` 含机器专属数据，**不要提交到 Git**（已在 `.gitignore`）
- 校 Tn 前宏会自动 `SET_GCODE_OFFSET X=0 Y=0 Z=0`，避免旧 offset 干扰
- Klipper 宏名含 `T0`/`T1` 会被截断，持久化宏命名为 `_SAVE_REF_VARS`
- PB4 仅用于 G28 Z 硬件归零，**不参与**激光校准

### 校准流程（docs/CALIBRATION.md 补充）

以下为 [docs/CALIBRATION.md](docs/CALIBRATION.md) 的补充摘要，完整流程以该文档为准。

#### 前置条件

1. 已完成机械安装，PB3 十字激光对准工作区
2. `_CAL_ZONE` 参数已按机器调整（默认 `center_x=11, center_y=3, radius=5`）
3. 已执行 `HOME_ALL` 或 `G28`，Z 轴已归零

#### 推荐顺序：T0 基准（必须）

```text
TEST_CAL_T0
```

流程：

1. `HOME_ALL` 归零
2. 移到十字区中心
3. Z 下探（`PROBE_Z_LASER`）→ 记录 `z_touch`
4. X/Y 双向 G38.2 探测 → 记录 `last_x`, `last_y`
5. 写入 `variables.cfg`：`ref_x`, `ref_y`, `ref_z`, `ref_z_touch`

#### 第二步：T1–T3（可逐个或一次）

单头（各自 HOME）：

```text
TEST_CAL_T1
TEST_CAL_T2
TEST_CAL_T3
```

或全量（只 HOME 一次）：

```text
TEST_CAL_ALL
```

每个 Tn 流程：

1. 切换到 Tn
2. **清零 offset**（`SET_GCODE_OFFSET X=0 Y=0 Z=0`）
3. 全量 Z+XY 探测（与 T0 相同）
4. 计算相对 T0 偏差并保存：`tool_x_n = (tx - ref_x) + n × 66`、`tool_y_n = ty - ref_y`、`tool_z_n = z_touch - ref_z_touch`

#### 验证

```text
SHOW_TOOL_OFFSETS
```

换刀测试：

```text
T0
G1 X10 Y10 F900
T1
G1 X10 Y10 F900    ; 应落在相同物理位置（±校正精度）
T0
```

#### 校准常见问题

| 现象 | 原因 | 处理 |
|------|------|------|
| T1 XY 跑到错误 X | `_PROBE_BIDIR` 读了错误的 `toolhead.position` | 已修复：使用 `CENTER=` 参数 |
| T1 探测受旧 offset 影响 | 换头后仍带着 `tool_z_1` 等 | 校 Tn 前自动清零 offset |
| `G38.2 SPEED=7.5` 报错 | Klipper 不支持等号写法 | 使用 `G38.2 X20 SPEED7.5` |
| 宏名 `_PERSIST_T0_REF` 被截断 | Klipper 宏名 T0/T1 特殊处理 | 已改名为 `_SAVE_REF_VARS` |
| 换头时 Z 先下后上 | `MULTIZ_LIFT/LOWER` 四 Z 联动正常行为 | 非 bug |

#### 参数调整

在 `laser_calibrate.cfg` 的 `_CAL_ZONE` 中：

```ini
variable_center_x: 11      # 十字区中心 X
variable_center_y: 3       # 十字区中心 Y
variable_radius: 5         # 双向探测半行程
variable_move_speed: 15    # 快速移动 mm/s
variable_probe_speed: 7.5  # 探测 mm/s
variable_clear_z: 10       # 安全抬升高度
variable_laser_offset: 0   # Z 触发到激光平面的偏移
```

修改后 `RESTART` 或 `FIRMWARE_RESTART` 即可，无需重新校准（除非改了物理安装）。

---

## 贡献

欢迎通过 [Issue](https://github.com/zhangbo010/4axiz/issues) 或 Pull Request 参与改进。改动运动学、探针或校准宏时，请说明机型与配置，并参考 [docs/CALIBRATION.md](docs/CALIBRATION.md) 的流程验证。

---

## 许可证

MIT — 见 [LICENSE](LICENSE)。Copyright (c) 2026 zhangbo312。

---

## 作者

[zhangbo010](https://github.com/zhangbo010)

邮箱：[zhangbo312@gmail.com](mailto:zhangbo312@gmail.com)

---

## 贡献者

<a href="https://github.com/zhangbo010/4axiz/graphs/contributors">
  <img src="https://contrib.rocks/image?repo=zhangbo010/4axiz" alt="贡献者" />
</a>

---

## 安全致谢

暂无已公开的安全致谢对象。如发现安全问题，请发送邮件至 [zhangbo312@gmail.com](mailto:zhangbo312@gmail.com) 私下反馈，并避免公开披露完整利用细节。

---

<p align="center">
  <strong>4axiz</strong> · <a href="https://github.com/zhangbo010/4axiz">GitHub 仓库</a> · <a href="https://github.com/zhangbo010/4axiz/issues">问题反馈</a> · <a href="#4axiz">返回顶部</a>
</p>

---

## 星标历史

<a href="https://star-history.com/#zhangbo010/4axiz&Date">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=zhangbo010/4axiz&type=Date&theme=dark" />
    <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=zhangbo010/4axiz&type=Date" />
    <img alt="星标历史" src="https://api.star-history.com/svg?repos=zhangbo010/4axiz&type=Date" />
  </picture>
</a>
