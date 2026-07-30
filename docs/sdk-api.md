# SOLO SDK API

## 1. Importと互換性

推奨入口はDJI公式SDK風facadeです。

```python
from robomaster import blaster, led, robot
```

S1固有機能は次から利用します。

```python
from robomaster_s1_sdk import Robot, discover_robots
```

SOLO SDKは公式EP transportとのwire互換ではありません。module名と主要なAPI形状を合わせ、実体はS1 Windows App互換UDPへ変換します。

## 2. `Robot`

### 生成

```python
s1 = robot.Robot(
    appid="b6359877",
    robot_ip="192.168.23.149",
    local_ip="0.0.0.0",
    debug=False,
)
```

- `appid`: S1とclaimする8文字AppID。
- `robot_ip`: 空ならbroadcastから解決を試みる。
- `local_ip`: local socketのbind address。
- `debug`: 通信・callback例外を標準出力へ記録する。

### Lifecycle

| API | 状態 | 挙動 |
|---|---:|---|
| `initialize(conn_type="ap", proto_type="udp", sn=None)` | 対応 | AppID claim、control session、receive loop開始 |
| `enter_solo()` | S1拡張 | Solo遷移sequenceとkeepaliveを開始 |
| `exit_solo()` | S1拡張 | neutral化しSolo状態を終了 |
| `close()` | 対応 | Solo退出、thread、socket、media resourceを終了 |
| `reset()` | 部分対応 | Chassis/Gimbal停止とmode reset |
| `reset_robot_mode()` | 部分対応 | 既定modeへ戻す |
| `set_robot_mode(mode)` | 部分対応 | free/lead系をSolo、idle/off系をSolo退出へ集約 |
| `get_robot_mode()` | 部分対応 | Host管理の`free`または`idle` |
| `get_version()` | 未対応 | `NotImplementedError` |
| `get_sn()` | 未対応 | 空文字 |
| `play_sound(sound_id, times=1)` | 未対応 | `NotImplementedError` |
| `play_audio(filename)` | 対応 | Hostで48 kHz mono PCMへ変換しS1へ実時間送信 |
| `poweroff()` | S1拡張 | poweroff sequence送信後に接続を閉じる |

`conn_type`、`proto_type`、`sn`は公式signature互換です。TCP、RNDIS、SN検索へ切り替える引数ではありません。

### Context manager

```python
with Robot(appid="b6359877") as s1:
    s1.initialize(conn_type="sta", proto_type="udp")
    s1.enter_solo()
    try:
        s1.chassis.drive_speed(x=0.1)
    finally:
        s1.chassis.stop()
```

`__enter__`は同じobjectを返しますが、自動接続はしません。`initialize()`と`enter_solo()`を明示します。

### Low-level event

```python
s1.on("gimbal", callback)
s1.off("gimbal", callback)
```

| Event | 値 |
|---|---|
| `gimbal` | 解析済みGimbal telemetry |
| `odometry` | 解析済みodometry telemetry |
| `stats` | Robot stats |
| `armor_damage` | Armor hit情報 |
| `video` | H.264 fragment |
| `audio_rx` | Opus payload |
| `duss` | decodeしたDUSS frame |
| `log` | debug文字列 |

raw eventはS1拡張です。通常はcomponentの`sub_*()`またはCamera APIを使ってください。

## 3. Chassis

| API | 状態 | 挙動 |
|---|---:|---|
| `drive_speed(x=0, y=0, z=0, timeout=None)` | 対応 | m/s、m/s、deg/sをcontrol stateへ変換 |
| `drive_wheels(w1=0, w2=0, w3=0, w4=0, timeout=None)` | 部分対応 | LF、RF、LR、RRを`-1000..1000`へclampしてDUSS送信 |
| `move(x, y, z, xy_speed, z_speed)` | 未対応 | `NotImplementedError` |
| `stop()` | 対応 | neutral control state |
| `forward/backward/left/right()` | S1拡張 | 定義済み方向state |
| `sub_position(cs, freq, callback)` | 部分対応 | `(x, y, heading)` |
| `sub_velocity(freq, callback)` | 部分対応 | 解析済み値を6要素tupleへ投影 |
| `sub_attitude(freq, callback)` | 部分対応 | `(yaw, 0.0, 0.0)` |
| `sub_status(freq, callback)` | 部分対応 | S1 stats object |
| 対応する`unsub_*()` | 対応 | 登録callbackを解除 |
| `start_calibration()` | S1拡張 | Chassis校正開始command |
| `enter_calibration_measurement()` | S1拡張 | 校正測定command |

`drive_speed()`は次の速度指令、`stop()`、または指定timeoutまで継続します。`move()`の距離値を速度として代用しません。

`sub_*()`の`freq`はS1側の送信周期を変更しません。callbackが`None`なら`False`です。

## 4. Gimbal

| API | 状態 | 挙動 |
|---|---:|---|
| `drive_speed(pitch_speed=30, yaw_speed=30)` | 対応 | deg/sを正規化し保持controlへ設定 |
| `move()` / `moveto()` | 未対応 | `NotImplementedError` |
| `recenter()` | 未対応 | `NotImplementedError` |
| `suspend()` / `resume()` | 未対応 | `NotImplementedError` |
| `sub_angle(freq, callback)` | 部分対応 | 解析済みS1 Gimbal値 |
| `unsub_angle()` | 対応 | callback解除 |
| `stop()` | S1拡張 | Gimbal neutral |
| `up/down/left/right(speed)` | S1拡張 | 方向helper |
| `set_control_sensitivity(pitch, yaw)` | S1拡張 | 方向helperのscale |
| `calibrate()` | S1拡張 | 校正commandを送る即時Action |

