# cartesian_multiz.py — 四独立 Z 轴 Cartesian 运动学（4axiz 项目）
#
# 适用：龙门悬臂 + 四固定刀头 + 四独立 Z 螺杆（共用 PB4 上限限位）
#
# 功能概要：
#   - G28 Z：四根 Z 轴依次硬件归零，每轴归零后抬升 CLEARANCE mm 让路
#   - MULTIZ_LIFT  / MULTIZ_LOWER：换刀时非活动 Z 抬到 IDLE_Z，目标 Z 降到工作高度
#   - MULTIZ_ACTIVATE：仅切换活动 Z 导轨，不移动
#   - QUERY_MULTIZ   / MULTIZ_PARK：诊断与停车
#
# printer.cfg 中设置：kinematics: cartesian_multiz
# 需要 stepper_z / stepper_z1 / stepper_z2 / stepper_z3 四个段
#
# 常量（可按机器修改）：
#   CLEARANCE=3   归零后让路高度 (mm)
#   IDLE_Z=97     非活动 Z 停车高度 (mm)
#   PARK_SPEED=30 换刀 Z 移动速度 (mm/s)
#   PREHOME_DROP=3 归零前各 Z 先下降释放共用限位 (mm)

import stepper
from . import cartesian
from extras import force_move

CLEARANCE = 3.0
IDLE_Z = 97.0
PARK_SPEED = 30.0
PREHOME_DROP = 3.0

class ZRailHelper:
    def __init__(self, zsec, printer, motion_queuing, z_index):
        self.printer = printer
        self.name = 'z%d' % z_index
        self.rail = stepper.LookupRail(zsec)
        self.motion_queuing = motion_queuing
        self.trapq = motion_queuing.allocate_trapq()
        self.trapq_append = motion_queuing.lookup_trapq_append()
        self.commanded_pos = 0.
        self.next_cmd_time = 0.
        hi = self.rail.get_homing_info()
        self.velocity = zsec.getfloat('velocity', hi.speed, above=0.)
        self.accel = zsec.getfloat('accel', 100., minval=0.)

    def _toolhead(self):
        return self.printer.lookup_object('toolhead')

    def sync_print_time(self):
        toolhead = self._toolhead()
        print_time = toolhead.get_last_move_time()
        if self.next_cmd_time > print_time:
            toolhead.dwell(self.next_cmd_time - print_time)
        else:
            self.next_cmd_time = print_time

    def set_position(self, pos):
        self._toolhead().flush_step_generation()
        self.commanded_pos = pos
        self.rail.set_position([0., 0., pos])

    def move_on_private_trapq(self, movepos, speed=None, accel=None):
        speed = speed or self.velocity
        accel = accel if accel is not None else self.accel
        self.sync_print_time()
        cp = self.commanded_pos
        dist = movepos - cp
        axis_r, accel_t, cruise_t, cruise_v = force_move.calc_move_time(
            dist, speed, accel)
        self.trapq_append(self.trapq, self.next_cmd_time,
                          accel_t, cruise_t, accel_t,
                          0., 0., cp, 0., 0., axis_r,
                          0., cruise_v, accel)
        self.next_cmd_time += accel_t + cruise_t + accel_t
        self.commanded_pos = movepos
        self.motion_queuing.note_mcu_movequeue_activity(self.next_cmd_time)
        self.sync_print_time()

