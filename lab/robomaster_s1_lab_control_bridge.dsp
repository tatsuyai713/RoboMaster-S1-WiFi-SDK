<dji><attribute><creation_date>2019/03/27</creation_date><sign>aac5e619cd893cde</sign><modify_time>7/18/2026 3:28:31 PM</modify_time><guid>00e1375a496c4f938ae2736ec06dfb96</guid><creator>Anonymous</creator><firmware_version_dependency>00.00.0000</firmware_version_dependency><title>Twister-Py</title><code_type>python</code_type><app_min_version></app_min_version><app_max_version></app_max_version></attribute><audio-list /><code><python_code><![CDATA[COMMAND_PORT = 40923
TELEMETRY_PORT = 40924
CONTROL_PERIOD_SEC = 0.02
TELEMETRY_PERIOD_SEC = 0.02
COMMAND_HOLD_SEC = 0.1
COMMAND_DECAY_SEC = 0.3 - COMMAND_HOLD_SEC
COMMAND_TIMEOUT_SEC = 0.3
COMMAND_DECAY_PER_TICK = 0.92
COMMAND_ZERO_EPSILON = 0.02
COMMAND_ANGULAR_ZERO_EPSILON = 0.08
MAX_CHASSIS_SPEED = 1.0
MAX_CHASSIS_YAW_SPEED = 120.0
MAX_GIMBAL_SPEED = 120.0
MAX_PENDING_EVENTS = 32
LED_GUN_OFF_TIME = 0.0


def root_me(module):
    builtins = rm_define.__dict__["__builtins__"]
    real_import = builtins["__import__"] if isinstance(builtins, dict) else builtins.__import__
    return real_import(module, globals(), locals(), [], 0)


def mark_failure(time_module=None):
    print("lab bridge failed")


def stop_motion():
    try:
        chassis_ctrl.move_with_speed(0, 0, 0)
    except Exception:
        pass
    try:
        gimbal_ctrl.rotate_with_speed(0, 0)
    except Exception:
        pass


def clamp(value, minimum, maximum):
    try:
        value = float(value)
    except Exception:
        value = 0.0
    if value < minimum:
        return minimum
    if value > maximum:
        return maximum
    return value


def number(command, name, default=0.0):
    try:
        return float(command.get(name, default))
    except Exception:
        return default


def safe_call(fn, *args):
    try:
        fn(*args)
        return True
    except Exception:
        return False


def controller_call(controller_name, method_name, *args):
    try:
        controller = globals().get(controller_name)
        if controller is None:
            return False
        return safe_call(getattr(controller, method_name), *args)
    except Exception:
        return False


def rm_value(name, default=None):
    try:
        return getattr(rm_define, str(name))
    except Exception:
        return default


def direction_value(name):
    values = {
        "forward": "chassis_forward",
        "backward": "chassis_backward",
        "left": "chassis_left",
        "right": "chassis_right",
        "clockwise": "chassis_clockwise",
        "anticlockwise": "chassis_anticlockwise",
        "counter_clockwise": "chassis_anticlockwise",
        "yaw_left": "gimbal_left",
        "yaw_right": "gimbal_right",
        "pitch_up": "gimbal_up",
        "pitch_down": "gimbal_down",
        "left_right": "gimbal_left",
        "up_down": "gimbal_up",
    }
    key = str(name).lower()
    return rm_value(values.get(key, key), name)


def led_comp_value(comp):
    values = {
        "all": "armor_all",
        "bottom": "armor_bottom_all",
        "bottom_all": "armor_bottom_all",
        "top": "armor_top_all",
        "top_all": "armor_top_all",
        "gimbal": "armor_top_all",
        "front": "armor_front",
        "back": "armor_back",
        "left": "armor_left",
        "right": "armor_right",
    }
    key = str(comp).lower()
    return rm_value(values.get(key, key), rm_define.armor_all)


def led_effect_value(effect):
    values = {
        "on": "effect_always_on",
        "always_on": "effect_always_on",
        "off": "effect_always_off",
        "always_off": "effect_always_off",
        "flash": "effect_flash",
        "breath": "effect_breath",
        "breathing": "effect_breath",
        "marquee": "effect_marquee",
    }
    key = str(effect).lower()
    return rm_value(values.get(key, key), rm_define.effect_always_on)


def value_text(fn, arg):
    try:
        return str(float(fn(arg)))
    except Exception:
        return "null"


def default_motion_command():
    return {"stop": True, "x": 0.0, "y": 0.0, "z": 0.0, "gimbal_pitch": 0.0, "gimbal_yaw": 0.0}


def default_chassis_command():
    return {"x": 0.0, "y": 0.0, "z": 0.0}


def default_gimbal_command():
    return {"gimbal_pitch": 0.0, "gimbal_yaw": 0.0}


def has_motion_fields(command):
    for key in ("x", "vx", "y", "vy", "z", "chassis_yaw_rate", "gimbal_pitch", "gimbal_pitch_rate", "gimbal_yaw", "gimbal_yaw_rate"):
        if key in command:
            return True
    return False


def has_chassis_motion_fields(command):
    for key in ("x", "vx", "y", "vy", "z", "chassis_yaw_rate"):
        if key in command:
            return True
    return False


def has_gimbal_motion_fields(command):
    for key in ("gimbal_pitch", "gimbal_pitch_rate", "gimbal_yaw", "gimbal_yaw_rate"):
        if key in command:
            return True
    return False


def merge_command(current, incoming):
    if incoming.get("stop", False):
        return default_motion_command()
    merged = current.copy()
    if "mode" in incoming:
        merged["mode"] = incoming.get("mode")
    if has_motion_fields(incoming):
        merged["stop"] = False
    if has_chassis_motion_fields(incoming):
        if "x" in incoming or "vx" in incoming:
            merged["x"] = number(incoming, "x", number(incoming, "vx", 0.0))
        if "y" in incoming or "vy" in incoming:
            merged["y"] = number(incoming, "y", number(incoming, "vy", 0.0))
        if "z" in incoming or "chassis_yaw_rate" in incoming:
            merged["z"] = number(incoming, "z", number(incoming, "chassis_yaw_rate", 0.0))
    if has_gimbal_motion_fields(incoming):
        if "gimbal_pitch" in incoming or "gimbal_pitch_rate" in incoming:
            merged["gimbal_pitch"] = number(incoming, "gimbal_pitch", number(incoming, "gimbal_pitch_rate", 0.0))
        if "gimbal_yaw" in incoming or "gimbal_yaw_rate" in incoming:
            merged["gimbal_yaw"] = number(incoming, "gimbal_yaw", number(incoming, "gimbal_yaw_rate", 0.0))
    for key in ("fire", "gun_type", "fire_type", "led", "comp", "r", "g", "b", "effect", "freq"):
        if key in incoming:
            merged[key] = incoming[key]
    return merged


def command_updates_motion_state(command):
    return command.get("stop", False) or has_motion_fields(command)


def pending_event_command(command):
    event_command = command.copy()
    for key in (
        "x",
        "vx",
        "y",
        "vy",
        "z",
        "chassis_yaw_rate",
        "gimbal_pitch",
        "gimbal_pitch_rate",
        "gimbal_yaw",
        "gimbal_yaw_rate",
        "command_seq",
        "session_id",
    ):
        event_command.pop(key, None)
    if (
        event_command.get("stop", False)
        or event_command.get("fire", False)
        or event_command.get("led", False)
        or "mode" in event_command
        or ("module" in event_command and "method" in event_command)
    ):
        return event_command
    return None


def text_number(text, name, default=0.0):
    marker = '"' + name + '":'
    start = text.find(marker)
    if start < 0:
        return default
    start = start + len(marker)
    end = text.find(",", start)
    close = text.find("}", start)
    if end < 0 or (close >= 0 and close < end):
        end = close
    if end < 0:
        return default
    try:
        return float(text[start:end])
    except Exception:
        return default


def parse_incoming(data, json_module):
    text = data.decode("utf-8")
    if (
        '"module":' in text
        or '"fire":' in text
        or '"led":' in text
        or '"mode":' in text
        or '"stop":' in text
    ):
        return json_module.loads(text)
    incoming = {}
    for key in ("x", "y", "z", "gimbal_pitch", "gimbal_yaw"):
        marker = '"' + key + '":'
        if marker in text:
            incoming[key] = text_number(text, key, 0.0)
    incoming["command_seq"] = int(text_number(text, "command_seq", 0))
    incoming["session_id"] = int(text_number(text, "session_id", 0))
    return incoming


def set_robot_mode(command):
    mode = str(command.get("mode", "")).lower()
    if mode in ("free", "robot_mode_free"):
        safe_call(robot_ctrl.set_mode, rm_define.robot_mode_free)
    elif mode in ("gimbal_follow", "follow", "robot_mode_gimbal_follow"):
        safe_call(robot_ctrl.set_mode, rm_define.robot_mode_gimbal_follow)
    elif mode in ("chassis_follow", "chassis_lead", "robot_mode_chassis_follow"):
        safe_call(robot_ctrl.set_mode, rm_define.robot_mode_chassis_follow)


def decay_value(value, scale, epsilon=COMMAND_ZERO_EPSILON):
    value = clamp(value, -1.0, 1.0) * clamp(scale, 0.0, 1.0)
    if value > -epsilon and value < epsilon:
        return 0.0
    return value


def decay_scale(elapsed):
    if elapsed <= COMMAND_HOLD_SEC:
        return 1.0
    if elapsed >= COMMAND_TIMEOUT_SEC:
        return 0.0
    return 1.0 - ((elapsed - COMMAND_HOLD_SEC) / COMMAND_DECAY_SEC)


def decay_chassis_command(command, scale):
    command["x"] = decay_value(number(command, "x", number(command, "vx", 0.0)), scale)
    command["y"] = decay_value(number(command, "y", number(command, "vy", 0.0)), scale)
    command["z"] = decay_value(number(command, "z", number(command, "chassis_yaw_rate", 0.0)), scale, COMMAND_ANGULAR_ZERO_EPSILON)
    command["stop"] = False
    command["fire"] = False
    command["led"] = False
    return command


def decay_gimbal_command(command, scale):
    command["gimbal_pitch"] = decay_value(number(command, "gimbal_pitch", number(command, "gimbal_pitch_rate", 0.0)), scale, COMMAND_ANGULAR_ZERO_EPSILON)
    command["gimbal_yaw"] = decay_value(number(command, "gimbal_yaw", number(command, "gimbal_yaw_rate", 0.0)), scale, COMMAND_ANGULAR_ZERO_EPSILON)
    command["stop"] = False
    command["fire"] = False
    command["led"] = False
    return command


def chassis_command_is_zero(command):
    return (
        number(command, "x", number(command, "vx", 0.0)) == 0.0
        and number(command, "y", number(command, "vy", 0.0)) == 0.0
        and number(command, "z", number(command, "chassis_yaw_rate", 0.0)) == 0.0
    )


def gimbal_command_is_zero(command):
    return (
        number(command, "gimbal_pitch", number(command, "gimbal_pitch_rate", 0.0)) == 0.0
        and number(command, "gimbal_yaw", number(command, "gimbal_yaw_rate", 0.0)) == 0.0
    )


def chassis_commands_equal(left, right):
    return (
        number(left, "x", 0.0) == number(right, "x", 0.0)
        and number(left, "y", 0.0) == number(right, "y", 0.0)
        and number(left, "z", 0.0) == number(right, "z", 0.0)
    )


def gimbal_commands_equal(left, right):
    return (
        number(left, "gimbal_pitch", 0.0) == number(right, "gimbal_pitch", 0.0)
        and number(left, "gimbal_yaw", 0.0) == number(right, "gimbal_yaw", 0.0)
    )


def apply_led(command):
    if not command.get("led", False):
        return
    r = int(clamp(command.get("r", 255), 0, 255))
    g = int(clamp(command.get("g", 255), 0, 255))
    b = int(clamp(command.get("b", 255), 0, 255))
    effect = str(command.get("effect", "on")).lower()
    target = str(command.get("comp", "all")).lower()
    if effect == "off":
        safe_call(led_ctrl.turn_off, led_comp_value(target))
    else:
        if target in ("all", "bottom", "bottom_all"):
            safe_call(led_ctrl.set_bottom_led, rm_define.armor_bottom_all, r, g, b, led_effect_value(effect))
        if target in ("all", "top", "top_all", "gimbal"):
            safe_call(led_ctrl.set_top_led, rm_define.armor_top_all, r, g, b, led_effect_value(effect))
    command["led"] = False


def generic_params(command):
    params = command.get("params", {})
    if not isinstance(params, dict):
        params = {}
    merged = {}
    for key, value in command.items():
        if key not in ("module", "method", "params", "command_seq", "session_id"):
            merged[key] = value
    merged.update(params)
    return merged


def apply_generic_call(command):
    module = str(command.get("module", "")).lower()
    method = str(command.get("method", "")).lower()
    params = generic_params(command)

    if module == "chassis":
        if method == "set_wheel_speed":
            return safe_call(
                chassis_ctrl.set_wheel_speed,
                int(number(params, "w1", 0)),
                int(number(params, "w2", 0)),
                int(number(params, "w3", 0)),
                int(number(params, "w4", 0)),
            )
        if method == "set_trans_speed":
            return safe_call(chassis_ctrl.set_trans_speed, number(params, "speed", 0))
        if method == "set_rotate_speed":
            return safe_call(chassis_ctrl.set_rotate_speed, number(params, "speed", 0))
        if method == "set_follow_gimbal_offset":
            return safe_call(chassis_ctrl.set_follow_gimbal_offset, number(params, "offset", 0))
        if method == "move_with_time":
            return safe_call(chassis_ctrl.move_with_time, direction_value(params.get("direction", "forward")), number(params, "time", 0))
        if method == "move_with_distance":
            return safe_call(chassis_ctrl.move_with_distance, direction_value(params.get("direction", "forward")), number(params, "distance", 0))
        if method == "move_degree_with_speed":
            return safe_call(
                chassis_ctrl.move_degree_with_speed,
                direction_value(params.get("direction", "forward")),
                number(params, "degree", 0),
                number(params, "speed", 0),
            )
        if method == "rotate":
            return safe_call(chassis_ctrl.rotate, direction_value(params.get("direction", "clockwise")))
        if method == "rotate_with_time":
            return safe_call(chassis_ctrl.rotate_with_time, direction_value(params.get("direction", "clockwise")), number(params, "time", 0))
        if method == "rotate_with_degree":
            return safe_call(chassis_ctrl.rotate_with_degree, direction_value(params.get("direction", "clockwise")), number(params, "degree", 0))
        if method == "rotate_with_speed":
            return safe_call(chassis_ctrl.rotate_with_speed, direction_value(params.get("direction", "clockwise")), number(params, "speed", 0))
        if method == "stop":
            return safe_call(chassis_ctrl.move_with_speed, 0, 0, 0)

    if module == "gimbal":
        if method == "set_rotate_speed":
            return safe_call(gimbal_ctrl.set_rotate_speed, number(params, "speed", 0))
        if method == "set_follow_chassis_offset":
            return safe_call(gimbal_ctrl.set_follow_chassis_offset, number(params, "offset", 0))
        if method == "recenter":
            return safe_call(gimbal_ctrl.recenter)
        if method == "stop":
            return safe_call(gimbal_ctrl.rotate_with_speed, 0, 0)
        if method == "suspend":
            return safe_call(gimbal_ctrl.suspend)
        if method == "resume":
            return safe_call(gimbal_ctrl.resume)
        if method == "rotate":
            return safe_call(gimbal_ctrl.rotate, direction_value(params.get("direction", "yaw_left")))
        if method == "rotate_with_degree":
            return safe_call(gimbal_ctrl.rotate_with_degree, direction_value(params.get("direction", "yaw_left")), number(params, "degree", 0))
        if method == "yaw_ctrl":
            return safe_call(gimbal_ctrl.yaw_ctrl, number(params, "yaw", 0))
        if method == "pitch_ctrl":
            return safe_call(gimbal_ctrl.pitch_ctrl, number(params, "pitch", 0))
        if method == "angle_ctrl":
            return safe_call(gimbal_ctrl.angle_ctrl, number(params, "yaw", 0), number(params, "pitch", 0))

    if module == "led":
        comp = led_comp_value(params.get("comp", "all"))
        effect = led_effect_value(params.get("effect", "on"))
        if method == "turn_off":
            return safe_call(led_ctrl.turn_off, comp)
        if method == "set_flash":
            return safe_call(led_ctrl.set_flash, comp, int(number(params, "freq", 1)))
        if method == "set_single_led":
            return safe_call(led_ctrl.set_single_led, comp, params.get("led_list", []), effect)

    if module == "armor" and method == "set_hit_sensitivity":
        return controller_call("armor_ctrl", "set_hit_sensitivity", int(number(params, "sensitivity", 5)))

    if module == "sensor":
        if method == "enable_measure":
            return controller_call("ir_distance_sensor_ctrl", "enable_measure")
        if method == "disable_measure":
            return controller_call("ir_distance_sensor_ctrl", "disable_measure")

    if module == "vision":
        if method == "enable_detection":
            return controller_call("vision_ctrl", "enable_detection", params.get("name", params.get("type", "marker")))
        if method == "disable_detection":
            return controller_call("vision_ctrl", "disable_detection", params.get("name", params.get("type", "marker")))
        if method == "set_marker_detection_distance":
            return controller_call("vision_ctrl", "set_marker_detection_distance", number(params, "distance", 0))
        if method == "marker_detection_color_set":
            return controller_call("vision_ctrl", "marker_detection_color_set", params.get("color", "blue"))
        if method == "line_follow_color_set":
            return controller_call("vision_ctrl", "line_follow_color_set", params.get("color", "blue"))
        if method == "detect_marker_and_aim":
            return controller_call("vision_ctrl", "detect_marker_and_aim", params.get("color", "blue"))

    if module == "media":
        if method == "play_sound":
            return controller_call("media_ctrl", "play_sound", params.get("sound_id", params.get("sound", 0)))
        if method == "capture":
            return controller_call("media_ctrl", "capture")
        if method == "zoom_value_update":
            return controller_call("media_ctrl", "zoom_value_update", number(params, "value", 1))
        if method == "record":
            return controller_call("media_ctrl", "record", params.get("enable", True))
        if method == "enable_sound_recognition":
            return controller_call("media_ctrl", "enable_sound_recognition")
        if method == "disable_sound_recognition":
            return controller_call("media_ctrl", "disable_sound_recognition")
        if method == "exposure_value_update":
            return controller_call("media_ctrl", "exposure_value_update", number(params, "value", 0))

    return False


def apply_fire(command, time_module):
    global LED_GUN_OFF_TIME
    if not command.get("fire", False):
        return
    gun_type = str(command.get("gun_type", command.get("fire_type", "physical"))).lower()
    if gun_type in ("ir", "infrared", "led"):
        safe_call(led_ctrl.gun_led_on)
        LED_GUN_OFF_TIME = time_module.time() + 0.08
    else:
        if not safe_call(gun_ctrl.fire_once):
            safe_call(gun_ctrl.fire_continuous)
        safe_call(gun_ctrl.stop)
    command["fire"] = False


def service_fire_events(time_module):
    global LED_GUN_OFF_TIME
    if LED_GUN_OFF_TIME and time_module.time() >= LED_GUN_OFF_TIME:
        safe_call(led_ctrl.gun_led_off)
        LED_GUN_OFF_TIME = 0.0


def apply_chassis_motion(command):
    vx = clamp(number(command, "x", number(command, "vx", 0.0)), -1.0, 1.0)
    vy = clamp(number(command, "y", number(command, "vy", 0.0)), -1.0, 1.0)
    yaw = clamp(number(command, "z", number(command, "chassis_yaw_rate", 0.0)), -1.0, 1.0)
    return safe_call(
        chassis_ctrl.move_with_speed,
        vx * MAX_CHASSIS_SPEED,
        vy * MAX_CHASSIS_SPEED,
        yaw * MAX_CHASSIS_YAW_SPEED,
    )


def apply_gimbal_motion(command):
    gp = clamp(number(command, "gimbal_pitch", number(command, "gimbal_pitch_rate", 0.0)), -1.0, 1.0)
    gy = clamp(number(command, "gimbal_yaw", number(command, "gimbal_yaw_rate", 0.0)), -1.0, 1.0)
    return safe_call(
        gimbal_ctrl.rotate_with_speed,
        int(gy * MAX_GIMBAL_SPEED),
        int(gp * MAX_GIMBAL_SPEED),
    )


def apply_command(command, time_module):
    event_only = (
        (command.get("led", False) or command.get("fire", False) or ("module" in command and "method" in command))
        and not command.get("stop", False)
        and not has_motion_fields(command)
        and "mode" not in command
    )
    apply_led(command)
    apply_fire(command, time_module)
    service_fire_events(time_module)
    generic_handled = False
    if "module" in command and "method" in command:
        generic_handled = apply_generic_call(command)
    if event_only or (
        generic_handled and not command.get("stop", False) and not has_motion_fields(command) and "mode" not in command
    ):
        return
    set_robot_mode(command)
    if "mode" in command and len(command) == 1:
        stop_motion()
        return
    if command.get("stop", False):
        stop_motion()
        return
    if has_chassis_motion_fields(command):
        apply_chassis_motion(command)
    if has_gimbal_motion_fields(command):
        apply_gimbal_motion(command)


def read_telemetry_values(time_module, sample_state):
    values = {}
    sample_start = time_module.time()
    read_start = sample_start
    values["x"] = value_text(chassis_ctrl.get_position_based_power_on, rm_define.chassis_forward)
    read_done = time_module.time()
    values["read_x_ms"] = (read_done - read_start) * 1000.0
    read_start = read_done
    values["y"] = value_text(chassis_ctrl.get_position_based_power_on, rm_define.chassis_translation)
    read_done = time_module.time()
    values["read_y_ms"] = (read_done - read_start) * 1000.0
    read_start = read_done
    values["yaw"] = value_text(chassis_ctrl.get_attitude, rm_define.chassis_yaw)
    read_done = time_module.time()
    values["read_yaw_ms"] = (read_done - read_start) * 1000.0
    chassis_done = read_done
    try:
        x_value = float(values["x"])
        y_value = float(values["y"])
        previous_time = sample_state.get("sample_position_time")
        previous_x = sample_state.get("sample_position_x")
        previous_y = sample_state.get("sample_position_y")
        if previous_time is not None and chassis_done > previous_time:
            position_dt = chassis_done - previous_time
            values["vx"] = (x_value - previous_x) / position_dt
            values["vy"] = (y_value - previous_y) / position_dt
        else:
            values["vx"] = 0.0
            values["vy"] = 0.0
        sample_state["sample_position_time"] = chassis_done
        sample_state["sample_position_x"] = x_value
        sample_state["sample_position_y"] = y_value
    except Exception:
        values["vx"] = "null"
        values["vy"] = "null"
    values["read_vx_ms"] = 0
    values["read_vy_ms"] = 0
    read_start = time_module.time()
    values["gimbal_yaw"] = value_text(gimbal_ctrl.get_axis_angle, rm_define.gimbal_axis_yaw)
    read_done = time_module.time()
    values["read_gimbal_yaw_ms"] = (read_done - read_start) * 1000.0
    read_start = read_done
    values["gimbal_pitch"] = value_text(gimbal_ctrl.get_axis_angle, rm_define.gimbal_axis_pitch)
    read_done = time_module.time()
    values["read_gimbal_pitch_ms"] = (read_done - read_start) * 1000.0
    sample_done = read_done
    values["sample_chassis_ms"] = (chassis_done - sample_start) * 1000.0
    values["sample_gimbal_ms"] = (sample_done - chassis_done) * 1000.0
    values["sample_total_ms"] = (sample_done - sample_start) * 1000.0
    return values


def build_telemetry_text(sequence, time_ms, session_id, values, command_seq, command_x, command_gimbal_yaw, applied_x, applied_gimbal_yaw, rx_packets, main_loops, main_stage):
    return (
        '{"type":"telemetry"'
        + ',"sequence":' + str(sequence)
        + ',"time_ms":' + str(time_ms)
        + ',"session_id":' + str(session_id)
        + ',"rx_command_seq":' + str(command_seq)
        + ',"rx_x":' + str(command_x)
        + ',"rx_gimbal_yaw":' + str(command_gimbal_yaw)
        + ',"applied_x":' + str(applied_x)
        + ',"applied_gimbal_yaw":' + str(applied_gimbal_yaw)
        + ',"rx_packets":' + str(rx_packets)
        + ',"main_loops":' + str(main_loops)
        + ',"main_stage":' + str(main_stage)
        + ',"x":' + str(values.get("x", "null"))
        + ',"y":' + str(values.get("y", "null"))
        + ',"yaw":' + str(values.get("yaw", "null"))
        + ',"vx":' + str(values.get("vx", "null"))
        + ',"vy":' + str(values.get("vy", "null"))
        + ',"gimbal_yaw":' + str(values.get("gimbal_yaw", "null"))
        + ',"gimbal_pitch":' + str(values.get("gimbal_pitch", "null"))
        + ',"read_x_ms":' + str(values.get("read_x_ms", 0))
        + ',"read_y_ms":' + str(values.get("read_y_ms", 0))
        + ',"read_yaw_ms":' + str(values.get("read_yaw_ms", 0))
        + ',"read_vx_ms":' + str(values.get("read_vx_ms", 0))
        + ',"read_vy_ms":' + str(values.get("read_vy_ms", 0))
        + ',"read_gimbal_yaw_ms":' + str(values.get("read_gimbal_yaw_ms", 0))
        + ',"read_gimbal_pitch_ms":' + str(values.get("read_gimbal_pitch_ms", 0))
        + ',"sample_chassis_ms":' + str(values.get("sample_chassis_ms", 0))
        + ',"sample_gimbal_ms":' + str(values.get("sample_gimbal_ms", 0))
        + ',"sample_total_ms":' + str(values.get("sample_total_ms", 0))
        + ',"telemetry_loop_ms":' + str(values.get("telemetry_loop_ms", 0))
        + ',"telemetry_decay_ms":' + str(values.get("telemetry_decay_ms", 0))
        + ',"telemetry_decay_lock_ms":' + str(values.get("telemetry_decay_lock_ms", 0))
        + ',"telemetry_build_ms":' + str(values.get("telemetry_build_ms", 0))
        + ',"telemetry_send_ms":' + str(values.get("telemetry_send_ms", 0))
        + ',"telemetry_packet_bytes":' + str(values.get("telemetry_packet_bytes", 0))
        + '}'
    )


def store_incoming(data, source, state, json_module, time_module):
    try:
        incoming = parse_incoming(data, json_module)
    except Exception:
        return
    event_command = pending_event_command(incoming)
    chassis_command = None
    gimbal_command = None
    command_time = time_module.time()
    lock = state["incoming_lock"]
    lock.acquire()
    try:
        state["rx_packets"] = state["rx_packets"] + 1
        if "session_id" in incoming:
            state["session_id"] = incoming.get("session_id", 0)
        if command_updates_motion_state(incoming):
            try:
                command_seq = int(incoming.get("command_seq", 0) or 0)
            except Exception:
                command_seq = 0
            if not command_seq or command_seq >= state["last_command_seq"]:
                state["last_command_seq"] = command_seq
                if incoming.get("stop", False):
                    state["chassis_command"] = default_chassis_command()
                    state["gimbal_command"] = default_gimbal_command()
                    chassis_command = state["chassis_command"].copy()
                    gimbal_command = state["gimbal_command"].copy()
                else:
                    if has_chassis_motion_fields(incoming):
                        state["chassis_command"] = merge_command(state["chassis_command"], incoming)
                        chassis_command = state["chassis_command"].copy()
                    if has_gimbal_motion_fields(incoming):
                        state["gimbal_command"] = merge_command(state["gimbal_command"], incoming)
                        gimbal_command = state["gimbal_command"].copy()
                if incoming.get("stop", False) or chassis_command is not None:
                    state["last_chassis_motion_time"] = command_time
                if incoming.get("stop", False) or gimbal_command is not None:
                    state["last_gimbal_motion_time"] = command_time
        if event_command is not None:
            state["incoming_events"].append(event_command)
        if chassis_command is not None or gimbal_command is not None:
            state["incoming_motion"] = (chassis_command, gimbal_command)
    finally:
        lock.release()
    state["command_event"].set()


def receive_commands(rx, state, json_module, time_module):
    while state["running"]:
        try:
            data, source = rx.recvfrom(2048)
        except Exception:
            continue
        store_incoming(data, source, state, json_module, time_module)
        drain_count = 0
        while drain_count < 64:
            try:
                data, source = rx.recvfrom(2048, 64)
            except Exception:
                break
            drain_count = drain_count + 1
            store_incoming(data, source, state, json_module, time_module)


def control_commands(state, time_module):
    command_event = state["command_event"]
    while state["running"]:
        command_event.wait()
        command_event.clear()
        event_command = None
        motion_command = None
        lock = state["incoming_lock"]
        lock.acquire()
        try:
            if state["incoming_events"]:
                event_command = state["incoming_events"].pop(0)
            elif state["incoming_motion"] is not None:
                motion_command = state["incoming_motion"]
                state["incoming_motion"] = None
        finally:
            lock.release()
        if event_command is not None:
            apply_command(event_command, time_module)
        elif motion_command is not None:
            chassis_command = motion_command[0]
            gimbal_command = motion_command[1]
            if chassis_command is not None:
                if not chassis_commands_equal(chassis_command, state["applied_chassis_command"]):
                    if apply_chassis_motion(chassis_command):
                        lock.acquire()
                        try:
                            state["applied_chassis_command"] = chassis_command.copy()
                        finally:
                            lock.release()
            if gimbal_command is not None:
                if not gimbal_commands_equal(gimbal_command, state["applied_gimbal_command"]):
                    if apply_gimbal_motion(gimbal_command):
                        lock.acquire()
                        try:
                            state["applied_gimbal_command"] = gimbal_command.copy()
                        finally:
                            lock.release()
        lock.acquire()
        try:
            more_commands = bool(state["incoming_events"]) or state["incoming_motion"] is not None
        finally:
            lock.release()
        if more_commands:
            command_event.set()


def send_telemetry(state, tx, time_module):
    next_send_time = time_module.time()
    while state["running"]:
        wait_time = next_send_time - time_module.time()
        if wait_time > 0:
            continue
        loop_start = time_module.time()
        service_motion_decay(state, time_module)
        telemetry_values = read_telemetry_values(time_module, state)
        previous_loop_start = state.get("telemetry_loop_start")
        if previous_loop_start is None:
            telemetry_values["telemetry_loop_ms"] = 0
        else:
            telemetry_values["telemetry_loop_ms"] = (loop_start - previous_loop_start) * 1000.0
        telemetry_values["telemetry_build_ms"] = state.get("telemetry_build_ms", 0)
        telemetry_values["telemetry_send_ms"] = state.get("telemetry_send_ms", 0)
        telemetry_values["telemetry_decay_ms"] = state.get("telemetry_decay_ms", 0)
        telemetry_values["telemetry_decay_lock_ms"] = state.get("telemetry_decay_lock_ms", 0)
        telemetry_values["telemetry_packet_bytes"] = state.get("telemetry_packet_bytes", 0)
        state["telemetry_loop_start"] = loop_start
        build_start = time_module.time()
        sequence = state["sequence"]
        telemetry_text = build_telemetry_text(
            sequence,
            int(time_module.time() * 1000),
            state["session_id"],
            telemetry_values,
            state["last_command_seq"],
            number(state["chassis_command"], "x", 0.0),
            number(state["gimbal_command"], "gimbal_yaw", 0.0),
            number(state["applied_chassis_command"], "x", 0.0),
            number(state["applied_gimbal_command"], "gimbal_yaw", 0.0),
            state["rx_packets"],
            state["main_loops"],
            state["main_stage"],
        )
        target = state["target"]
        state["sequence"] = sequence + 1
        state["telemetry_build_ms"] = (time_module.time() - build_start) * 1000.0
        telemetry_payload = telemetry_text.encode("utf-8")
        state["telemetry_packet_bytes"] = len(telemetry_payload)
        send_start = time_module.time()
        try:
            tx.sendto(telemetry_payload, target)
        except Exception:
            pass
        state["telemetry_send_ms"] = (time_module.time() - send_start) * 1000.0
        next_send_time += TELEMETRY_PERIOD_SEC
        after_send = time_module.time()
        if next_send_time <= after_send:
            missed_ticks = int((after_send - next_send_time) / TELEMETRY_PERIOD_SEC) + 1
            next_send_time += missed_ticks * TELEMETRY_PERIOD_SEC


def service_motion_decay(state, time_module):
    service_start = time_module.time()
    state["main_loops"] = state["main_loops"] + 1
    state["main_stage"] = 1
    lock = state["incoming_lock"]
    lock_start = time_module.time()
    lock.acquire()
    lock_done = time_module.time()
    try:
        chassis_command = state["chassis_command"].copy()
        gimbal_command = state["gimbal_command"].copy()
        chassis_motion_time = state["last_chassis_motion_time"]
        gimbal_motion_time = state["last_gimbal_motion_time"]
    finally:
        lock.release()

    state["main_stage"] = 2
    service_fire_events(time_module)
    now = time_module.time()
    state["main_stage"] = 3
    decay_chassis_pending = None
    decay_gimbal_pending = None
    chassis_elapsed = now - chassis_motion_time
    chassis_output = chassis_command.copy()
    if chassis_elapsed <= COMMAND_HOLD_SEC:
        pass
    elif chassis_elapsed <= COMMAND_TIMEOUT_SEC:
        if chassis_command_is_zero(chassis_command):
            chassis_output = default_chassis_command()
        else:
            chassis_output = decay_chassis_command(chassis_command.copy(), decay_scale(chassis_elapsed))
    elif not chassis_command_is_zero(chassis_command):
        chassis_command = default_chassis_command()
        chassis_output = chassis_command.copy()
        state["chassis_command"] = chassis_command.copy()
    else:
        chassis_output = default_chassis_command()
    if chassis_elapsed > COMMAND_HOLD_SEC:
        if not chassis_commands_equal(chassis_output, state["applied_chassis_command"]):
            decay_chassis_pending = chassis_output.copy()

    gimbal_elapsed = now - gimbal_motion_time
    state["main_stage"] = 4
    gimbal_output = gimbal_command.copy()
    if gimbal_elapsed <= COMMAND_HOLD_SEC:
        pass
    elif gimbal_elapsed <= COMMAND_TIMEOUT_SEC:
        if gimbal_command_is_zero(gimbal_command):
            gimbal_output = default_gimbal_command()
        else:
            gimbal_output = decay_gimbal_command(gimbal_command.copy(), decay_scale(gimbal_elapsed))
    elif not gimbal_command_is_zero(gimbal_command):
        gimbal_command = default_gimbal_command()
        gimbal_output = gimbal_command.copy()
        state["gimbal_command"] = gimbal_command.copy()
    else:
        gimbal_output = default_gimbal_command()
    if gimbal_elapsed > COMMAND_HOLD_SEC:
        if not gimbal_commands_equal(gimbal_output, state["applied_gimbal_command"]):
            decay_gimbal_pending = gimbal_output.copy()
    if decay_chassis_pending is not None or decay_gimbal_pending is not None:
        lock.acquire()
        try:
            if state["incoming_motion"] is None:
                state["incoming_motion"] = (decay_chassis_pending, decay_gimbal_pending)
        finally:
            lock.release()
        state["command_event"].set()
    state["main_stage"] = 5
    state["telemetry_decay_lock_ms"] = (lock_done - lock_start) * 1000.0
    state["telemetry_decay_ms"] = (time_module.time() - service_start) * 1000.0


def start():
    robot_ctrl.set_mode(rm_define.robot_mode_free)
    chassis_ctrl.set_rotate_speed(50)
    gimbal_ctrl.set_rotate_speed(90)

    try:
        time_module = root_me("time")
        socket_module = root_me("socket")
        json_module = root_me("json")
        thread_module = root_me("_" + "thread")
        threading_module = root_me("threading")
        sys_module = root_me("sys")
        sys_module.setswitchinterval(0.0001)
    except Exception as exc:
        print("import failed:", str(exc))
        mark_failure()
        return

    try:
        rx = socket_module.socket(socket_module.AF_INET, socket_module.SOCK_DGRAM)
        rx.setsockopt(socket_module.SOL_SOCKET, socket_module.SO_REUSEADDR, 1)
        try:
            rx.setsockopt(socket_module.SOL_SOCKET, socket_module.SO_RCVBUF, 4096)
        except Exception:
            pass
        rx.bind(("0.0.0.0", COMMAND_PORT))
        rx.setblocking(True)
        tx = socket_module.socket(socket_module.AF_INET, socket_module.SOCK_DGRAM)
        tx.setsockopt(socket_module.SOL_SOCKET, socket_module.SO_REUSEADDR, 1)
        tx.setsockopt(socket_module.SOL_SOCKET, socket_module.SO_BROADCAST, 1)
        try:
            tx.setsockopt(socket_module.SOL_SOCKET, socket_module.SO_SNDBUF, 262144)
        except Exception:
            pass
        tx.setblocking(False)
        state = {
            "chassis_command": default_chassis_command(),
            "gimbal_command": default_gimbal_command(),
            "target": ("255.255.255.255", TELEMETRY_PORT),
            "last_chassis_motion_time": time_module.time(),
            "last_gimbal_motion_time": time_module.time(),
            "sequence": 0,
            "session_id": 0,
            "last_command_seq": 0,
            "rx_packets": 0,
            "main_loops": 0,
            "main_stage": 0,
            "incoming_lock": thread_module.allocate_lock(),
            "incoming_events": [],
            "incoming_motion": None,
            "command_event": threading_module.Event(),
            "stop_event": threading_module.Event(),
            "running": True,
            "applied_chassis_command": default_chassis_command(),
            "applied_gimbal_command": default_gimbal_command(),
            "telemetry_values": {
                "x": "null",
                "y": "null",
                "yaw": "null",
                "vx": "null",
                "vy": "null",
                "gimbal_yaw": "null",
                "gimbal_pitch": "null",
            },
        }
        thread_module.start_new_thread(receive_commands, (rx, state, json_module, time_module))
        thread_module.start_new_thread(control_commands, (state, time_module))
        send_telemetry(state, tx, time_module)
    except Exception as exc:
        try:
            state["main_stage"] = -state["main_stage"]
        except Exception:
            pass
        print("child udp bridge failed:", str(exc))
        mark_failure(time_module)
        return
]]></python_code><scratch_description><![CDATA[]]></scratch_description></code></dji>
