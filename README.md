# RoboMaster S1 Wi-Fi SDK

RoboMaster S1をPythonから操作するための、非公式のWi-Fi SDKです。用途に応じて、PCから機体へ直接送信する`SDK`と、機体内Labプログラムを介して操作する`LAB-SDK`を選択できます。両方ともDJI公式RoboMaster Python SDKに近い`robomaster` APIを提供します。

> [!WARNING]
> 本プロジェクトはDJI公式SDKではありません。移動体・発射装置・未認証のUDP/FTP通信を扱います。最初は車輪を浮かせ、低速で試し、物理弾を抜き、信頼できる閉じたLANだけで使用してください。

## 最初に読む文書

初見の場合は、次の順に読むと全体を把握できます。

1. [導入ガイド](docs/getting-started.md) — 準備、SDK選択、接続、最初の操作
2. [システム構成](docs/architecture.md) — 2つのSDKと通信経路
3. [SOLO SDK API](docs/sdk-api.md) または [LAB-SDK API](docs/lab-sdk-api.md)
4. [安全・トラブルシューティング](docs/troubleshooting.md)

全資料の索引は[ドキュメント案内](docs/README.md)にあります。

## SDKの選び方

| 項目 | SOLO `SDK/` | `LAB-SDK/` |
|---|---|---|
| 実行場所 | PC | PCとS1機体内Lab runtime |
| 制御経路 | Windows App互換UDP/DUSSを直接送信 | PCのJSON/UDPを機体内ブリッジがLab APIへ変換 |
| 主な長所 | 構成が短い、映像・音声・S1設定、直接速度制御 | 距離・角度操作、公式SDK風APIの範囲が広い |
| 主な制約 | 距離Action、ジンバル角度Actionは未対応 | Lab遷移、FTP転送、DSP起動が必要 |
| 推奨用途 | GUI、遠隔操作、メディア、通信実験 | Lab APIを使う制御、ROS 2のS1 Lab backend |

両パッケージは同じ`robomaster` import名を提供します。同一Python環境へ同時にインストールせず、別々のvirtualenvを使用してください。

## 必要環境

- PC側Python 3.10以降
- RoboMaster S1とPCが相互通信できるWi-Fi
- SOLO: UDP `56789`、`45678`、`10607`、必要に応じて`40921`、`40922`
- LAB: 上記に加えてFTP `21`、UDP `40923`、`40924`
- 映像・音声を使う場合はPyAVと対応するOSデバイス

## クイックスタート

### SOLO SDK

```bash
python -m venv .venv-solo
source .venv-solo/bin/activate
python -m pip install ./SDK
```

```python
from robomaster import robot

s1 = robot.Robot(appid="b6359877", robot_ip="192.168.23.149")
s1.initialize(conn_type="sta", proto_type="udp")
s1.enter_solo()
try:
    s1.chassis.drive_speed(x=0.2, y=0.0, z=0.0, timeout=1.0)
finally:
    s1.chassis.stop()
    s1.close()
```

詳細は[SOLO SDK README](SDK/README.md)と[SOLO SDK API](docs/sdk-api.md)を参照してください。

### LAB-SDK

```bash
python -m venv .venv-lab
source .venv-lab/bin/activate
python -m pip install ./LAB-SDK
```

```python
from robomaster import robot

s1 = robot.Robot(appid="b6359877", robot_ip="192.168.23.149")
s1.initialize(conn_type="sta", proto_type="udp")
s1.enter_lab()
s1.upload_lab_bridge()
s1.start_lab_program()
s1.start_lab_bridge()

try:
    s1.chassis.move(x=0.3, xy_speed=0.2).wait_for_completed()
finally:
    s1.chassis.stop()
    s1.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
    s1.stop_lab_bridge()
    s1.stop_lab_program()
    s1.close()
```

