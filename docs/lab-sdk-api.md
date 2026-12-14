# LAB-SDK API

## 1. APIの二層

### Host公開API

PC側で使用するDJI公式SDK風APIです。

```python
from robomaster import blaster, robot

s1 = robot.Robot()
s1.chassis.drive_speed(x=0.2)
```

### 機体Lab API

DSP内だけで使うS1 controller APIです。

```python
chassis_ctrl.move_with_speed(0.2, 0.0, 0.0)
```

Host側に`Chassis.move_with_speed()`はありません。`drive_speed()`を機体側`move_with_speed()`へ変換します。Labの管理APIは`robomaster_lab_sdk`に分離されています。

## 2. 起動条件

component APIを使う前に、次を完了させます。

```python
s1.initialize(conn_type="sta", proto_type="udp")
s1.enter_lab()
s1.upload_lab_bridge()
s1.start_lab_program()
s1.start_lab_bridge()
```

詳しくは[Labライフサイクル](lab-lifecycle.md)を参照してください。

## 3. `Robot`

| API | 状態 | LAB-SDKの挙動 |
|---|---:|---|
| `Robot(...)` | 対応 | componentと基礎transportを生成 |
| `initialize(conn_type="ap", proto_type="udp", sn=None)` | 対応 | S1接続だけを行う |
| `close()` | 対応 | bridge、Lab、基礎接続を終了 |
| `reset()` | 部分対応 | Chassis/Gimbal停止とFree mode |
| `reset_robot_mode()` | 対応 | Gimbal Leadへ戻す |
| `set_robot_mode(mode)` | 対応 | Lab `robot_ctrl.set_mode()`へ変換 |
| `get_robot_mode()` | 部分対応 | Hostが最後に受理したmode |
| `get_version()` | 未対応 | `UnsupportedError` |
| `get_sn()` | 未対応 | `UnsupportedError` |
| `play_sound(sound_id, times)` | 部分対応 | `media_ctrl.play_sound()`、即時Action |
| `play_audio(filename)` | 部分対応 | 基礎Wi-Fi audio経路 |
| `get_module(name)` | 対応 | 名前に対応するcomponent |
| `is_initialized` / `ip` | 対応 | 接続状態 / 解決済みIP |

対応modeは`free`、`gimbal_lead`、`chassis_lead`と同義語です。

## 4. Lab管理拡張

| API | 用途 |
|---|---|
| `enter_lab()` | Lab modeへ遷移 |
| `upload_lab_bridge()` | 現設定からDSPを生成・FTP転送しMD5を返す |
| `upload_python_project(dsp, *, autonomous=False)` | Python DSPのXML文字列を受け取り、通常転送または自律登録を行う。`True` は機体の割り当てを上書きする。戻り値はMD5 |
| `register_autonomous_bridge()` | 指定ファイル（既定は作業ディレクトリからの相対パス `lab/programs/LabBridge.dsp`）を転送し、本体ボタンに割り当ててMD5を返す。既存の割り当てを上書きする。起動は本体で行う |
| `start_lab_program(dsp_md5_hex=None)` | 登録・起動、または登録済みprogramを再起動 |
| `stop_lab_program()` | 機体programを停止 |
| `exit_lab()` | 通常状態へ戻す |
| `start_lab_bridge(*, externally_started=False)` | PC側の通信を開始しテレメトリを確認する。本体ボタンで起動した場合は `True` を指定し、接続失敗時のプログラム停止要求を抑止する |
| `stop_lab_bridge()` | stop送信後にHost I/Oを閉じる |
| `on("telemetry", callback)` | raw `LabTelemetry`受信 |

これらは公式DJI Host SDK APIではありません。

## 5. Chassis

| Host API | 状態 | 機体側mapping |
|---|---:|---|
| `drive_speed(x, y, z, timeout=None)` | 対応 | `move_with_speed(x, y, z)` |
| `drive_wheels(w1, w2, w3, w4, timeout=None)` | 対応 | `set_wheel_speed()` |
| `stop()` | 対応 | `chassis_ctrl.stop()` |
| `move(x, y, z, xy_speed, z_speed)` | 部分対応 | 距離移動と回転command |
| `stick_overlay(fusion_mode)` | 対応 | enable/disable |
| `set_pwm_value(pwm1..pwm6)` | 部分対応 | 指定portごとのPWM |
| `set_pwm_freq(...)` | 未対応 | `UnsupportedError` |
| `sub_position(cs, freq, callback)` | 部分対応 | `(x, y, yaw)` |
| `sub_velocity(freq, callback)` | 部分対応 | `(None, None, None, vx, vy, None)` |
| `sub_attitude(freq, callback)` | 部分対応 | `(yaw, None, None)` |
| `sub_status/sub_imu/sub_mode/sub_esc` | 未対応 | `UnsupportedError` |
| 対応する`unsub_*()` | 対応 | 購読解除 |

単位は`x`、`y`がm/s、`z`がdeg/s、wheelがRPM相当です。速度は次の速度指令またはstopまで機体controllerが保持します。`timeout`を指定した場合だけHost timerが停止を発行します。

`move()`のActionはcommand受理を表す即時互換objectです。実機progress、cancel、物理完了を追跡しません。

## 6. Gimbal

| Host API | 状態 | 機体側mapping |
|---|---:|---|
| `drive_speed(pitch_speed, yaw_speed)` | 対応 | `rotate_with_speed(yaw, pitch)` |

