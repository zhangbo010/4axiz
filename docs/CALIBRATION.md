# 校准流程

## 前置条件

1. 已完成机械安装，PB3 十字激光对准工作区
2. `_CAL_ZONE` 参数已按机器调整（默认 `center_x=11, center_y=3, radius=5`）
3. 已执行 `HOME_ALL` 或 `G28`，Z 轴已归零

---

## 推荐顺序

### 第一步：T0 基准（必须）

```
TEST_CAL_T0
```

流程：

1. `HOME_ALL` 归零
2. 移到十字区中心
3. Z 下探（`PROBE_Z_LASER`）→ 记录 `z_touch`
4. X/Y 双向 G38.2 探测 → 记录 `last_x`, `last_y`
5. 写入 `variables.cfg`：
   - `ref_x`, `ref_y`, `ref_z`, `ref_z_touch`

### 第二步：T1–T3（可逐个或一次）

单头（各自 HOME）：

```
TEST_CAL_T1
TEST_CAL_T2
TEST_CAL_T3
```

或全量（只 HOME 一次）：

```
TEST_CAL_ALL
```

每个 Tn 流程：

1. 切换到 Tn
2. **清零 offset**（`SET_GCODE_OFFSET X=0 Y=0 Z=0`）
3. 全量 Z+XY 探测（与 T0 相同）
4. 计算相对 T0 偏差并保存：
   - `tool_x_n = (tx - ref_x) + n × 66`
   - `tool_y_n = ty - ref_y`
   - `tool_z_n = z_touch - ref_z_touch`

---

## 验证

```
SHOW_TOOL_OFFSETS
```

换刀测试：

```
T0
G1 X10 Y10 F900
T1
G1 X10 Y10 F900    ; 应落在相同物理位置（±校正精度）
T0
```

---

## 常见问题

| 现象 | 原因 | 处理 |
|------|------|------|
| T1 XY 跑到错误 X | `_PROBE_BIDIR` 读了错误的 `toolhead.position` | 已修复：使用 `CENTER=` 参数 |
| T1 探测受旧 offset 影响 | 换头后仍带着 `tool_z_1` 等 | 校 Tn 前自动清零 offset |
| `G38.2 SPEED=7.5` 报错 | Klipper 不支持等号写法 | 使用 `G38.2 X20 SPEED7.5` |
| 宏名 `_PERSIST_T0_REF` 被截断 | Klipper 宏名 T0/T1 特殊处理 | 已改名为 `_SAVE_REF_VARS` |
| 换头时 Z 先下后上 | `MULTIZ_LIFT/LOWER` 四 Z 联动正常行为 | 非 bug |

---

## 参数调整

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