class CartMultiZKinematics(cartesian.CartKinematics):
    def __init__(self, toolhead, config):
        self.printer = config.get_printer()
        self.toolhead = toolhead
        self.motion_queuing = self.printer.load_object(config, 'motion_queuing')
        self.rails = [stepper.LookupMultiRail(config.getsection('stepper_' + n))
                      for n in 'xy']
        self.z_helpers = {}
        self.z_active = 'z0'
        for i in range(4):
            zname = 'stepper_z' if i == 0 else 'stepper_z%d' % i
            if not config.has_section(zname):
                if i == 0:
                    raise config.error("cartesian_multiz requires stepper_z")
                break
            zsec = config.getsection(zname)
            helper = ZRailHelper(zsec, self.printer, self.motion_queuing, i)
            helper.rail.setup_itersolve('cartesian_stepper_alloc', b'z')
            self.z_helpers[helper.name] = helper
        self.rails.append(self.z_helpers['z0'].rail)
        for i, rail in enumerate(self.rails):
            rail.setup_itersolve(
                'cartesian_stepper_alloc', (b'x', b'y', b'z')[i])
        ranges = [r.get_range() for r in self.rails]
        self.axes_min = toolhead.Coord([r[0] for r in ranges])
        self.axes_max = toolhead.Coord([r[1] for r in ranges])
        self.dc_module = None
        max_velocity, max_accel = toolhead.get_max_velocity()
        self.max_z_velocity = config.getfloat(
            'max_z_velocity', max_velocity, above=0., maxval=max_velocity)
        self.max_z_accel = config.getfloat(
            'max_z_accel', max_accel, above=0., maxval=max_accel)
        self.limits = [(1.0, -1.0)] * 3
        self.park_work_z = None
        self._bind_trapqs()
        self.printer.register_event_handler('klippy:ready', self._handle_ready)
        self.printer.register_event_handler(
            'extruder:activate_extruder', self._handle_extruder_activate)
        gcode = self.printer.lookup_object('gcode')
        gcode.register_command('QUERY_MULTIZ', self.cmd_QUERY_MULTIZ,
                               desc='Report multi-Z positions')
        gcode.register_command('MULTIZ_PARK', self.cmd_MULTIZ_PARK,
                               desc=self.cmd_MULTIZ_PARK.__doc__)

        gcode.register_command('MULTIZ_LIFT', self.cmd_MULTIZ_LIFT,
                               desc=self.cmd_MULTIZ_LIFT.__doc__)
        gcode.register_command('MULTIZ_LOWER', self.cmd_MULTIZ_LOWER,
                               desc=self.cmd_MULTIZ_LOWER.__doc__)
        gcode.register_command('MULTIZ_ACTIVATE', self.cmd_MULTIZ_ACTIVATE,
                               desc='Bind tool Z rail without motion')

    def _handle_ready(self):
        self._bind_trapqs()
        reactor = self.printer.get_reactor()
        reactor.register_timer(self._delayed_bind,
                               reactor.monotonic() + 0.5)

    def _delayed_bind(self, eventtime):
        self._bind_trapqs()
        return self.printer.get_reactor().NEVER


    def _read_z_phys(self, zh):
        s = zh.rail.get_steppers()[0]
        return s.mcu_to_commanded_position(s.get_mcu_position())

    def _pick_sync_z(self, zh, th_z):
        mcu_z = self._read_z_phys(zh)
        saved = zh.commanded_pos
        if abs(mcu_z) > 0.01:
            return mcu_z
        if abs(saved) > 0.01:
            return saved
        return th_z

    def _sync_toolhead_z_to_active(self):
        """Align active Z stepper and toolhead to the same height."""
        toolhead = self.toolhead
        toolhead.flush_step_generation()
        zh = self.z_helpers[self.z_active]
        th_z = toolhead.get_position()[2]
        sync_z = self._pick_sync_z(zh, th_z)
        zh.set_position(sync_z)
        pos = toolhead.get_position()
        pos[2] = sync_z
        toolhead.set_position(pos)
        toolhead.flush_step_generation()
        zh.commanded_pos = sync_z
        return sync_z

    def _bind_trapqs(self):
        toolhead = self.toolhead
        toolhead.flush_step_generation()
        tq = toolhead.get_trapq()
        for rail in self.rails[:2]:
            for s in rail.get_steppers():
                s.set_trapq(tq)
        for zname, zh in self.z_helpers.items():
            if zname == self.z_active:
                for s in zh.rail.get_steppers():
                    s.set_trapq(tq)
            else:
                for s in zh.rail.get_steppers():
                    s.set_trapq(None)
        self.motion_queuing.check_step_generation_scan_windows()

    def _sync_z_from_stepper(self, zh, apply_set_position=True):
        toolhead = self.toolhead
        toolhead.flush_step_generation()
        s = zh.rail.get_steppers()[0]
        mcu_pos = s.mcu_to_commanded_position(s.get_mcu_position())
        zh.commanded_pos = mcu_pos
        if apply_set_position and zh.name == self.z_active:
            zh.set_position(mcu_pos)

    def _prehome_all_z_drop(self):
        """Drop every Z by 3mm before homing to release shared PB4."""
        for zname in sorted(self.z_helpers.keys()):
            zh = self.z_helpers[zname]
            self._sync_z_from_stepper(zh)
            hi = zh.rail.get_homing_info()
            position_min, position_max = zh.rail.get_range()
            if hi.positive_dir:
                target = max(position_min, zh.commanded_pos - PREHOME_DROP)
            else:
                target = min(position_max, zh.commanded_pos + PREHOME_DROP)
            if abs(target - zh.commanded_pos) > 0.01:
                self._move_z_private(zh, target, speed=hi.speed)

    def _move_z_private(self, zh, movepos, speed=None):
        self._move_z_only(zh, movepos, speed=speed)
        self._bind_trapqs()

    def _move_z_only(self, zh, movepos, speed=None):
        """Move one Z rail on private trapq without rebinding toolhead."""
        toolhead = self.toolhead
        toolhead.flush_step_generation()
        for s in zh.rail.get_steppers():
            s.set_trapq(zh.trapq)
        zh.move_on_private_trapq(movepos, speed=speed)
        toolhead.flush_step_generation()
        for s in zh.rail.get_steppers():
            s.set_trapq(None)
        zh.commanded_pos = movepos

    def _zmap_lookup(self, key):
        zmap = {'0': 'z0', '1': 'z1', '2': 'z2', '3': 'z3',
                'extruder': 'z0', 'extruder1': 'z1',
                'extruder2': 'z2', 'extruder3': 'z3'}
        return zmap.get(str(key), 'z0')

    def _require_z_homed(self):
        if 'z' not in self.toolhead.get_status(
                self.printer.get_reactor().monotonic()).get('homed_axes', ''):
            raise self.printer.command_error(
                "Must home Z first (G28 Z or HOME_ALL)")

    def _sync_all_z_from_steppers(self):
        for zh in self.z_helpers.values():
            self._sync_z_from_stepper(zh)

    def _detach_all_z_from_toolhead(self):
        """Hold Z steppers during X travel; gcode Z stays at work height."""
        self.toolhead.flush_step_generation()
        for zh in self.z_helpers.values():
            for s in zh.rail.get_steppers():
                s.set_trapq(None)
        self.motion_queuing.check_step_generation_scan_windows()

    def _lift_inactive_z(self, zname):
        """Physically park Z rails; keep gcode Z at saved work height."""
        toolhead = self.toolhead
        toolhead.flush_step_generation()
        self._require_z_homed()
        if self.park_work_z is None:
            self.park_work_z = toolhead.get_position()[2]
        active = self.z_active
        if active != zname:
            azh = self.z_helpers[active]
            self._sync_z_from_stepper(azh, apply_set_position=False)
            if azh.commanded_pos < IDLE_Z - 0.01:
                self._move_z_only(azh, IDLE_Z, speed=PARK_SPEED)
        for name, zh in self.z_helpers.items():
            if name == zname or name == active:
                continue
            self._sync_z_from_stepper(zh, apply_set_position=False)
            if abs(zh.commanded_pos - IDLE_Z) > 0.01:
                self._move_z_only(zh, IDLE_Z, speed=PARK_SPEED)
        self._detach_all_z_from_toolhead()

    def _lower_active_z(self, zname):
        """Move target Z on private trapq, then bind as active rail."""
        toolhead = self.toolhead
        toolhead.flush_step_generation()
        self._require_z_homed()
        work_z = self.park_work_z
        if work_z is None:
            work_z = toolhead.get_position()[2]
        self.park_work_z = None
        new_h = self.z_helpers[zname]
        s = new_h.rail.get_steppers()[0]
        z_phys = s.mcu_to_commanded_position(s.get_mcu_position())
        if abs(z_phys - work_z) > 0.01:
            self._move_z_only(new_h, work_z, speed=PARK_SPEED)
        self.z_active = zname
        self.rails[2] = new_h.rail
        self.rails[2].setup_itersolve('cartesian_stepper_alloc', b'z')
        self._bind_trapqs()
        self._sync_toolhead_z_to_active()
        new_h.commanded_pos = work_z

    def _bind_active_z_rail(self, zname):
        """Bind target Z rail only, no Z motion."""
        if zname == self.z_active:
            return
        self.toolhead.flush_step_generation()
        self.z_active = zname
        self.rails[2] = self.z_helpers[zname].rail
        self.rails[2].setup_itersolve('cartesian_stepper_alloc', b'z')
        self._bind_trapqs()

    def _activate_z(self, zname, park=True):
        if zname == self.z_active and not park:
            return
        if park:
            self._lift_inactive_z(zname)
            self._lower_active_z(zname)
        else:
            toolhead = self.toolhead
            toolhead.flush_step_generation()
            cur_z = toolhead.get_position()[2]
            self.z_active = zname
            self.rails[2] = self.z_helpers[zname].rail
            self.rails[2].setup_itersolve('cartesian_stepper_alloc', b'z')
            self._bind_trapqs()
            pos = toolhead.get_position()
            pos[2] = cur_z
            toolhead.set_position(pos)

    def _handle_extruder_activate(self):
        # Z rail switch handled by MULTIZ_LOWER / T macros
        pass
    def get_active_z_rail(self):
        return self.z_helpers[self.z_active].rail

    def get_steppers(self):
        all_steppers = []
        for rail in self.rails[:2]:
            all_steppers.extend(rail.get_steppers())
        for zh in self.z_helpers.values():
            all_steppers.extend(zh.rail.get_steppers())
        return all_steppers

    def home(self, homing_state):
        saved_active = self.z_active
        z_list = sorted(self.z_helpers.keys())
        for axis in homing_state.get_axes():
            if axis < 2:
                self.home_axis(homing_state, axis, self.rails[axis])
            elif axis == 2:
                self._prehome_all_z_drop()
                last_clear_z = None
                for zname in z_list:
                    zh = self.z_helpers[zname]
                    self._activate_z(zname, park=False)
                    self.home_axis(homing_state, 2, zh.rail)
                    hi = zh.rail.get_homing_info()
                    end_pos = hi.position_endstop
                    zh.commanded_pos = end_pos
                    zh.set_position(end_pos)
                    clear_pos = end_pos - CLEARANCE
                    self._move_z_private(zh, clear_pos, speed=hi.speed)
                    last_clear_z = clear_pos
                    pos = list(self.toolhead.get_position())
                    pos[2] = clear_pos
                    self.toolhead.set_position(pos, homing_axes="z")
                self.z_active = 'z0'
                self.rails[2] = self.z_helpers['z0'].rail
                self.rails[2].setup_itersolve('cartesian_stepper_alloc', b'z')
                self._bind_trapqs()
                if last_clear_z is not None:
                    active_zh = self.z_helpers['z0']
                    active_zh.commanded_pos = last_clear_z
                    active_zh.set_position(last_clear_z)
                    pos = list(self.toolhead.get_position())
                    pos[2] = last_clear_z
                    self.toolhead.set_position(pos, homing_axes="z")
        self._bind_trapqs()

    def get_status(self, eventtime):
        axes = [a for a, (l, h) in zip('xyz', self.limits) if l <= h]
        return {
            'homed_axes': ''.join(axes),
            'axis_minimum': self.axes_min,
            'axis_maximum': self.axes_max,
        }

    def cmd_MULTIZ_LIFT(self, gcmd):
        t = gcmd.get('TOOL', None)
        if t is not None:
            zname = self._zmap_lookup(t)
        else:
            zname = self._zmap_lookup(self.toolhead.get_extruder().get_name())
        if zname in self.z_helpers:
            self._lift_inactive_z(zname)
            gcmd.respond_info("MULTIZ_LIFT target=%s active=%s work_z=%.3f gcodeZ=%.3f"
                              % (zname, self.z_active, self.park_work_z or 0.,
                                 self.toolhead.get_position()[2]))


    def cmd_MULTIZ_ACTIVATE(self, gcmd):
        t = gcmd.get('TOOL', 0)
        zname = self._zmap_lookup(t)
        if zname not in self.z_helpers:
            raise gcmd.error("Unknown tool Z %s" % (t,))
        self.park_work_z = None
        toolhead = self.toolhead
        toolhead.flush_step_generation()
        th_z = toolhead.get_position()[2]
        self.z_active = zname
        self.rails[2] = self.z_helpers[zname].rail
        self.rails[2].setup_itersolve('cartesian_stepper_alloc', b'z')
        self._bind_trapqs()
        sync_z = self._sync_toolhead_z_to_active()
        gcmd.respond_info("MULTIZ_ACTIVATE tool=%s z=%s sync_z=%.3f th_was=%.3f"
                          % (t, zname, sync_z, th_z))

    def cmd_MULTIZ_LOWER(self, gcmd):
        t = gcmd.get('TOOL', None)
        if t is not None:
            zname = self._zmap_lookup(t)
        else:
            zname = self._zmap_lookup(self.toolhead.get_extruder().get_name())
        if zname in self.z_helpers:
            work_z = self.park_work_z
            if work_z is None:
                work_z = self.toolhead.get_position()[2]
            zh = self.z_helpers[zname]
            s = zh.rail.get_steppers()[0]
            z_phys = s.mcu_to_commanded_position(s.get_mcu_position())
            gcmd.respond_info("MULTIZ_LOWER target=%s work_z=%.3f gcodeZ=%.3f z_phys=%.3f"
                              % (zname, work_z, self.toolhead.get_position()[2], z_phys))
            self._lower_active_z(zname)
            gcmd.respond_info("MULTIZ_LOWER done gcodeZ=%.3f"
                              % (self.toolhead.get_position()[2]))


    def cmd_QUERY_MULTIZ(self, gcmd):
        toolhead = self.toolhead
        lines = ["active=%s th_z=%.3f work_z=%s" % (
            self.z_active, toolhead.get_position()[2], self.park_work_z)]
        for name, zh in sorted(self.z_helpers.items()):
            s = zh.rail.get_steppers()[0]
            mcu_z = s.mcu_to_commanded_position(s.get_mcu_position())
            lines.append("%s cmd=%.3f mcu=%.3f" % (
                name, zh.commanded_pos, mcu_z))
        gcmd.respond_info(" ".join(lines))

    def cmd_MULTIZ_PARK(self, gcmd):
        t = gcmd.get('TOOL', None)
        if t is not None:
            zname = self._zmap_lookup(t)
        else:
            zname = self._zmap_lookup(self.toolhead.get_extruder().get_name())
        if zname in self.z_helpers:
            self._activate_z(zname, park=True)


def load_kinematics(toolhead, config):
    return CartMultiZKinematics(toolhead, config)