速度は正規化せず物理単位のまま転送します。Chassisの`x`と`y`はm/s、`z`は
deg/sです。ROS 2 driverは`Twist.angular.z`だけをrad/sからdeg/sへ変換します。
Gimbal速度もROS 2のrad/sからdeg/sへ一度だけ変換し、Lab APIへ渡します。
| `recenter(pitch_speed, yaw_speed)` | 部分対応 | `recenter()` |
| `move(pitch, yaw, ...)` | 部分対応 | 相対角度command |
| `moveto(pitch, yaw, ...)` | 部分対応 | `angle_ctrl()` |
| `suspend()` / `resume()` | 対応 | Lab Gimbal制御 |
| `sub_angle(freq, callback)` | 部分対応 | `(pitch, yaw, None, None)` |
| `unsub_angle()` | 対応 | 購読解除 |

公式Host APIに公開`stop()`はありません。次で停止します。

```python
s1.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
```

## 7. BlasterとLED

| Host API | 状態 | 機体側mapping |
|---|---:|---|
| `blaster.fire(WATER_FIRE, times)` | 対応 | `gun_ctrl.fire_once()` |
| `blaster.fire(INFRARED_FIRE, times)` | 対応 | `ir_blaster_ctrl.fire_once()` |
| `blaster.set_led(brightness, effect)` | 部分対応 | GUN LED on/off |
| `led.set_led(comp, r, g, b, effect, freq)` | 部分対応 | top/bottom armor LED |
| `led.set_gimbal_led(..., led_list, effect)` | 部分対応 | top LEDとsingle LED |

effectやbrightnessの表現力は公式SDKと一致しません。発射commandは`times`回を欠落させず順番に送りますが、UDP到達と物理結果は保証しません。

## 8. CameraとAudio

| API | 状態 | 挙動 |
|---|---:|---|
| `start_video_stream(display, resolution)` | 対応 | App互換stream control、H.264 decoder |
| `read_video_frame(timeout, strategy)` | 対応 | PyAV `VideoFrame` |
| `read_cv2_image(timeout, strategy)` | 対応 | BGR NumPy配列 |
| `stop_video_stream()` | 対応 | stream停止sequence |
| `start_audio_stream()` / `stop_audio_stream()` | 対応 | audio stream制御 |
| `read_audio_frame(timeout)` | 対応 | 48 kHz mono PCM |
| `record_audio(path, seconds, sample_rate)` | 対応 | WAV |
| `take_photo()` | 部分対応 | Lab `media_ctrl.capture()` |

mediaは機体JSON bridgeではなく、LAB-SDK内の独立したApp互換基礎transportを使います。

## 9. ArmorとBattery

| API | 状態 | 値 |
|---|---:|---|
| `armor.set_hit_sensitivity(comp, sensitivity)` | 対応 | Lab controllerへ変換 |
| `armor.sub_hit_event(callback)` | 部分対応 | S1基礎eventを公式tupleへ変換 |
| `armor.sub_ir_event(callback)` | 部分対応 | IR event |
| 対応する`unsub_*()` | 対応 | callback解除 |
| `battery.sub_battery_info(freq, callback)` | 部分対応 | percentは実測。未取得fieldは0 |
| `battery.unsub_battery_info()` | 対応 | callback解除 |

Batteryの0は機体が0を報告したとは限らず、S1経路で電圧・電流・温度を取得できない互換placeholderを含みます。

## 10. VisionとDistanceSensor

公式Host APIの結果callbackは未対応です。

| API | 状態 |
|---|---:|
| `vision.reset()` | 部分対応 |
| `vision.sub_detect_info(...)` | 未対応、`UnsupportedError` |
| `vision.unsub_detect_info(...)` | 未対応 |
| `sensor.sub_distance(...)` | 未対応、`UnsupportedError` |
| `sensor.unsub_distance()` | 未対応 |

機体Lab controllerにenable/disable commandが存在しても、認識結果や距離値を公式callback形状で返す経路がないため、公開Host APIを対応扱いにしません。

## 11. 対象外ハードウェア

次のmoduleはimport互換のため存在しますが、stock S1では動作しません。

- Robotic Arm
- Gripper
- Servo
- Sensor Adaptor
- UART
- AI ModuleのEP機能
- Tello/Drone/Flight

呼び出すと`robomaster.exceptions.SDKException`系の`UnsupportedError`を送出します。

## 12. Telemetryの意味

| Field | 取得元 |
|---|---|
| `x` | `get_position_based_power_on(chassis_forward)` |
| `y` | `get_position_based_power_on(chassis_translation)` |
| `yaw` | `get_attitude(chassis_yaw)` |
| `gimbal_yaw` | `get_axis_angle(gimbal_axis_yaw)` |
| `gimbal_pitch` | `get_axis_angle(gimbal_axis_pitch)` |
| `vx`, `vy` | 連続する実測X/Yと取得時刻の差分 |

取得失敗は`null`、公式callbackでは`None`です。未取得軸をcommand echoや推定値で補いません。

`freq`は1、5、10、20、50 Hzに制限されます。機体の実効周期はgetter、GIL、無線、OS schedulerに依存し、指定値を保証しません。

## 13. Actionと戻り値

LAB-SDKのActionは同期的な互換objectです。

- `wait_for_completed()`はcommand受理状態を返す。
- 成功時は即時に`ACTION_SUCCEEDED`、100%。
- 公式SDKのaction push、途中percent、結果、abort完了を受信しない。
- `True`はHost送信経路への受理であり、controller実行や物理完了ではない。

物理完了が必要なアプリケーションは、利用可能なposition/gimbal telemetryと独自timeoutを組み合わせて判定してください。
