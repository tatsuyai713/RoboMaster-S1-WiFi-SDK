# 導入ガイド

## 1. 事前に準備するもの

- RoboMaster S1本体、十分に充電したバッテリー
- Python 3.10以降を実行できるPC
- PCとS1を接続するWi-Fi
- S1を持ち上げる台、または周囲に十分な停止距離がある試験場所
- 使用するAppID。既定例では`b6359877`

物理GUNを使わない試験でも、必ず弾を抜いてください。初回は車輪が床に触れない状態で、接続、停止、切断の順に確認します。

## 2. ネットワーク方式

本SDKは公式EP SDKのTCP/UDP transportではなく、S1のWindows App互換経路を使います。

### 既存Wi-Fiへ参加させる

1. PCを対象Wi-Fiへ接続する。
2. 統合GUIまたは`robomaster_s1_sdk.build_wifi_qr_data()`でSSID、パスワード、AppIDを含むQRを作る。
3. S1のRoboMaster App接続操作からQRを読み取らせる。
4. S1とPCが同一セグメントに入り、相互UDP通信できることを確認する。

QRにはWi-Fi認証情報が含まれます。生成画像を共有・コミットしないでください。

### IPアドレスを確認する

S1のbroadcast discoveryを使えます。

```python
from robomaster_s1_sdk import discover_robots

for found in discover_robots(timeout=4.0):
    print(found.ip, found.appid, found.state)
```

Windows FirewallやAPのclient isolationが有効だと、broadcastが届かないことがあります。その場合でもIPが分かっていれば`robot_ip`へ明示できます。

## 3. SDKを選択する

次のどちらか一方を選びます。

- 映像、音声、S1設定、直接速度制御を簡潔に使う: SOLO `SDK/`
- 距離・角度命令や機体内Lab APIを使う: `LAB-SDK/`

両方が`robomaster`パッケージを持つため、virtualenvを分けます。

```bash
python -m venv .venv-solo
python -m venv .venv-lab
```

Windows PowerShell:

```powershell
py -3.10 -m venv .venv-solo
py -3.10 -m venv .venv-lab
```

## 4. SOLO SDKを動かす

### インストール

macOS/Linux:

```bash
source .venv-solo/bin/activate
python -m pip install --upgrade pip
python -m pip install ./SDK
```

Windows PowerShell:

```powershell
.\.venv-solo\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install .\SDK
```

GUIとHost microphoneを使う場合:

```bash
python -m pip install "./SDK[app]"
```

### 最初の接続

```python
import time
from robomaster import robot

s1 = robot.Robot(
    appid="b6359877",
    robot_ip="192.168.23.149",
    local_ip="0.0.0.0",
)
s1.initialize(conn_type="sta", proto_type="udp")
s1.enter_solo()

try:
    s1.chassis.drive_speed(x=0.1, y=0.0, z=0.0)
    time.sleep(0.5)
finally:
    s1.chassis.stop()
    s1.gimbal.stop()
    s1.close()
```

`conn_type`と`proto_type`は公式APIとのsignature互換用です。実際のtransportはS1 App互換UDPです。`initialize()`だけではSolo制御状態へ入らないため、`enter_solo()`が必要です。

リポジトリからサンプルを直接動かす場合:

```bash
PYTHONPATH=.:SDK python SDK/examples/basic_control.py
```

サンプル内のIPとAppIDは実環境に合わせて変更してください。

## 5. LAB-SDKを動かす

### インストール

```bash
source .venv-lab/bin/activate
python -m pip install --upgrade pip
python -m pip install ./LAB-SDK
```

音声出力などのoptional dependencyを使う場合:

```bash
python -m pip install "./LAB-SDK[media]"
```

### 最初の接続とLab起動

```python
from robomaster import robot

s1 = robot.Robot(
    appid="b6359877",
    robot_ip="192.168.23.149",
)

s1.initialize(conn_type="sta", proto_type="udp")
s1.enter_lab()
s1.upload_lab_bridge()
s1.start_lab_program()
s1.start_lab_bridge()

try:
    action = s1.chassis.move(x=0.2, y=0.0, z=0.0, xy_speed=0.2)
    if not action.wait_for_completed(timeout=2.0):
        raise RuntimeError("command was not accepted")
finally:
    s1.chassis.stop()
    s1.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
    s1.stop_lab_bridge()
    s1.stop_lab_program()
    s1.close()
```

LAB-SDKの`initialize()`は接続だけです。次の4呼び出しを省略すると、機体内controllerへ指令は届きません。

1. `enter_lab()`
2. `upload_lab_bridge()`
3. `start_lab_program()`
4. `start_lab_bridge()`

詳細な状態と再起動方法は[Labライフサイクル](lab-lifecycle.md)を参照してください。

## 6. Telemetryを読む

### SOLO

```python
s1.chassis.sub_position(
    cs=0,
    freq=5,
    callback=lambda value: print("position", value),
)
s1.gimbal.sub_angle(
    freq=5,
    callback=lambda value: print("gimbal", value),
)
```

SOLOの`freq`は受信元の送信周期を変更しません。解析済みのS1 telemetryが届いた時にcallbackされます。

### LAB

```python
s1.chassis.sub_position(
    cs=1,
    freq=10,
    callback=lambda value: print("position", value),
)
s1.chassis.sub_velocity(
    freq=10,
    callback=lambda value: print("velocity", value),
)
```

LABでは、機体内getterを購読周波数に合わせて取得し、Host側で公式tuple形状へ変換します。取得不能な軸は`None`です。

## 7. 映像を読む

```python
s1.camera.start_video_stream(display=False, resolution="720p")
try:
    image = s1.camera.read_cv2_image(timeout=2.0, strategy="newest")
    if image is None:
        raise TimeoutError("video frame was not received")
finally:
    s1.camera.stop_video_stream()
```

`read_video_frame()`はPyAVの`VideoFrame`、`read_cv2_image()`はBGR形式のNumPy配列を返します。`strategy="newest"`は古い完成フレームを捨て、表示遅延を抑えます。

## 8. 終了処理

- Chassisは`stop()`する。
- SOLO Gimbalは`stop()`、LAB Gimbalは`drive_speed(0, 0)`する。
- streamを停止する。
- LABではHost bridge、機体programの順に停止する。
- 最後に`close()`する。

`close()`にも停止処理がありますが、アプリケーション側でも`finally`で明示します。プロセス強制終了、ネットワーク断、PC suspend時には`finally`が実行されない場合があるため、物理的な停止手段を常に確保してください。

## 9. 次に読む

- SOLOの全API: [SOLO SDK API](sdk-api.md)
- LABの全API: [LAB-SDK API](lab-sdk-api.md)
- 起動しない場合: [安全・トラブルシューティング](troubleshooting.md)
- 内部構造を変更する場合: [システム構成](architecture.md)と[開発・検証ガイド](development.md)
