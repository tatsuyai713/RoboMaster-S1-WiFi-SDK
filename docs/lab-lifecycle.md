# Labライフサイクル

## 本体ボタンでブリッジを起動する

初回は純正アプリを終了してから `robomaster_s1_lab_app.py` を開き、UDPポートを設定して **Connect → Register Autonomous** を選びます。上書き確認に表示された機体を確認してください。ブリッジを登録する場合は、Program欄で「LabBridge.dsp」を選択します。自律版には発射処理を含めていません。

登録応答を確認したら、本体側面のボタンを押して **Start Bridge** を選びます。次回からは同じUDPポートで **Connect → 本体ボタン → Start Bridge** の順に操作します。登録後にポートや機体側コードを変更した場合は再登録してください。信頼できるネットワークで使用してください。

配布ファイルに合わせて `telemetry_port=42024` を指定します。リポジトリのルートでSDKを使う場合は接続後に `s1.register_autonomous_bridge()` を一度呼びます。必要に応じてLabモードに入り、DSPを転送して登録します。戻り値は転送したDSPのMD5です。本体ボタンで起動した後は `s1.start_lab_bridge(externally_started=True)` で接続します。テレメトリ待ちがタイムアウトした場合、本体プログラムの停止要求は送りません。

純正アプリの通信では、転送後のMD5送信に対して `D0` が返りました。SDKはこの応答だけで登録成功とせず、同じGUIDとsignの照合と登録の両方で `00` を確認します。画面の「Registration acknowledged」は登録要求への応答を示します。機体側の起動は **Start Bridge** でテレメトリ受信を確認して判定します。

## 1. 基本原則

LAB-SDKの状態は、接続、Lab mode、機体program、Host bridgeの4層です。各層を個別に開始・停止します。

```mermaid
stateDiagram-v2
    [*] --> Disconnected
    Disconnected --> Connected: initialize
    Connected --> LabMode: enter_lab
    LabMode --> Uploaded: upload_lab_bridge
    Uploaded --> ProgramRunning: start_lab_program
    ProgramRunning --> Ready: start_lab_bridge + telemetry確認 + arm
    Ready --> ProgramRunning: stop_lab_bridge
    ProgramRunning --> Uploaded: stop_lab_program
    Uploaded --> Connected: exit_lab
    Connected --> Disconnected: close
```

`close()`は残っているHost bridgeを閉じ、Lab mode退出を試み、基礎接続を閉じます。機体program停止用の`stop_lab_program()`は明示的には呼ばないため、安全な終了では各停止APIを`finally`から呼びます。

## 2. 標準起動手順

```python
from robomaster import robot

s1 = robot.Robot(appid="b6359877", robot_ip="192.168.23.149")
s1.initialize(conn_type="sta", proto_type="udp")
s1.enter_lab()
digest = s1.upload_lab_bridge()
s1.start_lab_program(digest)
s1.start_lab_bridge()
```

### `initialize()`

- AppID claimとApp互換control sessionを確立する。
- receive loopを開始する。
- `robot_ip`をdiscovery結果で更新する。
- Lab mode、FTP、DSP、Host bridgeには触れない。

### `enter_lab()`

- control stateをneutral化する。
- Lab mode用DUSSを送る。
- Lab keepaliveを開始する。
- Lab parameterと状態queryを送る。
- 既定では各状態境界で`1.0`秒待つ。

### `upload_lab_bridge()`

- 現在の`LabSdkConfig`から機体Python sourceをDSPへ埋め込む。
- GUID、sign、metadata、byte countを送る。
- FTPで`/python/python_raw.dsp`へ転送する。
- MD5 hex digestを保存して返す。
- FTPがまだ開いていない場合は期限内で再試行する。
- 新しいDSPを転送した時点で、以前のprogram登録状態を無効とする。

### `start_lab_program()`

- 初回はMD5付き登録、metadata、runtime notify、start requestを送る。
- すでに登録済みならstart requestだけを送る。
- 機体側programの起動待ちを行う。
- Host bridgeはまだ開始しない。

### `start_lab_bridge()`

- Host TX/RX processを開始する。
- session IDを使って機体側をprobeする。
- 既定5秒以内の実測telemetryを起動成功条件とする。
- 現在sessionをarmする。
- neutral/stopを送る。
- 登録済みのtelemetry購読を同期する。

telemetryが届かなければ機体programを停止し、例外を送出します。FTP転送成功だけでは起動成功と見なしません。

## 3. 標準終了手順