`initialize()`は接続だけを行います。Lab起動の4段階は自動実行されません。詳細は[LAB-SDK README](LAB-SDK/README.md)、[Labライフサイクル](docs/lab-lifecycle.md)、[LAB-SDK API](docs/lab-sdk-api.md)を参照してください。

Windowsでは`source`の代わりに各virtualenvの`Scripts\Activate.ps1`を実行します。

## GUI

依存パッケージをインストールして、リポジトリ直下から起動します。

```bash
python -m pip install -r requirements.txt
python robomaster_s1_unified_app.py
```

| アプリ | 用途 |
|---|---|
| `robomaster_s1_unified_app.py` | 接続、QR、SOLO制御、映像・音声、設定、通信表示をまとめた統合GUI |
| `robomaster_s1_sdk_app.py` | インストール済みSOLO SDKの公開APIを使用するGUI |
| `robomaster_s1_lab_app.py` | Lab遷移、DSP選択・転送・起動、LAB-SDK操作を段階別に行うGUI |

GUIでも、最初は車輪を浮かせてEmergency Stopが働くことを確認してください。

## ROS 2

`robomaster_ros/`はGit submoduleです。

```bash
git submodule update --init --recursive
```

> [!CAUTION]
> 現在のsubmoduleには`s1_solo.launch`と`s1_lab.launch`がありますが、driver clientが公開`Robot.initialize()`に存在しない`enter_solo` keywordを渡します。またLAB lifecycleの明示的4段階を呼びません。このため現行commitの両launchはSDKの公開契約と不整合で、そのままの利用は検証済み対応に含めません。

ROS連携を修正する場合は、SOLOでは`initialize()`後に`enter_solo()`、LABでは[Labライフサイクル](docs/lab-lifecycle.md)の起動・終了手順をdriverへ実装する必要があります。ROS固有のtopic、action、parameterと既存driverの構造は[robomaster_ros README](robomaster_ros/README.md)を参照してください。

## 対応範囲

| 機能 | SOLO | LAB |
|---|---:|---:|
| AppID接続、終了 | 対応 | 対応 |
| Chassis速度・車輪速度 | 対応 | 対応 |
| Chassis距離・角度Action | 未対応 | 部分対応 |
| Gimbal速度 | 対応 | 対応 |
| Gimbal角度・recenter | 未対応 | 部分対応 |
| Blaster、LED | 部分対応 | 部分対応 |
| H.264映像、Opus/PCM音声 | 対応 | 対応 |
| Position、attitude、gimbal telemetry | 部分対応 | 実測値で部分対応 |
| Vision、ToF結果callback | 未対応 | 未対応 |
| EP拡張ハードウェア | 対象外 | import互換のみ |

「部分対応」はAPI名が存在するだけでなく実機経路を持つものの、公式SDKの全引数・値・進捗通知を再現しないことを表します。正確な戻り値と例外は各APIリファレンスを確認してください。

## リポジトリ構成

| パス | 内容 |
|---|---|
| `SDK/` | SOLO SDK本体、公式風facade、テスト、例 |
| `LAB-SDK/` | LAB-SDK本体、機体ブリッジtemplate、テスト、ツール |
| `lab/` | GUIで使うDSP・機体側生成物・調査用サンプル |
| `docs/` | 利用者・保守者向けの確定ドキュメント |
| `robomaster_ros/` | ROS 2 driver submodule |
| `robomaster_s1_*_app.py` | GUIアプリケーション |
| `extracted_*`, `*_probe.py`, `*_designed_motion.py` | 再現・調査用コード。公開SDK APIではない |

## ライセンスと外部仕様

現在、リポジトリ直下にはプロジェクト全体を対象にした`LICENSE`がありません。再配布・派生利用の条件が必要な場合は、権利者へ確認してください。`robomaster_ros` submoduleには別のライセンスがあります。公式APIとの比較元はDJIの[RoboMaster-SDK](https://github.com/dji-sdk/RoboMaster-SDK)です。本プロジェクトの通信実装や互換性はDJIによる保証を受けていません。
