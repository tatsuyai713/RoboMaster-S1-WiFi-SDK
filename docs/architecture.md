# システム構成

## 1. 全体像

本リポジトリは、S1を操作する2つの独立したPython distributionと、それらを利用するGUI・ROS 2連携で構成されます。

```mermaid
flowchart LR
    U[利用者コード / GUI / ROS 2] --> F[robomaster互換facade]
    F --> S[SOLO SDK]
    F --> L[LAB-SDK]
    S -->|App互換UDP / DUSS| R[RoboMaster S1]
    L --> B[Host LabBridge]
    L -->|Lab遷移 / FTP / start DUSS| R
    B -->|JSON UDP 40923| P[機体内Labプログラム]
    P -->|allowlist済みLab controller API| R
    P -->|telemetry UDP 40924| B
```

SOLO SDKとLAB-SDKの間にimport依存はありません。LAB-SDKはAppID接続、DUSS、映像・音声に必要な基礎実装を`robomaster_lab_sdk.base`へ複製して持ちます。

## 2. 公開APIの層

### `robomaster`

DJI公式Python SDKに近いmodule、class、method、定数を提供するfacadeです。

```python
from robomaster import blaster, robot
```

既存の公式SDK向けコードを移植する入口ですが、同名メソッドがあることは完全互換を意味しません。未対応項目はAPIリファレンスに明記しています。

### `robomaster_s1_sdk`

SOLO固有の下位層です。QR、discovery、raw event、Settings、音声送信、SOLO enter/exitなどを提供します。

### `robomaster_lab_sdk`

LAB固有の管理層です。Lab mode、DSP生成・転送、機体programのstart/stop、Host bridge、設定を提供します。

## 3. SOLO SDK

### 接続状態

1. S1のbroadcastを受信する、または指定IPを使う。
2. AppIDをclaimする。
3. control UDP socketとouter sessionを確立する。
4. receive loopを開始する。
5. `enter_solo()`でSolo状態へ遷移する。
6. control stateを既定50 Hzで送信する。
7. `exit_solo()`または`close()`でneutral化して終了する。

### Control state

ChassisとGimbalの連続速度は、現在値を保持するstateです。API呼び出しごとに完全なPCAPを再生せず、現在のsession、tick、sequence、CRCでpacketを生成します。`stop()`は保持stateをneutralへ更新します。

Wheel、LED、GUN、設定などは個別DUSS commandとして送信されます。

### Receive path

control socketで受信したdatagramを分類し、次へ分配します。

- DUSS response、telemetry
- H.264 video fragment
- Opus audio payload
- armor、statsなどの解析済みevent

callbackはreceive loopを長時間占有しないようにしてください。例外は捕捉されますが、自動再試行されません。

### Media queue

- H.264 decoder入力は有界queue。
- 完成video frameは最新1枚を保持。
- raw H.264読取queueはdecoder入力と独立。
- audioはOpus packetを有界queueへ入れ、要求時に48 kHz mono signed-16 PCMへdecode。

この構成は遅延の蓄積を防ぎますが、処理が追いつかない場合は古いmediaを破棄します。

## 4. LAB-SDK

LAB-SDKには、互いに独立した4つの状態があります。

| 状態 | 管理API |
|---|---|
| S1とのApp互換接続 | `initialize()` / `close()` |
| Lab mode | `enter_lab()` / `exit_lab()` |
| 機体DSPの登録・実行 | `upload_lab_bridge()`、`start_lab_program()`、`stop_lab_program()` |
| Host UDP bridge | `start_lab_bridge()` / `stop_lab_bridge()` |

`initialize()`は残り3状態を自動開始しません。

### Host側プロセス

`LabBridge`はHost側で送信用と受信用のOS processを持ち、メインprocessへtelemetryを渡します。

- TX process: API commandをJSON化し、UDP `40923`へ順番に1回送る。
- RX process: UDP `40924`を受信し、session IDが一致するtelemetryだけを採用する。
- dispatch thread: 有界queueのtelemetryを購読callbackへ渡す。

motion commandも周期再送しません。Lab controllerが設定速度を保持するため、次の速度指令またはstopまで動作が継続し得ます。

### 機体側プログラム

生成元は`LAB-SDK/robomaster_lab_sdk/templates/lab_control_bridge.py`です。DSPへ埋め込まれ、FTPで`/python/python_raw.dsp`へ転送されます。

機体側は1つのTwister-Py process内で動きます。

- blocking UDP RX thread
- 受信順にcontroller commandを実行するcommand thread
- getterを呼び、telemetry JSONを送るmain loop

ネットワークから任意のPython名を`getattr`で実行しません。Hostの`module`と`method`は機体側の固定mappingを通り、stock S1 Lab controller APIだけを呼びます。

### Command ordering

各公開API呼び出しは1つの順序付きcommandになります。

- 速度、stop、LED、発射、Actionを同じ順序で扱う。
- `command_seq`が重複または古いpacketは破棄する。
- UDP自体の再送、到達保証はない。
- Host queueは有界で、無制限に古い指令を蓄積しない。

APIの`True`や即時完了Actionは、Hostからcommand経路へ受理されたことを表します。機体動作の物理完了を保証しません。

### Telemetry

機体側は次の実測値をcontroller getterから取得します。

- power-on基準のChassis X、Y
- Chassis yaw
- X/Yの時系列差分から算出する`vx`、`vy`
- Gimbal yaw、pitch

取得に失敗した値はJSON `null`です。Host側は購読周波数を1、5、10、20、50 Hzへ制限し、公式SDKに近いtupleへ変換します。未取得軸は推定値や0で埋めず`None`にします。

## 5. GUI

### 統合GUI

`robomaster_s1_unified_app.py`はApp互換通信を直接扱う統合ツールです。QR、discovery、Solo、media、設定、debug表示を含みます。

### SDK GUI

`robomaster_s1_sdk_app.py`はインストールされたSOLO SDKの公開APIを通して操作します。S1固有設定だけは`robomaster_s1_sdk`拡張を使用します。

### Lab GUI

`robomaster_s1_lab_app.py`はLab lifecycleの各状態を個別に操作します。転送済みDSPと機体program、Host bridgeを別々に停止・再開できます。

## 6. ROS 2

`robomaster_ros`は選択した`robomaster` backendをtopic/actionへ接続します。

- `s1_solo.launch`: SOLO SDK
- `s1_lab.launch`: LAB-SDK
- `s1.launch` / `ep.launch`: upstream DJI backend

現在のsubmodule clientは公式互換facadeへ未定義の`enter_solo` keywordを渡し、LABの明示的lifecycleも開始しません。そのため2つのS1用launchは現行SDK契約と不整合で、対応済みの実行経路には含めません。修正時は各backend固有の起動・終了をclient lifecycleへ追加する必要があります。

S1で取得元がないIMU、ESC、EP arm/gripper/servo/ToF/UARTなどは無効化または明示的に失敗します。ROSのDDSと、DJI SDK内部のtelemetry dispatcher moduleである`robomaster.dds`は別物です。

## 7. 信頼境界

- S1 App互換UDP、LAB command UDP、telemetry UDP、FTPに暗号化・相互認証はない。
- AppIDとsession IDは通信の識別に使うが、攻撃者を防ぐ認証機構ではない。
- LAB commandは機体側allowlistで実行対象を限定する。
- 同じS1を複数Hostから制御しない。
- QR画像、Wi-Fiパスワード、packet captureを公開しない。