```python
try:
    # 機体操作
    ...
finally:
    s1.chassis.stop()
    s1.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
    s1.stop_lab_bridge()
    s1.stop_lab_program()
    s1.exit_lab()
    s1.close()
```

### `stop_lab_bridge()`

- 先にglobal stopを送る。
- Host TX/RX processとdispatch resourceを閉じる。
- 新しい未開始`LabBridge` objectへ置き換える。
- 機体program自体は停止しない。

### `stop_lab_program()`

- 機体runtime停止用metadataとnotifyを送る。
- Host bridgeは自動では閉じないため、通常は先に`stop_lab_bridge()`を呼ぶ。
- DSPの登録情報は保持される。

### `exit_lab()`

- Lab keepaliveを停止する。
- 通常状態用DUSSとneutral controlを送る。
- 基礎control stateをresetする。
- 接続socketは閉じない。
- 登録済みDSPを削除しない。

### `close()`

- Lab keepaliveを止める。
- Host bridgeを止める。
- `exit_lab()`を試みる。
- App互換socketとthreadを閉じる。

## 4. 再開パターン

### Host bridgeだけを再起動

機体programが動作中なら:

```python
s1.stop_lab_bridge()
s1.start_lab_bridge()
```

新しいHost sessionでtelemetryを確認し、armし直します。

### 停止したprogramを再起動

同じ`Robot` objectで、DSPを変更していない場合:

```python
s1.start_lab_program()
s1.start_lab_bridge()
```

登録済み状態ではstart requestだけを送ります。

### DSPを変更

機体programとHost bridgeを停止し、再転送します。

```python
s1.stop_lab_bridge()
s1.stop_lab_program()
s1.upload_lab_bridge()
s1.start_lab_program()
s1.start_lab_bridge()
```

### 接続断後

新しい`Robot` objectではHost側の登録状態を引き継ぎません。安全のため、標準起動手順を最初から実行してください。

## 5. 設定

```python
from robomaster import robot
from robomaster_lab_sdk.config import LabSdkConfig

config = LabSdkConfig(
    control_port=40923,
    telemetry_port=40924,
    upload_retry_timeout_sec=10.0,
    bridge_ready_timeout_sec=8.0,
)
s1 = robot.Robot(config=config, appid="b6359877")
```

| 設定 | 既定値 | 意味 |
|---|---:|---|
| `control_port` | `40923` | Hostから機体へのcommand UDP |
| `telemetry_port` | `40924` | 機体からHostへのtelemetry UDP |
| `telemetry_period_sec` | `0.02` | telemetry目標上限周期 |
| `max_chassis_speed` | `3.5` | chassis並進上限m/s |
| `max_chassis_yaw_speed` | `600.0` | chassis旋回上限deg/s |
| `max_gimbal_speed` | `540.0` | gimbal速度上限deg/s |
| `lab_mode_settle_sec` | `1.0` | Lab mode command間の安定待ち |
| `upload_settle_sec` | `0.5` | FTP完了後の安定待ち |
| `program_start_settle_sec` | `1.0` | program start後の初期待ち |
| `upload_retry_timeout_sec` | `5.0` | FTP再試行期限 |
| `bridge_ready_timeout_sec` | `5.0` | telemetry確認期限 |
| `bridge_probe_interval_sec` | `0.1` | probe/retry間隔 |

portは1〜65535、周期は正値、待ち時間は0以上でなければ`ValueError`になります。

`LabSdkConfig`には互換性のため`control_period_sec`、`command_timeout_sec`、`command_decay_per_tick`、zero epsilon群、`connect_settle_sec`も残っていますが、現在の機体templateは速度を周期再送・減衰させないため使用しません。安全停止は次の明示的な速度指令またはstop commandで行います。

## 6. 失敗時の状態

| 失敗箇所 | 想定状態 | 対処 |
|---|---|---|
| `initialize()` | 未接続または部分接続 | `close()`してネットワークを確認 |
| `enter_lab()` | 接続済み、Lab状態不明 | motionを送らず`close()`し再接続 |
| `upload_lab_bridge()` | Lab mode、DSP転送未完了 | FTP 21、電池、待ち時間を確認して再実行 |
| `start_lab_program()` | DSP登録または起動状態不明 | `stop_lab_program()`後に再upload/start |
| `start_lab_bridge()` | 機体program停止済みの可能性 | 例外後に標準起動手順をやり直す |

`start_lab_bridge()`のtelemetry timeoutは、機体programの実行、UDP経路、port競合のいずれかが成立していないことを示します。[トラブルシューティング](troubleshooting.md)のLAB項目を参照してください。