## 5. BlasterとLED

```python
s1.blaster.fire(fire_type=blaster.INFRARED_FIRE, times=1)
s1.led.set_led(comp=led.COMP_ALL, r=0, g=64, b=255)
```

| API | 状態 | 挙動 |
|---|---:|---|
| `blaster.fire("ir", times)` | 対応 | LED/IR GUN pulse |
| `blaster.fire("water", times)` | 部分対応 | physical GUN mode |
| `blaster.set_type("led" | "physical")` | S1拡張 | 次回発射設定 |
| `blaster.set_led(brightness, effect)` | 部分対応 | S1のglobal RGB/on-offへ縮退 |
| `led.set_led(...)` | 部分対応 | component/effect/freqをglobal制御へ縮退 |
| `led.set_gimbal_led(...)` | 部分対応 | 同じglobal RGB mapping |
| `led.set_color(r, g, b)` | S1拡張 | global RGB |
| `led.off()` | S1拡張 | global LED off |

物理発射前に弾を抜き、機体の向きと周囲を確認してください。戻り値は命令送信を表し、発射結果を検出しません。

## 6. Camera

### Video

```python
s1.camera.start_video_stream(display=False, resolution="720p")
frame = s1.camera.read_video_frame(timeout=2.0, strategy="newest")
image = s1.camera.read_cv2_image(timeout=2.0, strategy="newest")
s1.camera.stop_video_stream()
```

| API | 戻り値 |
|---|---|
| `start_video_stream(display, resolution)` | decoderを開始して`True` |
| `read_video_frame(timeout, strategy)` | PyAV `VideoFrame`または`None` |
| `read_cv2_image(timeout, strategy)` | BGR NumPy配列または`None` |
| `read_h264_chunk(timeout, strategy)` | decode前H.264 bytesまたは`None` |
| `stop_video_stream()` | Host decoderを停止して`True` |
| `set_resolution("720p" | "1080p")` | S1解像度設定 |
| `set_antiflicker(50 | 60)` | S1 anti-flicker設定 |
| `set_3d_quality("low" | "medium" | "high")` | S1 3D quality設定 |
| `take_photo()` | 未対応、`NotImplementedError` |
| `format_sd_card()` | SD card初期化command。全データ消去に注意 |

`display`は公式signature互換です。SDK coreは独自windowを開かず、取得frameを利用者へ返します。

### Audio receive

```python
s1.camera.start_audio_stream()
pcm = s1.camera.read_audio_frame(timeout=1.0)
s1.camera.record_audio("s1.wav", seconds=5, sample_rate=48000)
s1.camera.stop_audio_stream()
```

- `read_audio_opus()`はcompressed Opus packet。
- `read_audio_frame()`は48 kHz、mono、signed 16-bit PCM。
- `record_audio()`はWAVへ保存し、1つ以上書けた場合に`True`。
- `stop_audio_stream()`はHost側状態を止めます。独立した実機RX停止commandはありません。

## 7. HostからS1への音声

`robot.audio`はS1拡張です。

| API | 用途 |
|---|---|
| `start_tx()` / `stop_tx()` | 音声送信session |
| `send_pcm_block(pcm)` | 48 kHz mono PCM block送信 |
| `start_microphone()` / `stop_microphone()` | Host microphoneの実時間送信 |
| `play_file(filename)` | media fileをdecodeして実時間送信 |

microphone callbackは有界queueへ書き、ネットワーク処理でaudio device callbackをblockしない構成です。

## 8. BatteryとArmor

| API | 状態 | 値 |
|---|---:|---|
| `battery.get_battery()` | 部分対応 | 最後のpercent、未取得なら`None` |
| `battery.sub_battery_info(freq, callback)` | 部分対応 | decodeできた時だけ公式風tuple |
| `battery.unsub_battery_info()` | 対応 | callback解除 |
| `armor.sub_hit_event(callback)` | 対応 | S1 damage eventを公式形状へ変換 |
| `armor.sub_ir_event(callback)` | 部分対応 | damage eventからIRを抽出 |
| 対応する`unsub_*()` | 対応 | callback解除 |
| `armor.set_hit_sensitivity()` | 未対応 | `NotImplementedError` |

## 9. Settings

`robot.settings`はS1 App固有APIです。

| API | 設定 |
|---|---|
| `set_speed_preset("slow" | "medium" | "fast" | "custom")` | 速度preset |
| `set_custom_speed(**values)` | custom speed fields |
| `set_max_speed(forward, backward, lateral)` | 最大速度 |
| `set_acceleration(starting, braking, lateral_starting, lateral_braking)` | 加減速 |
| `set_voice_language(...)` / `set_voice_language_id(...)` | 音声言語 |
| `set_volume(0..80)` | 音量 |
| `set_auto_sleep(enabled, seconds)` / `query_auto_sleep()` | 自動sleep |
| `poweroff()` | 電源off |

query responseをhigh-level objectへ変換する機能は限定的です。設定commandが送信できたことと、機体が設定を永続化したことは別です。

## 10. Actionと例外

- `NotImplementedError`: SOLO transportへ正しい実機commandをmappingできていない。
- `False`: 引数やcallbackが不足した、または送信開始を受理できなかった。
- `None`: telemetry/mediaを未取得またはtimeout。
- 即時Action: commandを送信経路へ受け付けた。実機の進捗・物理完了は追跡しない。

公式SDK向けコードを移植する際は、methodの存在だけで対応判定せず、この文書の状態欄を確認してください。
