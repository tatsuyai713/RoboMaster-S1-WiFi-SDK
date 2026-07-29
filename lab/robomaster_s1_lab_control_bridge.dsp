<dji><attribute><creation_date>2019/03/27</creation_date><sign>aac5e619cd893cde</sign><modify_time>7/18/2026 3:28:31 PM</modify_time><guid>00e1375a496c4f938ae2736ec06dfb96</guid><creator>Anonymous</creator><firmware_version_dependency>00.00.0000</firmware_version_dependency><title>Twister-Py</title><code_type>python</code_type><app_min_version></app_min_version><app_max_version></app_max_version></attribute><audio-list /><code><python_code><![CDATA[COMMAND_PORT = 40923
TELEMETRY_PORT = 40924
TELEMETRY_PERIOD_SEC = 0.02
TELEMETRY_SAMPLE_PERIOD_SEC = 0.1
MAX_CHASSIS_SPEED = 1.0
MAX_CHASSIS_YAW_SPEED = 120.0
MAX_GIMBAL_SPEED = 120.0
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
    elif mode in ("chassis_follow", "chassis_lead", "robot_mode_chassis_follow"):
        safe_call(robot_ctrl.set_mode, rm_define.robot_mode_chassis_follow)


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


def sample_telemetry_value(
    state,
    time_module,
    select_module,
    sample_offset,
    name,
    getter,
    argument,
    velocity_name,
):
    next_sample_time = time_module.time() + sample_offset
    previous_value = None
    previous_time = None
    while state["running"]:
        wait_time = next_sample_time - time_module.time()
        if wait_time > 0:
            select_module.select([], [], [], wait_time)
        sample_time = time_module.time()
        value = value_number(getter, argument)
        velocity = None
        if (
            velocity_name
            and value is not None
            and previous_value is not None
            and previous_time is not None
            and sample_time > previous_time
        ):
            velocity = (value - previous_value) / (sample_time - previous_time)
        if value is not None:
            previous_value = value
            previous_time = sample_time
        lock = state["telemetry_lock"]
        lock.acquire()
        try:
            state["telemetry_values"][name] = value
            if velocity_name:
                state["telemetry_values"][velocity_name] = velocity
        finally:
            lock.release()
        next_sample_time += TELEMETRY_SAMPLE_PERIOD_SEC
        now = time_module.time()
        if next_sample_time <= now:
            missed_ticks = int((now - next_sample_time) / TELEMETRY_SAMPLE_PERIOD_SEC) + 1
            next_sample_time += missed_ticks * TELEMETRY_SAMPLE_PERIOD_SEC


def read_telemetry_values(state):
    lock = state["telemetry_lock"]
    lock.acquire()
    try:
        return state["telemetry_values"].copy()
    finally:
        lock.release()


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
        finally:
            lock.release()
        if command is not None:
            apply_command(command, time_module)
        lock.acquire()
        try:
            more_commands = state["incoming_command_head"] < len(state["incoming_commands"])
        finally:
            lock.release()
        if more_commands:
            command_event.set()


def send_telemetry(state, tx, time_module, select_module):
    next_send_time = time_module.time()
    while state["running"]:
        wait_time = next_send_time - time_module.time()
        if wait_time > 0:
            select_module.select([], [], [], wait_time)
        service_fire_events(time_module)
        telemetry_values = read_telemetry_values(state)
        sequence = state["sequence"]
        telemetry_text = build_telemetry_text(
            sequence,
            int(time_module.time() * 1000),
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
            "telemetry_lock": thread_module.allocate_lock(),
            "incoming_commands": [],
            "incoming_command_head": 0,
            "command_event": threading_module.Event(),
            "running": True,
            "telemetry_values": {
                "x": None,
                "y": None,
                "yaw": None,
                "vx": None,
                "vy": None,
                "gimbal_yaw": None,
                "gimbal_pitch": None,
            },
        }
        thread_module.start_new_thread(receive_commands, (rx, state, json_module, time_module))
        thread_module.start_new_thread(control_commands, (state, time_module))
        thread_module.start_new_thread(
            sample_telemetry_value,
            (
                state,
                time_module,
                select_module,
                0.01,
                "x",
                chassis_ctrl.get_position_based_power_on,
                rm_define.chassis_forward,
                "vx",
            ),
        )
        thread_module.start_new_thread(
            sample_telemetry_value,
            (
                state,
                time_module,
                select_module,
                0.03,
                "y",
                chassis_ctrl.get_position_based_power_on,
                rm_define.chassis_translation,
                "vy",
            ),
        )
        thread_module.start_new_thread(
            sample_telemetry_value,
            (
                state,
                time_module,
                select_module,
                0.05,
                "yaw",
                chassis_ctrl.get_attitude,
                rm_define.chassis_yaw,
                None,
            ),
        )
        thread_module.start_new_thread(
            sample_telemetry_value,
            (
                state,
                time_module,
                select_module,
                0.07,
                "gimbal_yaw",
                gimbal_ctrl.get_axis_angle,
                rm_define.gimbal_axis_yaw,
                None,
            ),
        )
        thread_module.start_new_thread(
            sample_telemetry_value,
            (
                state,
                time_module,
                select_module,
                0.09,
                "gimbal_pitch",
                gimbal_ctrl.get_axis_angle,
                rm_define.gimbal_axis_pitch,
                None,
            ),
        )
        send_telemetry(state, tx, time_module, select_module)
    except Exception as exc:
        print("child udp bridge failed:", str(exc))
        mark_failure(time_module)
        return
]]></python_code><scratch_description><![CDATA[]]></scratch_description></code></dji>
