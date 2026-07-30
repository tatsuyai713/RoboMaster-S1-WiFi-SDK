# RoboMaster S1 SOLO Wi-Fi SDK

RoboMaster S1をPCから直接操作する非公式Python SDKです。DJI公式RoboMaster Python SDKに近い`robomaster` facadeを、S1 Windows App互換のAppID/UDP/DUSS経路へmappingします。機体内Labプログラムは使いません。

> [!WARNING]
> DJI公式SDKではありません。最初は車輪を浮かせ、低速で試し、物理弾を抜き、必ず`finally`で停止してください。

## インストール

Python 3.10以降が必要です。

```bash
python -m venv .venv-solo
source .venv-solo/bin/activate
python -m pip install ./SDK
```

GUIとHost microphoneを使う場合:

```bash
python -m pip install "./SDK[app]"
```

`LAB-SDK`も同名の`robomaster` packageを提供します。同一virtualenvへ両方をインストールしないでください。

## 最小例

```python
from robomaster import blaster, robot

s1 = robot.Robot(
    appid="b6359877",
    robot_ip="192.168.23.149",
    local_ip="0.0.0.0",
)
s1.initialize(conn_type="sta", proto_type="udp")
s1.enter_solo()

try:
    s1.chassis.drive_speed(x=0.2, y=0.0, z=0.0, timeout=1.0)
    s1.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=20.0)
    s1.blaster.fire(fire_type=blaster.INFRARED_FIRE, times=1)
finally:
    s1.chassis.stop()
    s1.gimbal.stop()
    s1.close()
```

`initialize()`はApp互換接続を確立します。制御前に`enter_solo()`を呼びます。`conn_type`、`proto_type`、`sn`は公式signature互換用で、transportはS1 App互換UDPに固定です。

リポジトリから直接サンプルを実行:

```bash
PYTHONPATH=.:SDK python SDK/examples/basic_control.py
```

サンプル内のIPとAppIDは実環境に合わせて変更してください。

## 主な機能

- QR/AppID pairingとbroadcast discovery
- 現在sessionから生成するouter envelope、DUSS、CRC、tick、sequence
- Solo enter/keepalive/exit
- Chassis/Gimbal速度、wheel、GUN、LED
- H.264映像、Opus受信、48 kHz mono PCM、WAV録音
- Host microphone/audio fileからS1への音声送信
- Gimbal、odometry、stats、armor telemetry/event
- 解像度、anti-flicker、3D quality、速度、音声、音量、auto-sleep、poweroff
- ROS 2 S1 SOLO backend

完全なpacket captureを固定再生する実装ではありません。

## 対応範囲

| 領域 | 状態 |
|---|---|
| 接続、Solo、終了 | 対応 |
| Chassis速度、wheel、停止 | 対応/部分対応 |
| Chassis距離Action | 未対応 |
| Gimbal速度、停止 | 対応 |
| Gimbal角度、recenter | 未対応 |
| Blaster、LED | 部分対応 |
| Video/Audio | 対応/部分対応 |
| Battery、Armor、Telemetry | 部分対応 |
| Vision、EP拡張hardware、Tello | 対象外 |

未対応APIは成功を装わず、`NotImplementedError`、`False`、または`None`で表します。詳細なmethod、戻り値、callbackは[SOLO SDK API](../docs/sdk-api.md)を参照してください。

## S1固有機能

### Discovery

```python
from robomaster_s1_sdk import discover_robots

for found in discover_robots(timeout=4.0):
    print(found.ip, found.appid, found.state)
```

### QR

```python
from robomaster_s1_sdk import build_wifi_qr_data, save_qr

data = build_wifi_qr_data("SSID", "PASSWORD", "b6359877")
save_qr(data.qr_text, "robomaster_wifi.png")
```

QR画像にはWi-Fi認証情報が含まれます。共有・commitしないでください。

### Settings

`robot.settings`は速度preset/custom値、最大速度、加減速、音声言語、音量、auto-sleep、poweroffを扱います。DJI公式EP SDKではなく、S1 App固有の拡張です。

## GUI

リポジトリ直下で:

```bash
PYTHONPATH=.:SDK python robomaster_s1_sdk_app.py
```

GUIは接続、Chassis/Gimbal、GUN、LED、映像、音声、設定をSDK公開API経由で操作します。

## ROS 2

同梱`robomaster_ros`にはSOLO backendのmodule対応層がありますが、現行clientは公式互換facadeの`initialize()`へ未定義の`enter_solo` keywordを渡します。`s1_solo.launch`は現行SDK契約と不整合のため、検証済み起動手順としては提供しません。連携時はdriverを`initialize()`、`enter_solo()`の順に分け、終了時にstopと`close()`を行う必要があります。

距離Action、Gimbal角度/recenter、IMU、ESC、EP拡張hardwareはSDK側でも未対応です。

## 文書

- [導入ガイド](../docs/getting-started.md)
- [SOLO SDK API](../docs/sdk-api.md)
- [システム構成](../docs/architecture.md)
- [通信仕様](../docs/protocol.md)
- [安全・トラブルシューティング](../docs/troubleshooting.md)
- [開発・検証ガイド](../docs/development.md)
