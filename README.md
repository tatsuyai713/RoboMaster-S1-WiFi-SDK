# RoboMaster S1 Wi-Fi SDK

RoboMaster S1をWi-Fi経由で操作する非公式Python SDKです。SOLO backendと
LAB-SDKを提供します。ROS 2 driverは別リポジトリ
[`robomaster_ros`](https://github.com/tatsuyai713/robomaster_ros)が親となり、
このSDKを`robomaster_s1_wifi_sdk`サブモジュールとして参照します。

ROS 2からシャーシ、ジンバル、カメラなどを扱う手順は、ROS 2リポジトリを
`--recurse-submodules`付きでcloneした後、そちらのREADMEを参照してください。
以下のROS 2向け統合手順は旧構成の記録であり、新規導入には使用しないでください。

> [!WARNING]
> 本プロジェクトはDJI公式SDKではありません。初回はS1の車輪を床から浮かせ、
> 物理弾を抜き、低速で停止操作を確認してください。S1とPCは信頼できる閉じた
> LANへ接続してください。

## 対応する操作

### PS5 DualSense

| 入力 | 動作 |
|---|---|
| 左スティック上下 | 前進・後退 |
| 左スティック左右 | 左右平行移動 |
| 右スティック | ジンバルのYaw・Pitch |
| L2 | 左旋回（押し込み量に比例） |
| R2 | 右旋回（押し込み量に比例） |
| L1 | ブラスターLEDの点灯・消灯を切り替え |
| R1 | 赤外線ブラスターを1回発射 |

USB接続とBluetooth接続の両方で、ROS 2のSDL標準マッピングを使用します。

### キーボード

| キー | 動作 |
|---|---|
| `W / A / S / D` | 前進・左移動・後退・右移動 |
| `Shift + W/A/S/D` | 純正アプリと同様の加速 |
| `Space` | 加速モードの切り替え |
| 矢印キー | ジンバル操作 |
| `Q / E` | 左旋回・右旋回 |
| `L` | ブラスターLEDの点灯・消灯を切り替え |
| `F` | 赤外線ブラスターを1回発射 |
| `X` | 即時停止 |
| `Ctrl+C` | ノード終了・停止指令送信 |

`W/A/S/D`とShift加速はRoboMaster純正アプリの配置に合わせています。端末では
マウス移動を安定して取得できないため、ジンバルには矢印キーも割り当てています。

## 1. 必要なもの

- RoboMaster S1
- Ubuntu 22.04 + ROS 2 Humble、またはUbuntu 24.04 + ROS 2 Jazzy
- Python 3.10以降
- PS5 DualSense（キーボードだけで操作する場合は不要）
- PCとS1が相互通信できるWi-Fi
- S1のIPアドレス
- AppID（既定値は`b6359877`）

ROS 2をまだインストールしていない場合は、先に
[ROS 2公式インストール手順](https://docs.ros.org/en/rolling/Installation.html)
から使用するディストリビューションをインストールしてください。

以下ではROS 2のディストリビューション名が環境変数`ROS_DISTRO`へ入っている
ことを利用します。

```bash
source /opt/ros/humble/setup.bash   # Ubuntu 22.04
```

Ubuntu 24.04の場合は次のように読み替えます。

```bash
source /opt/ros/jazzy/setup.bash
```

確認します。

```bash
echo "$ROS_DISTRO"
ros2 --help
```

## 2. colconとROS依存パッケージをインストール

```bash
sudo apt update
sudo apt install -y \
  git \
  python3-colcon-common-extensions \
  python3-full \
  python3-venv \
  python3-pip \
  python3-evdev \
  python3-rosdep \
  libopus-dev \
  "ros-${ROS_DISTRO}-xacro" \
  "ros-${ROS_DISTRO}-launch-xml" \
  "ros-${ROS_DISTRO}-cv-bridge" \
  "ros-${ROS_DISTRO}-robot-state-publisher" \
  "ros-${ROS_DISTRO}-joint-state-publisher" \
  "ros-${ROS_DISTRO}-joy"
```

`rosdep`を初めて使うPCでは初期化します。すでに初期化済みというエラーが出た場合は
`rosdep update`だけ実行してください。

```bash
sudo rosdep init
rosdep update
```

## 3. リポジトリの場所を確認

このリポジトリ自体をcolcon workspaceとして使用できます。clone先を
`~/robomaster_s1_ws`へ移動する必要はありません。以下は、現在のclone先である
`~/repos/RoboMaster-S1-WiFi-SDK`を使用します。

```bash
cd ~/repos/RoboMaster-S1-WiFi-SDK
git submodule update --init --recursive
pwd
```

別の場所へcloneしている場合は、以降の
`~/repos/RoboMaster-S1-WiFi-SDK`を実際の絶対パスへ置き換えてください。

まだcloneしていない場合:

```bash
mkdir -p ~/repos
cd ~/repos
git clone --recurse-submodules \
  https://github.com/tatsuyai713/RoboMaster-S1-WiFi-SDK.git
cd RoboMaster-S1-WiFi-SDK
```

## 4. SOLO用venvを作成

ROS 2でPS5／キーボード操縦を行う場合は、構成が短いSOLO backendを推奨します。
SOLO SDKはPCからS1へ直接速度指令を送ります。

```bash
cd ~/repos/RoboMaster-S1-WiFi-SDK
source "/opt/ros/${ROS_DISTRO}/setup.bash"
python3 -m venv --system-site-packages .venv-ros-solo
source .venv-ros-solo/bin/activate
python -m pip install --upgrade pip wheel
python -m pip install "setuptools<80"
python -m pip install ./SDK numpy-quaternion pyyaml
```

`--system-site-packages`により、venvからROS 2の`rclpy`などを参照できます。
pipのインストール先はvenv内なので、PEP 668の
`externally-managed-environment`を回避でき、システムPythonを変更しません。

> [!IMPORTANT]
> ビルド時は単に`colcon build`を実行しないでください。apt版の
> `/usr/bin/colcon`はシステムPythonで起動するため、venv内のSDKが見えない実行
> ファイルを生成します。必ずvenvのPythonから
> `python /usr/bin/colcon build ...`として実行します。

インストールされたbackendを確認します。

```bash
python -c \
  "import robomaster; print(robomaster.__file__); print(robomaster.IS_S1_WIFI_SDK)"
```

最後に`True`と表示されればSOLO SDKが選択されています。

## 5. rosdepで残りの依存関係を解決

```bash
cd ~/repos/RoboMaster-S1-WiFi-SDK
source "/opt/ros/${ROS_DISTRO}/setup.bash"
source .venv-ros-solo/bin/activate
rosdep install --from-paths robomaster_ros --ignore-src -r -y
```

## 6. colconでビルド

```bash
cd ~/repos/RoboMaster-S1-WiFi-SDK
source "/opt/ros/${ROS_DISTRO}/setup.bash"
source .venv-ros-solo/bin/activate
python /usr/bin/colcon build --symlink-install \
  --build-base build-solo \
  --install-base install-solo \
  --packages-select robomaster_msgs robomaster_description robomaster_ros
```

ビルドに成功したらワークスペースを読み込みます。

```bash
source install-solo/setup.bash
ros2 pkg prefix robomaster_ros
```

このbuildで生成されるROS 2 executableはSOLO venvのPythonを使用します。LAB用は
後述の別venv、別build directoryへビルドします。

## 7. S1とPCを同じWi-Fiへ接続

1. RoboMaster純正アプリを使い、S1をPCと同じWi-Fiへ参加させます。
2. APのclient isolationが無効であることを確認します。
3. 純正アプリを終了します。同時操作すると制御セッションが競合する可能性があります。
4. S1のIPアドレスをルーターのDHCP一覧などで確認します。

例として、このREADMEでは次の値を使います。実機の値へ置き換えてください。

```text
S1 IP: 192.168.23.149
AppID: b6359877
```

疎通を確認します。

```bash
ping -c 3 192.168.23.149
```

pingへ応答しない設定でもUDP通信できる場合があります。IPが不明な場合は、S1と同じ
ネットワークへ接続した状態で安全なquery probeを使用できます。

```bash
cd ~/repos/RoboMaster-S1-WiFi-SDK
python3 robomaster_s1_probe.py \
  --profile solo \
  --command query \
  --listen-seconds 3
```

Firewallを使用している場合は、少なくともSDKが使用するUDP
`56789`、`45678`、`10607`、`40921`、`40922`の通信を許可してください。

## 8. ROS 2ドライバを起動

ここからは端末を複数使用します。すべての端末で最初に次を実行してください。

```bash
source "/opt/ros/${ROS_DISTRO}/setup.bash"
source ~/repos/RoboMaster-S1-WiFi-SDK/.venv-ros-solo/bin/activate
source ~/repos/RoboMaster-S1-WiFi-SDK/install-solo/setup.bash
```

端末1でIPとAppIDを指定し、S1 SOLOドライバを起動します。

```bash
export RM_ROBOT_IP=192.168.23.149
export RM_APPID=b6359877
ros2 launch robomaster_ros s1_solo.launch
```

ログに`Connected`が表示されたら、別端末で接続状態を確認します。

```bash
ros2 topic echo /connected --once
```

`data: true`なら接続できています。主なtopicも確認できます。

```bash
ros2 topic list
ros2 topic info /cmd_vel
ros2 topic info /cmd_gimbal
```

## 9-A. PS5 DualSenseで操作

### DualSenseをPCへ接続

USBケーブルで接続するか、DualSenseの`Create`ボタンとPSボタンを同時に長押しして
Bluetoothペアリングします。

ROS 2から認識されているデバイスを表示します。

```bash
ros2 run joy joy_enumerate_devices
```

表示された番号を`device_id`へ指定します。通常、1台目は`0`です。

端末2でテレオペレーションを起動します。

```bash
ros2 launch robomaster_ros s1_joy.launch device_id:=0
```

入力値だけ先に確認したい場合は、S1を床へ置く前に次を実行します。

```bash
ros2 topic echo /joy
```

左スティック、右スティック、L2、R2を動かし、`axes`が変化することを確認します。
Joy messageが約0.3秒途絶えると、テレオペレーションノードはシャーシとジンバルへ
ゼロ速度を送ります。

### DualSenseが見つからない場合

```bash
ls -l /dev/input/js* /dev/input/event*
groups
```

入力デバイスの権限がない場合は、現在のユーザーを`input`グループへ追加し、
ログアウトしてからログインし直します。

```bash
sudo usermod -aG input "$USER"
```

## 9-B. キーボードで操作

キーボードノードはキー入力を受け取るため、`ros2 launch`ではなくインタラクティブな
端末から直接実行する方法を推奨します。

```bash
ros2 run robomaster_ros s1_teleop --ros-args \
  -p use_joy:=false \
  -p use_keyboard:=true
```

Linux inputから押下・解放イベントを読むため、`W`を押したまま矢印キーでジンバルを
動かすなど、複数キーを同時に操作できます。入力権限がない場合は
`sudo usermod -aG input "$USER"`を実行し、ログアウト後に再ログインしてください。
緊急時は`X`を押し、それでも停止しない場合はS1の電源を安全に切れる物理的な手段を
使用してください。

## 10. 速度やデッドゾーンを変更

既定値は次のとおりです。

| Parameter | 既定値 | 単位・意味 |
|---|---:|---|
| `linear_speed` | `1.5` | 最大並進速度 m/s |
| `angular_speed` | `2.0` | 最大旋回速度 rad/s |
| `gimbal_speed` | `3.0` | 最大ジンバル速度 rad/s |
| `deadzone` | `0.08` | スティックの無反応範囲 |
| `boost_multiplier` | `1.5` | キーボード加速倍率 |
| `joy_timeout` | `0.3` | Joy受信停止までの秒数 |
| `key_timeout` | `0.10` | キーを離したとみなすまでの秒数 |
| `fire_cooldown` | `0.25` | 赤外線ブラスターの誤連射防止時間（秒） |
| `keyboard_device` | 空（自動検出） | `/dev/input/eventN`の明示指定 |

初回試験では速度を下げることを推奨します。

現在の`s1_joy.launch`は速度parameterをlaunch argumentとして公開していないため、
起動後に次のコマンドで変更します。

```bash
ros2 param set /s1_teleop linear_speed 0.3
ros2 param set /s1_teleop angular_speed 0.8
ros2 param set /s1_teleop gimbal_speed 1.0
```

一部のコントローラーでL2/R2が逆方向の値を返す場合は、テレオペレーションノードを
直接起動して`trigger_released_value:=1.0`を指定できます。

```bash
ros2 run robomaster_ros s1_teleop --ros-args \
  -p use_joy:=true \
  -p trigger_released_value:=1.0
```

## 11. 終了

次の順に各端末で`Ctrl+C`を押します。

1. PS5またはキーボードのテレオペレーションノード
2. RoboMaster ROS 2ドライバ

テレオペレーションノードは終了時にゼロ速度を送信します。ドライバもシャーシと
ジンバルを停止してから接続を閉じます。

## 12. 次回以降の最短起動手順

端末1:

```bash
source /opt/ros/humble/setup.bash
source ~/repos/RoboMaster-S1-WiFi-SDK/.venv-ros-solo/bin/activate
source ~/repos/RoboMaster-S1-WiFi-SDK/install-solo/setup.bash
RM_ROBOT_IP=192.168.23.149 RM_APPID=b6359877 \
  ros2 launch robomaster_ros s1_solo.launch
```

端末2（PS5）:

```bash
source /opt/ros/humble/setup.bash
source ~/repos/RoboMaster-S1-WiFi-SDK/.venv-ros-solo/bin/activate
source ~/repos/RoboMaster-S1-WiFi-SDK/install-solo/setup.bash
ros2 launch robomaster_ros s1_joy.launch device_id:=0
```

端末2（キーボード）:

```bash
source /opt/ros/humble/setup.bash
source ~/repos/RoboMaster-S1-WiFi-SDK/.venv-ros-solo/bin/activate
source ~/repos/RoboMaster-S1-WiFi-SDK/install-solo/setup.bash
ros2 run robomaster_ros s1_teleop --ros-args \
  -p use_joy:=false -p use_keyboard:=true
```

## LAB-SDK用venv・buildを作成

LAB-SDKは機体内Labプログラムを介して制御します。SOLOと同じ`robomaster` import名を
使用するため、SOLOを削除せず、完全に別のvenvへインストールします。

```bash
cd ~/repos/RoboMaster-S1-WiFi-SDK
source "/opt/ros/${ROS_DISTRO}/setup.bash"
python3 -m venv --system-site-packages .venv-ros-lab
source .venv-ros-lab/bin/activate
python -m pip install --upgrade pip wheel
python -m pip install "setuptools<80"
python -m pip install ./LAB-SDK numpy-quaternion pyyaml
```

LAB backendを確認します。

```bash
python -c \
  "import robomaster; print(robomaster.__file__); print(robomaster.IS_LAB_SDK)"
```

最後に`True`と表示されることを確認し、LAB専用directoryへビルドします。

```bash
cd ~/repos/RoboMaster-S1-WiFi-SDK
source "/opt/ros/${ROS_DISTRO}/setup.bash"
source .venv-ros-lab/bin/activate
python /usr/bin/colcon build --symlink-install \
  --build-base build-lab \
  --install-base install-lab \
  --packages-select robomaster_msgs robomaster_description robomaster_ros
```

LABドライバを起動するすべての端末では、SOLOではなく次の3つを順番にsourceします。

```bash
source "/opt/ros/${ROS_DISTRO}/setup.bash"
source ~/repos/RoboMaster-S1-WiFi-SDK/.venv-ros-lab/bin/activate
source ~/repos/RoboMaster-S1-WiFi-SDK/install-lab/setup.bash
```

起動します。

```bash
RM_ROBOT_IP=192.168.23.149 RM_APPID=b6359877 \
  ros2 launch robomaster_ros s1_lab.launch
```

PS5とキーボードの起動コマンドはSOLOと同じです。ただし、LAB venvと
`install-lab/setup.bash`をsourceした端末で実行してください。ドライバがLab modeへの
遷移、機体側bridgeの転送と起動、終了処理を行います。

LABの速度指令は最新状態優先です。未処理の古いシャーシ／ジンバル指令は機体側で
破棄されるため、入力や停止が順序キューの後ろへ滞留しません。LED、発射、mode変更
などの単発commandは順序を維持します。同じ速度状態は再送せず、機体Lab APIの
過負荷を防ぎます。telemetryのUDP送信は50Hzで、機体APIからの値取得とは別スレッド
で動作するため、値取得の待ち時間で受信周期が低下しない構成です。

## Python SDKとGUI

ROS 2を使わずPython APIだけを使う場合は、次の資料を参照してください。

- [SOLO SDK README](SDK/README.md)
- [LAB-SDK README](LAB-SDK/README.md)
- [導入ガイド](docs/getting-started.md)
- [SOLO SDK API](docs/sdk-api.md)
- [LAB-SDK API](docs/lab-sdk-api.md)

統合GUIはリポジトリ直下から起動できます。

```bash
python -m pip install -r requirements.txt
python3 robomaster_s1_unified_app.py
```

## トラブルシューティング

### `Package 'robomaster_ros' not found`

```bash
source "/opt/ros/${ROS_DISTRO}/setup.bash"
source ~/repos/RoboMaster-S1-WiFi-SDK/.venv-ros-solo/bin/activate
source ~/repos/RoboMaster-S1-WiFi-SDK/install-solo/setup.bash
```

改善しなければ再ビルドします。

```bash
cd ~/repos/RoboMaster-S1-WiFi-SDK
source .venv-ros-solo/bin/activate
python /usr/bin/colcon build --symlink-install \
  --build-base build-solo \
  --install-base install-solo \
  --packages-select robomaster_msgs robomaster_description robomaster_ros
```

### `sdk_backend=solo requires SDK/ to be installed`

SOLO SDKがROS 2と同じPythonから見えていません。

```bash
source ~/repos/RoboMaster-S1-WiFi-SDK/.venv-ros-solo/bin/activate
python -c "import robomaster; print(robomaster.__file__)"
python -m pip install ~/repos/RoboMaster-S1-WiFi-SDK/SDK
```

### `ModuleNotFoundError: No module named 'robomaster'`

以前に`colcon build`を直接実行していると、ROS executableがシステムPythonを使用して
います。SOLO venvを有効にし、venvのPythonからcolconを再実行します。

```bash
cd ~/repos/RoboMaster-S1-WiFi-SDK
source /opt/ros/jazzy/setup.bash
source .venv-ros-solo/bin/activate
python /usr/bin/colcon build --symlink-install \
  --build-base build-solo \
  --install-base install-solo \
  --packages-select robomaster_msgs robomaster_description robomaster_ros
head -1 install-solo/robomaster_ros/lib/robomaster_ros/robomaster_driver
```

先頭行が`.venv-ros-solo/bin/python`を指していれば修復済みです。

### `Could not connect`

- `RM_ROBOT_IP`が実機のIPか確認する
- PCとS1が同じネットワークか確認する
- 純正RoboMasterアプリを終了する
- APのclient isolationを無効にする
- FirewallのUDP設定を確認する
- AppIDを確認する

### PS5は認識するが動かない

```bash
ros2 topic hz /joy
ros2 topic echo /joy
ros2 topic echo /cmd_vel
ros2 topic echo /cmd_gimbal
```

`/joy`だけ変化する場合は`s1_teleop`ノード、`cmd_vel`まで変化する場合はS1ドライバ
またはネットワーク接続を確認します。

詳しい安全情報と通信問題は[トラブルシューティング](docs/troubleshooting.md)を
参照してください。

## リポジトリ構成

| パス | 内容 |
|---|---|
| `SDK/` | PCから直接制御するSOLO SDK |
| `LAB-SDK/` | 機体内Lab bridgeを使うSDK |
| `robomaster_ros/` | ROS 2 driver、message、model、teleop |
| `docs/` | SDK、通信、開発資料 |
| `lab/` | 機体側Lab programと調査用ファイル |
| `robomaster_s1_*_app.py` | GUIアプリケーション |

## ライセンス

ルートにはプロジェクト全体を対象とする`LICENSE`がありません。再配布・派生利用の
条件が必要な場合は権利者へ確認してください。`robomaster_ros` submoduleには
別のライセンスがあります。
