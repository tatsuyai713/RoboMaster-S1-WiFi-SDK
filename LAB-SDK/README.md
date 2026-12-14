# RoboMaster S1 LAB-SDK

PC上のDJI公式RoboMaster Python SDK風APIを、S1機体内のLab controller APIへ変換する非公式SDKです。PCと機体内DSPの間はJSON/UDP bridge、DSP転送にはFTP、Lab状態管理にはApp互換DUSSを使用します。

> [!WARNING]
> DJI公式SDKではありません。UDP/FTPに暗号化・認証・再送保証はありません。信頼できる閉じたLANで、車輪を浮かせ、物理弾を抜いて試してください。

## 必要環境

- Host Python 3.10以降
- S1機体内へ埋め込むsourceはPython 3.6互換
- S1とHostが相互通信できるWi-Fi
- FTP `21`、UDP `40923`、`40924`を許可するFirewall

## インストール

```bash
python -m venv .venv-lab
source .venv-lab/bin/activate
python -m pip install ./LAB-SDK
```

optional media dependency:

```bash
python -m pip install "./LAB-SDK[media]"
```

LAB-SDKはSOLO `SDK/`へ依存せず、AppID、DUSS、media用の基礎transportを自身に含みます。両方が同名の`robomaster` packageを持つため、同一virtualenvへ同時にインストールしないでください。

## 本体ボタンから起動する

配布ファイル `lab/programs/LabBridge.dsp` は制御UDP 40923、テレメトリUDP 42024を使います。Pythonから使う場合は `Robot(telemetry_port=42024)` を指定します。

初回は [Windows・Linuxの導入手順](../README.md) に従ってLABアプリを起動し、**Connect → Register Autonomous** を選択します。確認画面で承認すると、Program欄で選択したプログラム（ブリッジの場合は LabBridge.dsp）が既存の自律プログラムに代わって本体ボタンに割り当てられます。

次回からは **Connect → 本体ボタン → Start Bridge** で接続します。登録時と同じControl UDPとTelemetry UDPを指定してください。

| Python API | 呼び出すタイミング |
|---|---|
| `s1.register_autonomous_bridge()` | 初回や設定変更時に接続後1回だけ実行。上書き確認なしで転送・照合・登録を行い、MD5を返す |
| `s1.start_lab_bridge(externally_started=True)` | 本体ボタンで起動した後に実行。タイムアウト時に機体プログラムの停止要求を送らない |
| `s1.stop_lab_bridge()` | PC側の通信を終了するときに実行 |

登録応答と実際の起動は別々に確認します。[接続例と検証範囲](../README.md)も参照してください。

## 通常のLAB起動例

```python
from robomaster import robot

s1 = robot.Robot(appid="b6359877", robot_ip="192.168.23.149")
s1.initialize(conn_type="sta", proto_type="udp")
s1.enter_lab()
s1.upload_lab_bridge()
s1.start_lab_program()
s1.start_lab_bridge()

try:
    s1.chassis.drive_speed(x=0.2, y=0.0, z=0.0, timeout=1.0)
    s1.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=20.0)
finally:
    s1.chassis.stop()
    s1.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
    s1.stop_lab_bridge()
    s1.stop_lab_program()
    s1.close()
```

`initialize()`は接続だけを行います。Lab遷移、DSP upload、機体program、Host bridgeの4段階は自動実行されません。各状態、再start、失敗時の扱いは[Labライフサイクル](../docs/lab-lifecycle.md)を参照してください。

リポジトリからサンプルを実行:

```bash
PYTHONPATH=.:LAB-SDK python LAB-SDK/examples/basic_lab_control.py
```

## 実行経路

```mermaid
flowchart LR
    A[Host robomaster API] --> B[LabBridge TX]
    B -->|JSON UDP 40923| C[機体DSP]
    C --> D[allowlist済みS1 Lab controller]
    D --> C
    C -->|telemetry UDP 40924| E[LabBridge RX]
    E --> F[sub_* callback]
```

機体側は任意のmodule/methodをネットワークから実行せず、固定mappingに登録されたstock S1 Lab APIだけを呼びます。

## 対応範囲

| 領域 | 状態 |
|---|---|
| 接続、Lab mode、DSP、bridge | 対応 |
| Chassis速度、wheel、停止 | 対応 |
| Chassis距離・角度Action | 部分対応 |
| Gimbal速度、角度、recenter | 対応/部分対応 |
| Blaster、LED | 対応/部分対応 |
| H.264映像、Opus/PCM音声 | 対応/部分対応 |
| Position、velocity、attitude、Gimbal angle | 実測値で部分対応 |
| Vision/ToF結果callback | 未対応 |
| EP/Tello拡張hardware | import互換、実機未対応 |

Actionの完了はcommand受理を表し、実機progressや物理完了を追跡しません。全method、callback tuple、例外は[LAB-SDK API](../docs/lab-sdk-api.md)を参照してください。

## Telemetry

機体DSPはChassis X/Y/yawとGimbal pitch/yawをLab getterから読みます。`vx`/`vy`は連続する実測X/Yの差分です。取得できない値は`null`、公式callbackでは`None`です。

```python
s1.chassis.sub_position(cs=1, freq=10, callback=print)
s1.chassis.sub_velocity(freq=10, callback=print)
s1.chassis.sub_attitude(freq=10, callback=print)
s1.gimbal.sub_angle(freq=10, callback=print)
```

周波数は1、5、10、20、50 Hzです。指定値は目標上限で、getter、GIL、無線、schedulerにより実効値は低下します。

## DSP生成

機体側templateまたはportを変更した場合:

```bash
python LAB-SDK/tools/build_lab_dsp.py
```

既定では`lab/robomaster_s1_lab_control_bridge.dsp`、対応する`.py`、package同梱DSPを更新します。

```bash
python LAB-SDK/tools/build_lab_dsp.py /tmp/custom_bridge.dsp \
  --control-port 40923 \
  --telemetry-port 40924
```

正規生成元は`LAB-SDK/robomaster_lab_sdk/templates/lab_control_bridge.py`です。

## GUI

```bash
PYTHONPATH=.:LAB-SDK python robomaster_s1_lab_app.py
```

通常の起動順は **Connect → Enter Lab → Upload → Start → Start Bridge** です。UploadとRegister AutonomousはProgram欄の選択内容を送信します。一覧には `lab/programs/` 内のDSPだけが表示されます。LabBridge.dspも同じ手順で編集・削除できます。

## ROS 2

ROS 2ドライバの導入と対応状況は [robomaster_ros](https://github.com/tatsuyai713/robomaster_ros) を参照してください。LAB-SDKの `initialize()` は接続のみを行います。

stock S1にないspeaker、arm、gripper、servo、ToF/UART結果などはLAB-SDK側でも未対応です。

## 文書

- [導入ガイド](../docs/getting-started.md)
- [Labライフサイクル](../docs/lab-lifecycle.md)
- [LAB-SDK API](../docs/lab-sdk-api.md)
- [システム構成](../docs/architecture.md)
- [通信仕様](../docs/protocol.md)
- [安全・トラブルシューティング](../docs/troubleshooting.md)
- [開発・検証ガイド](../docs/development.md)
