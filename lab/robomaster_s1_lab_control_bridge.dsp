<dji><attribute><creation_date>2019/03/27</creation_date><sign>aac5e619cd893cde</sign><modify_time>7/18/2026 3:28:31 PM</modify_time><guid>00e1375a496c4f938ae2736ec06dfb96</guid><creator>Anonymous</creator><firmware_version_dependency>00.00.0000</firmware_version_dependency><title>Twister-Py</title><code_type>python</code_type><app_min_version></app_min_version><app_max_version></app_max_version></attribute><audio-list /><code><python_code><![CDATA[COMMAND_PORT = 40923
TELEMETRY_PORT = 40924
TELEMETRY_PERIOD_SEC = 0.02
MAX_CHASSIS_SPEED = 3.5
MAX_CHASSIS_YAW_SPEED = 600.0
MAX_GIMBAL_SPEED = 540.0
BLASTER_LED_DURATION_SEC = 0.5
TELEMETRY_SAMPLE_PERIOD_SEC = 0.02


def root_me(module):
    builtins = rm_define.__dict__["__builtins__"]
    real_import = builtins["__import__"] if isinstance(builtins, dict) else builtins.__import__
    return real_import(module, globals(), locals(), [], 0)


def mark_failure(time_module=None):
    print("lab bridge failed")


def stop_motion():
    try:
        chassis_ctrl.stop()
    except Exception:
        pass
    try:
        gimbal_ctrl.stop()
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


def blaster_led_on():
    try:
        return safe_call(led_ctrl.gun_led_on)
    except Exception:
        try:
            return safe_call(led_ctrl.gun_on)
        except Exception:
            return False


def blaster_led_off():
    try:
        return safe_call(led_ctrl.gun_led_off)
    except Exception:
        try:
            return safe_call(led_ctrl.gun_off)
        except Exception:
            return False


def rm_value(name, default=None):
    try:
        return getattr(rm_define, str(name))
    except Exception:
        return default


def direction_value(name):
    values = {
        "clockwise": "clockwise",
        "anticlockwise": "anticlockwise",
        "counter_clockwise": "anticlockwise",
        "yaw_left": "gimbal_left",
        "yaw_right": "gimbal_right",
        "pitch_up": "gimbal_up",
        "pitch_down": "gimbal_down",
        "left_right": "gimbal_left",
        "up_down": "gimbal_up",
    }
    key = str(name).lower()
    return rm_value(values.get(key, key), name)


def chassis_degree_value(value):
    values = {
        "forward": 0,
        "right": 90,
        "backward": 180,
        "left": -90,
    }
    key = str(value).lower()
    if key in values:
        return values[key]
    try:
        return float(value)
    except Exception:
        return 0


def vision_detection_value(name):
    values = {
        "marker": "vision_detection_marker",
        "pose": "vision_detection_pose",
        "people": "vision_detection_people",
        "person": "vision_detection_people",
        "car": "vision_detection_car",
        "robot": "vision_detection_car",
        "line": "vision_detection_line",
    }
    key = str(name).lower()
    return rm_value(values.get(key, key), name)


def vision_color_value(kind, color):
    key = str(color).lower()
    prefix = "marker_detection_color_" if kind == "marker" else "line_follow_color_"
    return rm_value(prefix + key, color)


def marker_value(marker):
    key = str(marker).lower()
    values = {
        "target": "marker_trans_target",
        "red_heart": "marker_trans_red_heart",
        "dice": "marker_trans_dice",
    }
    if key in values:
        return rm_value(values[key], marker)
    if len(key) == 1 and key.isdigit():
        numbers = (
            "zero",
            "one",
            "two",
            "three",
            "four",
            "five",
            "six",
            "seven",
            "eight",
            "nine",
        )
        return rm_value("marker_number_" + numbers[int(key)], marker)
    if len(key) == 1 and key.isalpha():
        return rm_value("marker_letter_" + key.upper(), marker)
    return rm_value(key, marker)


def pwm_value(index):
    try:
        number_value = int(index)
    except Exception:
        number_value = 0
    if number_value == 0:
        return rm_value("pwm_all", number_value)
    return rm_value("pwm" + str(number_value), number_value)


def media_sound_value(value):
    if not isinstance(value, str):
        return value
    key = value
    if not key.startswith("media_"):
        key = "media_sound_" + key.lower()
    return rm_value(key, value)


def exposure_value(value):
    key = str(value).lower()
    if not key.startswith("exposure_value_"):
        key = "exposure_value_" + key
    return rm_value(key, value)


def sound_detection_value(value):
    key = str(value).lower()
    if not key.startswith("sound_detection_"):
        key = "sound_detection_" + key
    return rm_value(key, value)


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


def value_number(fn, arg):
    try:
        return float(fn(arg))
    except Exception:
        return None


def json_number(value):
    if value is None:
        return "null"
    return str(value)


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
        safe_call(gimbal_ctrl.set_follow_chassis_offset, 0)
    elif mode in ("chassis_follow", "chassis_lead", "robot_mode_chassis_follow"):
        safe_call(robot_ctrl.set_mode, rm_define.robot_mode_chassis_follow)
        safe_call(chassis_ctrl.set_follow_gimbal_offset, 0)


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
        if method == "set_pwm_value":
            return safe_call(
                chassis_ctrl.set_pwm_value,
                pwm_value(params.get("pwm", 0)),
                number(params, "value", 0),
            )
        if method == "enable_stick_overlay":
            return safe_call(chassis_ctrl.enable_stick_overlay)
        if method == "disable_stick_overlay":
            return safe_call(chassis_ctrl.disable_stick_overlay)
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
            return safe_call(chassis_ctrl.move_with_time, chassis_degree_value(params.get("degree", params.get("direction", 0))), number(params, "time", 0))
        if method == "move_with_distance":
            return safe_call(chassis_ctrl.move_with_distance, chassis_degree_value(params.get("degree", params.get("direction", 0))), number(params, "distance", 0))
        if method == "move_degree_with_speed":
            return safe_call(
                chassis_ctrl.move_degree_with_speed,
                number(params, "speed", 0),
                chassis_degree_value(params.get("degree", params.get("direction", 0))),
            )
        if method == "rotate":
            return safe_call(chassis_ctrl.rotate, direction_value(params.get("direction", "clockwise")))
        if method == "rotate_with_time":
            return safe_call(chassis_ctrl.rotate_with_time, direction_value(params.get("direction", "clockwise")), number(params, "time", 0))
        if method == "rotate_with_degree":
            return safe_call(chassis_ctrl.rotate_with_degree, direction_value(params.get("direction", "clockwise")), number(params, "degree", 0))
        if method == "rotate_with_speed":
            speed_ok = safe_call(chassis_ctrl.set_rotate_speed, number(params, "speed", 0))
            rotate_ok = safe_call(chassis_ctrl.rotate, direction_value(params.get("direction", "clockwise")))
            return speed_ok and rotate_ok
        if method == "move_and_rotate":
            return safe_call(
                chassis_ctrl.move_and_rotate,
                chassis_degree_value(params.get("degree", 0)),
                direction_value(params.get("direction", "clockwise")),
            )
        if method == "stop":
            return safe_call(chassis_ctrl.stop)

    if module == "gimbal":
        if method == "enable_stick_overlay":
            return safe_call(gimbal_ctrl.enable_stick_overlay)
        if method == "disable_stick_overlay":
            return safe_call(gimbal_ctrl.disable_stick_overlay)
        if method == "set_rotate_speed":
            return safe_call(gimbal_ctrl.set_rotate_speed, number(params, "speed", 0))
        if method == "set_follow_chassis_offset":
            return safe_call(gimbal_ctrl.set_follow_chassis_offset, number(params, "offset", 0))
        if method == "recenter":
            return safe_call(gimbal_ctrl.recenter)
        if method == "stop":
            return safe_call(gimbal_ctrl.stop)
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

    if module == "blaster" and method == "set_led":
        brightness = int(number(params, "brightness", 255))
        effect_name = str(params.get("effect", "on")).lower()
        if brightness <= 0 or effect_name == "off":
            return blaster_led_off()
        return blaster_led_on()

    if module == "armor" and method == "set_hit_sensitivity":
        return controller_call("armor_ctrl", "set_hit_sensitivity", int(number(params, "sensitivity", 5)))

    if module == "sensor":
        if method == "enable_measure":
            return controller_call("ir_distance_sensor_ctrl", "enable_measure", int(number(params, "sensor_id", 1)))
        if method == "disable_measure":
            return controller_call("ir_distance_sensor_ctrl", "disable_measure", int(number(params, "sensor_id", 1)))

    if module == "vision":
        if method == "enable_detection":
            return controller_call("vision_ctrl", "enable_detection", vision_detection_value(params.get("name", params.get("type", "marker"))))
        if method == "disable_detection":
            return controller_call("vision_ctrl", "disable_detection", vision_detection_value(params.get("name", params.get("type", "marker"))))
        if method == "set_marker_detection_distance":
            return controller_call("vision_ctrl", "set_marker_detection_distance", number(params, "distance", 0))
        if method == "marker_detection_color_set":
            return controller_call("vision_ctrl", "marker_detection_color_set", vision_color_value("marker", params.get("color", "blue")))
        if method == "line_follow_color_set":
            return controller_call("vision_ctrl", "line_follow_color_set", vision_color_value("line", params.get("color", "blue")))
        if method == "detect_marker_and_aim":
            return controller_call("vision_ctrl", "detect_marker_and_aim", marker_value(params.get("marker", "target")))

    if module == "media":
        if method == "play_sound":
            return controller_call("media_ctrl", "play_sound", media_sound_value(params.get("sound_id", params.get("sound", 0))))
        if method == "capture":
            return controller_call("media_ctrl", "capture")
        if method == "zoom_value_update":
            return controller_call("media_ctrl", "zoom_value_update", number(params, "value", 1))
        if method == "record":
            return controller_call("media_ctrl", "record", params.get("enable", True))
        if method == "enable_sound_recognition":
            return controller_call("media_ctrl", "enable_sound_recognition", sound_detection_value(params.get("name", "applause")))
        if method == "disable_sound_recognition":
            return controller_call("media_ctrl", "disable_sound_recognition", sound_detection_value(params.get("name", "applause")))
        if method == "exposure_value_update":
            return controller_call("media_ctrl", "exposure_value_update", exposure_value(params.get("value", "medium")))

    return False


def apply_fire(command, state, time_module):
    if not command.get("fire", False):
        return
    gun_type = str(command.get("gun_type", command.get("fire_type", "physical"))).lower()
    if gun_type in ("ir", "infrared", "led"):
        try:
            blaster_led_on()
            safe_call(ir_blaster_ctrl.fire_once)
            state["blaster_led_off_time"] = (
                time_module.time() + BLASTER_LED_DURATION_SEC
            )
        except Exception:
            pass
    else:
        safe_call(gun_ctrl.fire_once)
    command["fire"] = False


def apply_chassis_motion(command):
    vx = clamp(
        number(command, "x", number(command, "vx", 0.0)),
        -MAX_CHASSIS_SPEED,
        MAX_CHASSIS_SPEED,
    )
    vy = clamp(
        number(command, "y", number(command, "vy", 0.0)),
        -MAX_CHASSIS_SPEED,
        MAX_CHASSIS_SPEED,
    )
    yaw = clamp(
        number(command, "z", number(command, "chassis_yaw_rate", 0.0)),
        -MAX_CHASSIS_YAW_SPEED,
        MAX_CHASSIS_YAW_SPEED,
    )
    return safe_call(
        chassis_ctrl.move_with_speed,
        vx,
        vy,
        yaw,
    )


def apply_gimbal_motion(command):
    gp = clamp(
        number(command, "gimbal_pitch", number(command, "gimbal_pitch_rate", 0.0)),
        -MAX_GIMBAL_SPEED,
        MAX_GIMBAL_SPEED,
    )
    gy = clamp(
        number(command, "gimbal_yaw", number(command, "gimbal_yaw_rate", 0.0)),
        -MAX_GIMBAL_SPEED,
        MAX_GIMBAL_SPEED,
    )
    return safe_call(
        gimbal_ctrl.rotate_with_speed,
        int(gy),
        int(gp),
    )


def apply_command(command, state, time_module):
    event_only = (
        (command.get("led", False) or command.get("fire", False) or ("module" in command and "method" in command))
        and not command.get("stop", False)
        and not has_motion_fields(command)
        and "mode" not in command
    )
    apply_led(command)
    apply_fire(command, state, time_module)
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


def read_telemetry_values(state, sample_time):
    x = value_number(
        chassis_ctrl.get_position_based_power_on,
        rm_define.chassis_forward,
    )
    y = value_number(
        chassis_ctrl.get_position_based_power_on,
        rm_define.chassis_translation,
    )
    yaw = value_number(chassis_ctrl.get_attitude, rm_define.chassis_yaw)
    gimbal_yaw = value_number(
        gimbal_ctrl.get_axis_angle,
        rm_define.gimbal_axis_yaw,
    )
    gimbal_pitch = value_number(
        gimbal_ctrl.get_axis_angle,
        rm_define.gimbal_axis_pitch,
    )

    vx = None
    previous_x = state["previous_x"]
    previous_x_time = state["previous_x_time"]
    if x is not None and previous_x is not None and previous_x_time is not None:
        if sample_time > previous_x_time:
            vx = (x - previous_x) / (sample_time - previous_x_time)
    if x is not None:
        state["previous_x"] = x
        state["previous_x_time"] = sample_time

    vy = None
    previous_y = state["previous_y"]
    previous_y_time = state["previous_y_time"]
    if y is not None and previous_y is not None and previous_y_time is not None:
        if sample_time > previous_y_time:
            vy = (y - previous_y) / (sample_time - previous_y_time)
    if y is not None:
        state["previous_y"] = y
        state["previous_y_time"] = sample_time

    return {
        "x": x,
        "y": y,
        "yaw": yaw,
        "vx": vx,
        "vy": vy,
        "gimbal_yaw": gimbal_yaw,
        "gimbal_pitch": gimbal_pitch,
    }


def build_telemetry_text(sequence, time_ms, session_id, values, command_seq):
    parts = [
        '{"type":"telemetry"',
        ',"sequence":', str(sequence),
        ',"time_ms":', str(time_ms),
        ',"session_id":', str(session_id),
        ',"rx_command_seq":', str(command_seq),
        ',"x":', json_number(values.get("x")),
        ',"y":', json_number(values.get("y")),
        ',"yaw":', json_number(values.get("yaw")),
        ',"vx":', json_number(values.get("vx")),
        ',"vy":', json_number(values.get("vy")),
        ',"gimbal_yaw":', json_number(values.get("gimbal_yaw")),
        ',"gimbal_pitch":', json_number(values.get("gimbal_pitch")),
    ]
    parts.append('}')
    return "".join(parts)


def store_incoming(data, source, state, json_module, time_module):
    try:
        incoming = parse_incoming(data, json_module)
    except Exception:
        return
    lock = state["incoming_lock"]
    lock.acquire()
    try:
        state["target"] = (source[0], TELEMETRY_PORT)
        if "session_id" in incoming:
            state["session_id"] = incoming.get("session_id", 0)
        try:
            command_seq = int(incoming.get("command_seq", 0) or 0)
        except Exception:
            command_seq = 0
        if command_seq and command_seq <= state["last_command_seq"]:
            return
        if command_seq:
            state["last_command_seq"] = command_seq
        motion_only = (
            has_motion_fields(incoming)
            and not incoming.get("stop", False)
            and not incoming.get("led", False)
            and not incoming.get("fire", False)
            and "module" not in incoming
            and "mode" not in incoming
        )
        if motion_only:
            # Velocity commands describe the latest desired state. Retaining
            # every intermediate packet creates seconds of control lag. Merge
            # partial chassis and gimbal updates so neither module injects
            # zero commands into the other or loses a simultaneous update.
            latest = state["latest_motion_command"]
            if latest is None:
                state["latest_motion_command"] = incoming
            else:
                latest.update(incoming)
        else:
            state["incoming_commands"].append(incoming)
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
        command = None
        lock = state["incoming_lock"]
        lock.acquire()
        try:
            command_head = state["incoming_command_head"]
            if command_head < len(state["incoming_commands"]):
                command = state["incoming_commands"][command_head]
                command_head = command_head + 1
                state["incoming_command_head"] = command_head
                if command_head >= 64 and command_head * 2 >= len(state["incoming_commands"]):
                    state["incoming_commands"] = state["incoming_commands"][command_head:]
                    state["incoming_command_head"] = 0
            elif state["latest_motion_command"] is not None:
                command = state["latest_motion_command"]
                state["latest_motion_command"] = None
        finally:
            lock.release()
        if command is not None:
            apply_command(command, state, time_module)
        lock.acquire()
        try:
            more_commands = (
                state["incoming_command_head"] < len(state["incoming_commands"])
                or state["latest_motion_command"] is not None
            )
        finally:
            lock.release()
        if more_commands:
            command_event.set()


def sample_telemetry(state, time_module):
    while state["running"]:
        sample_time = time_module.time()
        values = read_telemetry_values(state, sample_time)
        lock = state["telemetry_lock"]
        lock.acquire()
        try:
            state["telemetry_values"] = values
        finally:
            lock.release()
        time_module.sleep(TELEMETRY_SAMPLE_PERIOD_SEC)


def service_blaster_led(state, now):
    off_time = state["blaster_led_off_time"]
    if off_time is not None and now >= off_time:
        blaster_led_off()
        state["blaster_led_off_time"] = None


def send_telemetry(state, tx, time_module, select_module):
    next_send_time = time_module.time()
    while state["running"]:
        wait_time = next_send_time - time_module.time()
        if wait_time > 0:
            select_module.select([], [], [], wait_time)
        sample_time = time_module.time()
        service_blaster_led(state, sample_time)
        lock = state["telemetry_lock"]
        lock.acquire()
        try:
            telemetry_values = state["telemetry_values"].copy()
        finally:
            lock.release()
        sequence = state["sequence"]
        telemetry_text = build_telemetry_text(
            sequence,
            int(sample_time * 1000),
            state["session_id"],
            telemetry_values,
            state["last_command_seq"],
        )
        target = state["target"]
        state["sequence"] = sequence + 1
        telemetry_payload = telemetry_text.encode("utf-8")
        try:
            tx.sendto(telemetry_payload, target)
        except Exception:
            pass
        next_send_time += TELEMETRY_PERIOD_SEC
        after_send = time_module.time()
        if next_send_time <= after_send:
            missed_ticks = int((after_send - next_send_time) / TELEMETRY_PERIOD_SEC) + 1
            next_send_time += missed_ticks * TELEMETRY_PERIOD_SEC

def start():
    robot_ctrl.set_mode(rm_define.robot_mode_free)
    chassis_ctrl.set_rotate_speed(50)
    gimbal_ctrl.set_rotate_speed(90)

    try:
        time_module = root_me("time")
        socket_module = root_me("socket")
        select_module = root_me("select")
        json_module = root_me("json")
        thread_module = root_me("_" + "thread")
        threading_module = root_me("threading")
        sys_module = root_me("sys")
        sys_module.setswitchinterval(0.001)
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
            tx.setsockopt(socket_module.SOL_SOCKET, socket_module.SO_SNDBUF, 8192)
        except Exception:
            pass
        tx.setblocking(False)
        state = {
            "target": ("255.255.255.255", TELEMETRY_PORT),
            "sequence": 0,
            "session_id": 0,
            "last_command_seq": 0,
            "incoming_lock": thread_module.allocate_lock(),
            "incoming_commands": [],
            "incoming_command_head": 0,
            "latest_motion_command": None,
            "command_event": threading_module.Event(),
            "blaster_led_off_time": None,
            "telemetry_lock": thread_module.allocate_lock(),
            "telemetry_values": {
                "x": None,
                "y": None,
                "yaw": None,
                "vx": None,
                "vy": None,
                "gimbal_yaw": None,
                "gimbal_pitch": None,
            },
            "running": True,
            "previous_x": None,
            "previous_x_time": None,
            "previous_y": None,
            "previous_y_time": None,
        }
        thread_module.start_new_thread(receive_commands, (rx, state, json_module, time_module))
        thread_module.start_new_thread(control_commands, (state, time_module))
        thread_module.start_new_thread(sample_telemetry, (state, time_module))
        send_telemetry(state, tx, time_module, select_module)
    except Exception as exc:
        print("child udp bridge failed:", str(exc))
        mark_failure(time_module)
        return
]]></python_code><scratch_description><![CDATA[]]></scratch_description></code></dji>
