# laser_probe.py — PB3 十字激光测头扩展（4axiz 项目）
#
# 硬件：mcu_d5:PB3，X/Y 激光并接形成十字对射；PB4 仅用于 Z 硬件归零
#
# 注册命令：
#   G38.2          — XY 方向探测（SPEED 单位 mm/s，写法 SPEED7.5 无等号）
#   PROBE_Z_LASER  — Z 向下探测直到 PB3 触发
#   LASER_MOVE_Z   — 直接移动 Z（绕过 G1 hook）
#   PROBE_ENSURE_OPEN — 抬 Z 直到 PB3 断开
#   PROBE_XY_CLEAR — 侧移 X/Y 直到 PB3 断开（保持 Z 不变）
#
# 配置：在 laser_calibrate.cfg 中添加 [laser_probe] 段；
#       printer.cfg 中配置 [probe] pin: ^mcu_d5:PB3

from . import homing

class LaserProbe:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.gcode = self.printer.lookup_object('gcode')
        self.last_z = 0.
        gcode = self.gcode
        gcode.register_command('G38.2', self.cmd_G38_2,
                               desc='Probe toward workpiece (PB3)')
        gcode.register_command('PROBE_Z_LASER', self.cmd_PROBE_Z_LASER,
                               desc='Fast Z probe until PB3 triggers')
        gcode.register_command('PROBE_Z_ACTIVE', self.cmd_PROBE_Z_LASER,
                               desc='Alias of PROBE_Z_LASER (PB3)')
        gcode.register_command('LASER_MOVE_Z', self.cmd_LASER_MOVE_Z,
                               desc='Move Z directly (bypass G1 hook)')
        gcode.register_command('PROBE_ENSURE_OPEN', self.cmd_PROBE_ENSURE_OPEN,
                               desc='Lift Z until PB3 open')
        gcode.register_command('PROBE_XY_CLEAR', self.cmd_PROBE_XY_CLEAR,
                               desc='Move X/Y aside until PB3 open, keep Z')
        gcode.register_command('LASER_FIND_Z', self.cmd_LASER_FIND_Z,
                               desc='Scan Z for PB3 trigger')
        gcode.register_command('LASER_FIND_XY', self.cmd_LASER_FIND_XY,
                               desc='Scan X/Y for PB3 trigger')
        self.printer.register_event_handler('klippy:mcu_identify',
                                            self._register_xy_steppers)

    def get_status(self, eventtime):
        return {'last_z': self.last_z}

    def _save_probe_z(self, hit_z):
        self.last_z = hit_z
        self.gcode.run_script_from_command(
            'SET_GCODE_VARIABLE MACRO=_PROBE_Z VARIABLE=z_result VALUE=%.6f'
            % (hit_z,))

    def _register_xy_steppers(self):
        probe = self.printer.lookup_object('probe')
        mcu_probe = probe.mcu_probe
        kin = self.printer.lookup_object('toolhead').get_kinematics()
        for stepper in kin.get_steppers():
            if stepper.is_active_axis('x') or stepper.is_active_axis('y'):
                mcu_probe.add_stepper(stepper)

    def _query_probe(self):
        probe = self.printer.lookup_object('probe')
        toolhead = self.printer.lookup_object('toolhead')
        return probe.mcu_probe.query_endstop(toolhead.get_last_move_time())

    def _get_stepper_by_name(self, name):
        kin = self.printer.lookup_object('toolhead').get_kinematics()
        for stepper in kin.get_steppers():
            if stepper.get_name() == name:
                return stepper
        return None

    def _stepper_should_move(self, stepper, curpos, target, kin):
        eps = 0.001
        if stepper.is_active_axis('x'):
            return abs(target[0] - curpos[0]) > eps
        if stepper.is_active_axis('y'):
            return abs(target[1] - curpos[1]) > eps
        if stepper.is_active_axis('z'):
            if abs(target[2] - curpos[2]) < eps:
                return False
            if hasattr(kin, 'get_active_z_rail'):
                return stepper in kin.get_active_z_rail().get_steppers()
            return True
        return False

    def _check_probe_movement(self, hmove, curpos, target):
        kin = self.printer.lookup_object('toolhead').get_kinematics()
        for sp in hmove.stepper_positions:
            stepper = self._get_stepper_by_name(sp.stepper_name)
            if stepper is None:
                continue
            if not self._stepper_should_move(stepper, curpos, target, kin):
                continue
            if sp.start_pos == sp.trig_pos:
                return sp.endstop_name
        return None

    def _laser_probing_move(self, gcmd, target, speed):
        toolhead = self.printer.lookup_object('toolhead')
        gcode_move = self.printer.lookup_object('gcode_move')
        probe = self.printer.lookup_object('probe')
        mcu_probe = probe.mcu_probe
        curpos = list(toolhead.get_position())
        endstops = [(mcu_probe, 'probe')]
        hmove = homing.HomingMove(self.printer, endstops)
        mcu_probe.multi_probe_begin()
        try:
            epos = hmove.homing_move(target, speed, probe_pos=True)
        except self.printer.command_error as e:
            if self.printer.is_shutdown():
                raise
            raise gcmd.error(str(e))
        finally:
            mcu_probe.multi_probe_end()
        bad = self._check_probe_movement(hmove, curpos, target)
        if bad is not None:
            raise gcmd.error('Probe triggered prior to movement')
        gcode_move.reset_last_position()
        return epos

    def _sync_active_z(self, kin, z):
        if hasattr(kin, 'z_helpers') and hasattr(kin, 'z_active'):
            zh = kin.z_helpers.get(kin.z_active)
            if zh is not None:
                zh.commanded_pos = z

    def cmd_LASER_MOVE_Z(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        gcode_move = self.printer.lookup_object('gcode_move')
        kin = toolhead.get_kinematics()
        z = gcmd.get_float('Z')
        speed = gcmd.get_float('SPEED', 15., above=0.)
        pos = list(toolhead.get_position())
        pos[2] = z
        toolhead.manual_move(pos, speed)
        toolhead.wait_moves()
        self._sync_active_z(kin, z)
        gcode_move.reset_last_position()
        gcmd.respond_info('LASER_MOVE_Z -> Z=%.3f' % (z,))

    def _parse_move(self, gcmd, gcode_move, toolhead):
        params = gcmd.get_command_parameters()
        curpos = list(toolhead.get_position())
        target = list(curpos)
        has_move = False
        for axis, idx in gcode_move.axis_map.items():
            if axis not in params or idx >= 3:
                continue
            v = float(params[axis])
            if gcode_move.absolute_coord:
                target[idx] = v + gcode_move.base_position[idx]
            else:
                target[idx] = curpos[idx] + v
            has_move = True
        if not has_move:
            raise gcmd.error('G38.2 requires axis move')
        if 'SPEED' in params:
            speed = gcmd.get_float('SPEED', above=0.)
        else:
            f = gcmd.get_float('F', 300., above=0.) * gcode_move.speed_factor
            speed = f / 60.
        return target, speed, curpos

    def cmd_PROBE_ENSURE_OPEN(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        gcode_move = self.printer.lookup_object('gcode_move')
        z_max = gcmd.get_float('Z_MAX', 100., above=0.)
        step = gcmd.get_float('STEP', 1., above=0.)
        speed = gcmd.get_float('SPEED', 15., above=0.)
        pos = list(toolhead.get_position())
        if self._query_probe():
            gcmd.respond_info('PROBE_ENSURE_OPEN: lifting from Z=%.3f' % (pos[2],))
            while pos[2] < z_max - 0.001 and self._query_probe():
                pos[2] = min(pos[2] + step, z_max)
                toolhead.manual_move(pos, speed)
                toolhead.wait_moves()
            if self._query_probe():
                raise gcmd.error('PB3 still triggered above Z=%.3f' % (pos[2],))
        gcode_move.reset_last_position()
        gcmd.respond_info('PROBE_ENSURE_OPEN: open at Z=%.3f' % (pos[2],))

    def cmd_PROBE_XY_CLEAR(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        gcode_move = self.printer.lookup_object('gcode_move')
        axis = gcmd.get('AXIS').upper()
        if axis not in ('X', 'Y'):
            raise gcmd.error('AXIS must be X or Y')
        axis_idx = ord(axis) - ord('X')
        direction = gcmd.get_float('DIR', 0.)
        if abs(direction) < 0.001:
            raise gcmd.error('DIR must be non-zero')
        step = gcmd.get_float('STEP', 1., above=0.)
        max_dist = gcmd.get_float('MAX', 8., above=0.)
        speed = gcmd.get_float('SPEED', 10., above=0.)
        pos = list(toolhead.get_position())
        if not self._query_probe():
            return
        gcmd.respond_info('PROBE_XY_CLEAR %s from %.3f dir=%.0f'
                          % (axis, pos[axis_idx], direction))
        moved = 0.
        while self._query_probe() and moved < max_dist - 0.001:
            pos[axis_idx] += step * (1. if direction > 0 else -1.)
            moved += step
            toolhead.manual_move(pos, speed)
            toolhead.wait_moves()
        if self._query_probe():
            raise gcmd.error('PB3 still triggered after XY clear on %s' % (axis,))
        gcode_move.reset_last_position()
        gcmd.respond_info('PROBE_XY_CLEAR: open at %s=%.3f Z=%.3f'
                          % (axis, pos[axis_idx], pos[2]))

    def cmd_G38_2(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        gcode_move = self.printer.lookup_object('gcode_move')
        if self._query_probe():
            raise gcmd.error('PB3 triggered before G38.2; run PROBE_XY_CLEAR')
        target, speed, curpos = self._parse_move(gcmd, gcode_move, toolhead)
        gcmd.respond_info('G38.2 probe speed=%.2f mm/s' % (speed,))
        try:
            epos = self._laser_probing_move(gcmd, target, speed)
        except self.printer.command_error:
            gcmd.respond_info(
                'G38.2 miss: (%.3f,%.3f,%.3f)->(%.3f,%.3f,%.3f) probe=%s'
                % (curpos[0], curpos[1], curpos[2], target[0], target[1],
                   target[2], ['open', 'TRIGGERED'][self._query_probe()]))
            raise
        gcmd.respond_info('G38.2 hit X:%.3f Y:%.3f Z:%.3f' % tuple(epos[:3]))

    def cmd_PROBE_Z_LASER(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        probe = self.printer.lookup_object('probe')
        kin = toolhead.get_kinematics()
        if hasattr(kin, 'get_active_z_rail'):
            pos_min, _ = kin.get_active_z_rail().get_range()
        else:
            pos_min = -20.
        speed = gcmd.get_float('SPEED',
                               probe.get_probe_params(gcmd)['probe_speed'],
                               above=0.)
        cur = list(toolhead.get_position())
        target = list(cur)
        target[2] = pos_min
        if self._query_probe():
            raise gcmd.error('PB3 already triggered before Z probe')
        gcmd.respond_info('PROBE_Z(PB3): %.3f -> %.3f speed=%.2f mm/s'
                          % (cur[2], pos_min, speed))
        epos = self._laser_probing_move(gcmd, target, speed)
        hit_z = epos[2]
        self._save_probe_z(hit_z)
        self._sync_active_z(kin, hit_z)
        toolhead.set_position(epos)
        gcode_move = self.printer.lookup_object('gcode_move')
        gcode_move.reset_last_position()
        gcmd.respond_info('PROBE_Z hit Z=%.3f' % (hit_z,))

    def cmd_LASER_FIND_Z(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        gcode_move = self.printer.lookup_object('gcode_move')
        z_start = gcmd.get_float('Z_START', 70.)
        z_end = gcmd.get_float('Z_END', 30.)
        z_step = gcmd.get_float('Z_STEP', 1.)
        speed = gcmd.get_float('SPEED', 5.) / 60.
        pos = list(toolhead.get_position())
        hits = []
        z = z_start
        while z >= z_end - 0.001:
            pos[2] = z
            toolhead.manual_move(pos, speed)
            toolhead.wait_moves()
            if self._query_probe():
                hits.append(z)
                gcmd.respond_info('  PB3 trigger Z=%.3f' % (z,))
            z -= z_step
        gcmd.respond_info('Best Z=%.3f' % hits[0] if hits else 'No PB3 trigger')
        gcode_move.reset_last_position()

    def cmd_LASER_FIND_XY(self, gcmd):
        toolhead = self.printer.lookup_object('toolhead')
        gcode_move = self.printer.lookup_object('gcode_move')
        axis = gcmd.get('AXIS', 'X').upper()
        if axis not in ('X', 'Y'):
            raise gcmd.error('AXIS must be X or Y')
        idx = ord(axis) - ord('X')
        span = gcmd.get_float('SPAN', 20.)
        step = gcmd.get_float('STEP', 1.)
        speed = gcmd.get_float('SPEED', 3.) / 60.
        pos = list(toolhead.get_position())
        center = pos[idx]
        hits = []
        off = -span
        while off <= span + 0.001:
            pos[idx] = center + off
            toolhead.manual_move(pos, speed)
            toolhead.wait_moves()
            if self._query_probe():
                hits.append(pos[idx])
                gcmd.respond_info('  PB3 trigger %s=%.3f' % (axis, pos[idx]))
            off += step
        if not hits:
            gcmd.respond_info('No PB3 trigger on %s' % (axis,))
        gcode_move.reset_last_position()

def load_config(config):
    return LaserProbe(config)
