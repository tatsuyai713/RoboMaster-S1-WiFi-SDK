# RoboMaster S1 公式Host API互換リファレンス

## APIの二層構造

このプロジェクトには、混同してはいけない二種類のAPIがあります。

1. **HostアプリケーションAPI**
   - PC側で`from robomaster import robot`として使用します。
   - [`dji-sdk/RoboMaster-SDK`](https://github.com/dji-sdk/RoboMaster-SDK)と同じ
     module、class、method、引数を使用します。
   - `robomaster_s1_lab_app.py`の通常操作もこのAPIだけを使用します。
2. **実機Lab API**
   - S1のLab runtime内で実行するPythonだけが使用します。
   - `chassis_ctrl`、`gimbal_ctrl`、`gun_ctrl`、`vision_ctrl`などの
     controller objectを使用します。
   - `lab/robomaster_s1_lab_control_bridge.py`がHost API要求をこのAPIへ変換します。

同じ走行指示でも、APIは次のように異なります。

```python
# Host PC: 公式RoboMaster SDK API
ep_robot.chassis.drive_speed(x=0.5, y=0.0, z=30.0)

# S1実機Lab runtime: 公式Lab API
chassis_ctrl.move_with_speed(0.5, 0.0, 30.0)
```

公式Host SDKの`Chassis`に`move_with_speed()`はありません。そのためLAB-SDKの
Host公開APIからも削除しています。

## 基本的なHostコード

```python
from robomaster import robot

ep_robot = robot.Robot()
ep_robot.initialize(conn_type="ap")

ep_robot.chassis.drive_speed(x=0.5, y=0.0, z=0.0)
ep_robot.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=30.0)

# 速度を0へ設定して停止
ep_robot.chassis.drive_speed(x=0.0, y=0.0, z=0.0)
ep_robot.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
ep_robot.close()
```

Labへの遷移、DSP upload、実行、停止、退出は公式Host SDKに存在しないため、
`robomaster_lab_sdk.gui`側の管理機能として扱います。通常の機体操作APIとは分離します。

`robomaster_s1_lab_app.py`のtelemetry表示は、LAB-SDK内部のraw packet callbackを直接使いません。
公式Host SDKと同じ次の購読APIを`freq=50`で使用します。

```python
ep_robot.chassis.sub_position(cs=1, freq=50, callback=on_position)
ep_robot.chassis.sub_velocity(freq=50, callback=on_velocity)
ep_robot.chassis.sub_attitude(freq=50, callback=on_attitude)
ep_robot.gimbal.sub_angle(freq=50, callback=on_gimbal_angle)
```

映像もAPPから内部H.264 eventを直接購読せず、公式Camera APIを使用します。

```python
ep_robot.camera.start_video_stream(display=False, resolution="720p")
frame = ep_robot.camera.read_video_frame(timeout=0.2, strategy="newest")
# OpenCV/NumPy imageが必要な場合:
image = ep_robot.camera.read_cv2_image(timeout=0.2, strategy="newest")
ep_robot.camera.stop_video_stream()
```

raw H.264受信とPyAV decodeはLAB-SDKのCamera実装内部に隠蔽されます。
GUI表示はNumPyを必須にしない`read_video_frame()`を使用します。
映像開始・停止は公式`ProtoStreamCtrl`と同じ`0x3f/0xd2` sequenceを使用します。
Windows App sessionでは映像が制御UDPへ多重化されるため、受信側は映像channelのみを
選別し、readableなUDP datagramを一括してdrainします。完成画像queueは最新1枚だけを
保持し、GUI描画遅延を蓄積しません。

## 対応状態

- **対応**: 公式と同じmethod名・引数で呼び出せ、実機Lab APIまたはS1 Wi-Fi機能へ変換します。
- **部分対応**: 呼び出し形状は公式互換ですが、取得field、進捗、完了通知の一部を再現できません。
- **未対応**: 公式名は存在しますが、現在のbackendでは`UnsupportedError`を送出します。
- **Lab拡張**: uploadやLab起動など、公式Host SDK外の管理機能です。

## Robot

| 公式Host API | 用途 | LAB-SDKでの状態 |
|---|---|---|
| `Robot()` | Robot objectを生成 | 対応 |
| `initialize(conn_type="ap", proto_type="udp", sn=None)` | 実機へ接続 | 対応。接続だけを行い、Labを自動起動しない |
| `close()` | SDK resourceを閉じる | 対応 |
| `reset()` | component停止とmode初期化 | 部分対応 |
| `reset_robot_mode()` | 既定modeへ戻す | 対応 |
| `set_robot_mode(mode=GIMBAL_LEAD)` | Gimbal Lead、Chassis Lead、Freeの切替 | `robot_ctrl.set_mode()`へ変換 |
| `get_robot_mode()` | 現在modeを取得 | Host管理値を返す |
| `get_version()` | Firmware version取得 | 未対応 |
| `get_sn()` | Serial number取得 | 未対応 |
| `play_sound(sound_id, times=1)` | 内蔵音声を再生 | `media_ctrl.play_sound()`へ変換 |
| `play_audio(filename)` | Host音声fileを再生 | S1 Wi-Fi audio経路で部分対応 |
| `get_module(name)` | componentを取得 | 対応componentを返す |
| `is_initialized` | 接続状態 | 対応 |
| `ip` | 実機IP address | 対応 |

公式component propertyの`chassis`、`gimbal`、`blaster`、`led`、`vision`、
`battery`、`camera`、`armor`、`sensor`を用意しています。

## Chassis

公式Host SDKには`Chassis.move_with_speed()`、`Chassis.rotate_with_speed()`、
`Chassis.move_with_time()`、`Chassis.set_rotate_speed()`はありません。
これらは実機側Lab APIの名前です。

| 公式Host API | 引数・用途 | 実機側への変換と状態 |
|---|---|---|
| `drive_speed(x=0.0, y=0.0, z=0.0, timeout=None)` | `x`:前後m/s、`y`:左右m/s、`z`:旋回deg/s | `chassis_ctrl.move_with_speed(x,y,z)`、対応 |
| `drive_wheels(w1=0, w2=0, w3=0, w4=0, timeout=None)` | LF、RF、LR、RRのwheel RPM | `chassis_ctrl.set_wheel_speed()`、対応 |
| `stop()` | chassisの全動作を停止 | `chassis_ctrl.stop()`、対応 |
| `stick_overlay(fusion_mode=0)` | Stick overlay切替 | Labのenable/disableへ変換 |
| `set_pwm_value(pwm1=None, ..., pwm6=None)` | PWM出力率 | 指定portごとに`chassis_ctrl.set_pwm_value()` |
| `set_pwm_freq(pwm1=None, ..., pwm6=None)` | PWM周波数 | 未対応 |
| `move(x=0, y=0, z=0, xy_speed=0.5, z_speed=30)` | 相対距離m・相対角度degのAction | Labの距離・角度commandへ変換、部分対応 |
| `sub_position(cs=0, freq=5, callback=None, ...)` | `(x,y,z)` callback | 実測x、y、Z軸回転位置を返す |
| `sub_velocity(freq=5, callback=None, ...)` | 速度callback | 実測位置差分からvx、vyを計算、部分対応 |
| `sub_attitude(freq=5, callback=None, ...)` | `(yaw,pitch,roll)` callback | yawのみ実測、未取得軸は`None` |
| `sub_status(...)` | chassis状態 | 未対応 |
| `sub_imu(...)` | IMU | 未対応 |
| `sub_mode(...)` | chassis mode | 未対応 |
| `sub_esc(...)` | ESC | 未対応 |
| 対応する`unsub_*()` | 購読解除 | 対応済み購読について対応 |

`timeout`を省略した場合、次の速度指示まで速度設定を維持します。`timeout`指定時だけ
Host timerが0速度を送ります。

## Gimbal

| 公式Host API | 引数・用途 | 実機側への変換と状態 |
|---|---|---|
| `drive_speed(pitch_speed=30.0, yaw_speed=30.0)` | Pitch/Yaw連続速度deg/s | `gimbal_ctrl.rotate_with_speed(yaw,pitch)`、対応 |
| `recenter(pitch_speed=60, yaw_speed=60)` | 中央へ戻す | `gimbal_ctrl.recenter()`、部分Action |
| `move(pitch=0, yaw=0, pitch_speed=30, yaw_speed=30)` | 相対角度移動 | Lab角度command、部分Action |
| `moveto(pitch=0, yaw=0, pitch_speed=30, yaw_speed=30)` | 絶対角度移動 | `gimbal_ctrl.angle_ctrl()`、部分Action |
| `suspend()` / `resume()` | Gimbal制御の中断・再開 | 対応 |
| `sub_angle(freq=5, callback=None, ...)` | `(pitch,yaw,pitch_ground,yaw_ground)` | Pitch/Yaw実測。Ground角は`None` |
| `unsub_angle()` | 角度購読解除 | 対応 |

公式Host SDKに`Gimbal.stop()`はありません。連続動作の停止には次を使用します。

```python
ep_robot.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
```

## Blaster

| 公式Host API | 引数・用途 | 実機側への変換と状態 |
|---|---|---|
| `fire(fire_type=WATER_FIRE, times=1)` | 物理弾またはIR発射 | `gun_ctrl.fire_once()` / `ir_blaster_ctrl.fire_once()` |
| `set_led(brightness=255, effect=LED_ON)` | 軌跡LED | Lab LEDのon/offへ変換。明るさ表現は部分対応 |

各発射要求は欠落させず、順序付きの単発UDP commandとして扱います。

## LED

| 公式Host API | 引数・用途 | 実機側への変換と状態 |
|---|---|---|
| `set_led(comp=COMP_ALL, r=0, g=0, b=0, effect=EFFECT_ON, freq=1)` | Component、RGB、effect、点滅周波数 | S1 top/bottom armor LED、対応 |
| `set_gimbal_led(comp=COMP_TOP_ALL, r=255, g=255, b=255, led_list=[0,1,2,3], effect=EFFECT_ON)` | Gimbal個別LED | Lab top LEDと`set_single_led()`、部分対応 |

`turn_off`、`set_flash`、`set_single_led`は実機Lab APIであり、Hostの`Led`公開methodには含めません。

## Camera

| 公式Host API | 用途 | 状態 |
|---|---|---|
| `start_video_stream(display=True, resolution="720p")` | H.264映像開始 | 対応 |
| `stop_video_stream()` | 映像停止 | 対応 |
| `read_video_frame(...)` / `read_cv2_image(...)` | Decode画像取得 | PyAV decoderで対応 |
| `start_audio_stream()` / `stop_audio_stream()` | Audio stream制御 | 対応 |
| `read_audio_frame(timeout=1)` | PCM audio取得 | 対応 |
| `record_audio(save_file="output.wav", seconds=5, sample_rate=48000)` | WAV録音 | 対応 |
| `take_photo()` | 静止画撮影 | `media_ctrl.capture()`、部分対応 |

## Armor

| 公式Host API | 用途 | 状態 |
|---|---|---|
| `set_hit_sensitivity(comp=COMP_ALL, sensitivity=5)` | Hit感度設定 | `armor_ctrl.set_hit_sensitivity()` |
| `sub_hit_event(callback=None, ...)` | 物理/IR hit event | S1 eventを公式callback形状へ変換、部分対応 |
| `sub_ir_event(callback=None, ...)` | IR hit event | 部分対応 |
| `unsub_hit_event()` / `unsub_ir_event()` | Callback解除 | 対応 |

## Battery

| 公式Host API | 用途 | 状態 |
|---|---|---|
| `sub_battery_info(freq=5, callback=None, ...)` | Battery callback | Percentを実測。取得不能な電圧・温度・電流は0 |
| `unsub_battery_info()` | Callback解除 | 対応 |

## Vision

| 公式Host API | 用途 | 状態 |
|---|---|---|
| `reset()` | Vision状態初期化 | 部分対応 |
| `sub_detect_info(name, color=None, callback=None, ...)` | 認識結果購読 | 現在は未対応 |
| `unsub_detect_info(name)` | 認識結果購読解除 | 現在は未対応 |

実機Labには`vision_ctrl.enable_detection()`などがありますが、公式Host `Vision`の
個別公開methodではありません。将来`sub_detect_info()`を実装するときの内部処理としてのみ使用します。

## DistanceSensor

| 公式Host API | 用途 | 状態 |
|---|---|---|
| `sub_distance(freq=5, callback=None, ...)` | ToF距離購読 | 現在は未対応 |
| `unsub_distance()` | 購読解除 | 現在は未対応 |

`ir_distance_sensor_ctrl.enable_measure(sensor_id)`は実機Lab APIであり、
公式Host `DistanceSensor`の公開methodではありません。

## Actionの制約

公式の`move()`、`recenter()`、`moveto()`は、通常は実機push messageから進捗と完了を
受け取るActionを返します。Lab bridgeはcommand受付を確認できますが、公式の全進捗eventを
再現できません。そのため同じ形状のAction objectを返しますが、完了判定は部分対応です。

## S1の対象範囲

この資料はRoboMaster S1を対象にしています。Robotic Arm、Gripper、Servo、
Sensor Adaptor、UARTなどのEP専用hardwareはimport互換のためmoduleを用意していますが、
S1 backendでは実装しません。Tello/Drone APIも対象外です。

## 検証元

- 公式Host SDK:
  <https://github.com/dji-sdk/RoboMaster-SDK>
- DJI S1 Lab Programming Guide:
  <https://www.dji.com/robomaster-s1/programming-guide>
- 実機Lab controller command照合:
  <https://github.com/Robomaster-S1-Python-Examples/ROBOMASTER-S1-Python-Examples/blob/master/Robomaster%20S1%20Python%20Commands.py>
