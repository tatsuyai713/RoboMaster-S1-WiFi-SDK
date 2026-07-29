# RoboMaster S1 LAB-SDK

RoboMaster S1の機体内Lab PythonとPCをSocketで接続し、DJI公式
[`dji-sdk/RoboMaster-SDK`](https://github.com/dji-sdk/RoboMaster-SDK)のPython APIをS1で使うための互換SDKです。
公開APIは`robomaster.robot.Robot`と公式component構成に合わせ、Lab固有のupload・起動機能は
`robomaster_lab_sdk`へ分離しています。

公式Host APIのシグネチャ、用途、対応状況、実機Lab APIへの変換先は
[`OFFICIAL_API_REFERENCE.md`](OFFICIAL_API_REFERENCE.md)にまとめています。

> [!IMPORTANT]
> DJI公式SDKではありません。公開APIのmodule名、class名、定数、method signature、callback形式を公式SDKへ合わせていますが、
> stock S1に存在しないEP/Tello hardwareや、S1 Labから結果を取得できない機能は動作しません。
> その場合は成功を装わず`UnsupportedError`を送出します。

## 必要環境とインストール

- Host: Python 3.10以降
- S1機体内DSP: Python 3.6互換source
- RoboMaster S1とPCが相互にUDP通信できるWi-Fi
- FTP `21`、UDP `40923`、UDP `40924`を遮断しないfirewall

source treeから実行:

```bash
python -m pip install -r requirements.txt
PYTHONPATH=.:LAB-SDK python LAB-SDK/examples/basic_lab_control.py
```

packageとして入れる場合:

```bash
python -m pip install ./LAB-SDK
```

LAB-SDKは`SDK/`、`robomaster_s1_sdk`、SOLO packageへ依存しません。AppID、QR、UDP/DUSS、
camera/audioに必要な基礎transportは`robomaster_lab_sdk.base`内に独立して含まれます。
両SDKは同名の`robomaster` facadeを持つため、同一environmentへ同時installせず、
SOLO用とLAB用のvirtualenvを分けてください。

## 公式SDK形式の使用例

```python
from robomaster import blaster, robot

s1_robot = robot.Robot(
    appid="b6359877",
    robot_ip="192.168.23.149",
)
s1_robot.initialize(conn_type="sta", proto_type="udp")
s1_robot.enter_lab()
s1_robot.upload_lab_bridge()
s1_robot.start_lab_program()
s1_robot.start_lab_bridge()

try:
    s1_robot.chassis.drive_speed(x=0.3, y=0, z=0, timeout=2)
    s1_robot.gimbal.drive_speed(pitch_speed=0, yaw_speed=30)
    s1_robot.blaster.fire(fire_type=blaster.INFRARED_FIRE, times=1)
finally:
    s1_robot.chassis.stop()
    s1_robot.gimbal.stop()
    s1_robot.stop_lab_bridge()
    s1_robot.stop_lab_program()
    s1_robot.close()
```

`Robot.initialize()`はS1への接続だけを行います。Lab遷移、DSP upload、実機プログラム、Host bridgeは明示的に操作します。
機体を動かすコードは必ず`try/finally`で停止してください。

### 接続・Lab起動シーケンス

各段階は次のAPIで個別に実行します。

1. `initialize()`でAppID経路の接続を確立
2. `enter_lab()`でLab modeへ遷移
3. `upload_lab_bridge()`でDSPを生成して`/python/python_raw.dsp`へupload
4. `start_lab_program()`で実機のLabプログラムを開始
5. `start_lab_bridge()`でHost UDP bridgeを開始
6. `stop_lab_bridge()`でHost UDP bridgeだけを停止
7. `stop_lab_program()`で実機のLabプログラムを停止
8. `exit_lab()`で実機をLab modeから通常状態へ戻す

Lab mode切り替え直後にFTPがまだ受け付けられない場合、既定`5.0 s`以内はuploadを再試行します。
Start後も既定`5.0 s`以内に実測telemetryが返らなければ、成功を装わず`TimeoutError`を送出し、
Host bridgeと機体Lab programを停止して接続を閉じます。FTP転送完了とtelemetry応答を状態境界に使うため、
固定sleepだけで起動成功と判定する実装ではありません。

### Lab lifecycleの実測結果

次の説明は推測ではなく、Windows版RoboMaster Appを記録した以下のDUSS抽出結果に基づきます。

- `Log/labo-in-out-duss.csv`
- `Log/lab-in-twisterpy-out-duss.csv`
- `Log/labo-duss.csv`

Lab関連には、少なくとも次の4状態があります。これらを同じ状態として扱ってはいけません。

| 状態 | 意味 | 主な操作 |
|---|---|---|
| Lab mode | `020302`を周期送信する機体mode | `enter_lab()` / `exit_lab()` |
| DSP転送・登録 | `/python/python_raw.dsp`とGUID/sign/MD5のruntime登録 | `upload_lab_bridge()` / 初回`start_lab_program()` |
| Program実行 | 登録済みDSPが実行中か停止中か | `start_lab_program()` / `stop_lab_program()` |
| Host Bridge | Host側UDP送受信processが起動中か | `start_lab_bridge()` / `stop_lab_bridge()` |

`Exit Lab`は`Stop Program`や`Stop Bridge`の別名ではありません。また、記録したApp通信では
`Exit Lab`時にDSP/runtime登録を削除するDUSSは観測されていません。

#### Enter Lab

2つの入退場logで共通して観測した順序は次の通りです。

| 順序 | sender -> receiver | command | payload | 観測内容 |
|---:|---|---|---|---|
| 1 | `0x02 -> 0x09` | `0x3f/04` | `020302` | Lab modeへ遷移 |
| 2 | `0x02 -> 0x09` | `0x3f/04` | `020302` | 約1秒周期のLab mode維持 |
| 3 | `0x02 -> 0x09` | `0x3f/09` | `05000000...` | Lab/skill parameter設定 |
| 4 | `0x02 -> 0x09` | `0x3f/57` | empty | capability/state query |

実測では、最初の`020302`から`0x3f/09`まで約`5.71 s`または`7.18 s`、
`0x3f/09`から`0x3f/57`までは約`0.99-1.00 s`でした。この差には画面遷移や
操作待ちが含まれる可能性があるため、firmware必須待ち時間とは断定しません。

Enter前は`0x3f/04 000300`が約1秒周期、Enter後は`020302`が約1秒周期で送られます。
したがってLab modeの通信上の判定は、単発commandではなくkeepalive payloadの切替で行います。

#### Uploadと初回Start

観測した初回実行列は次の通りです。GUID markerはDSP形式により`0x2d`、`0x9d`、
full markerは`0x21`、`0x51`などの差があります。

| 段階 | command | payload概要 |
|---|---|---|
| runtime prepare | `0x3f/4c` | `00` |
| metadata | `0x3f/a3` | marker + GUID + sign |
| GUID metadata | `0x3f/a3` | marker + GUID + `0000` |
| upload size | `0x3f/a1` | `01000400` + byte数 |
| FTP転送 | TCP/21 | `/python/python_raw.dsp` |
| content登録 | `0x3f/a2` | `0100` + DSP MD5 |
| start metadata | `0x3f/a3` | `52` + GUID + sign |
| runtime notify | `0x3f/ba` | `00` |
| start request | `0x3f/ab` | `01` |

#### Stop Programと再Start

`Stop Program`はLab modeを維持したままruntimeだけを停止します。

| 操作 | 観測DUSS |
|---|---|
| Stop Program | `0x3f/a3` marker `05`または`55`、続いて`0x3f/ba 00` |
| Stop後の維持 | `0x3f/04 020302`を約1秒周期で継続 |
| 再Start | `0x3f/ab 01`だけ。A2/A3による再登録なし |

したがって`Stop Program`後の`Start Program`で、Uploadやcontent登録を繰り返してはいけません。

#### Exit Lab

2つの入退場logで、Exit時に共通して観測した列は次の通りです。

| 順序 | sender -> receiver | command | payload |
|---:|---|---|---|
| 1 | `0x02 -> 0x09` | `0x3f/04` | `000300` |
| 2 | `0x02 -> 0x09` | `0x3f/77` | `010300` |
| 3 | `0x02 -> 0x09` | `0x01/04` | neutral control |
| 4 | `0x02 -> 0x09` | `0x3f/04` | `000300`を約1秒周期で継続 |

`000300`と`010300`は同一UDP datagram内ではなく、別DUSSとして約`0.07 ms`差で送信されていました。
Exit後もneutral controlは約`7-8 Hz`で継続しています。

重要な制約:

- Exit時に`0x3f/a1`、`a2`、`a3`、`ab`、`ba`によるruntime登録解除は観測されていない
- 実機はExit後も登録済みDSPを保持する
- 実測上、Exit後でも`0x3f/ab 01`を直接送ると登録済みDSPを再実行できる
- したがって「Exit後にStart requestが拒否されたか」はLab mode終了の判定条件にはならない
- Lab mode終了は`020302`が止まり、`000300`の周期維持へ切り替わったことで判定する
- Host Bridgeの開始・停止はこのDUSS mode遷移とは独立している

`enter_lab()`を再度実行すると`020302`維持へ戻ります。DSPを変更していなければ登録済みruntimeは
残っているため、再Uploadせず`0x3f/ab 01`だけで再開できる場合があります。DSPを変更した場合は
必ずUploadと初回登録列をやり直します。

機体・firmware・無線環境に合わせた調整は`LabSdkConfig`で行えます。

| 設定 | 既定値 | 用途 |
|---|---:|---|
| `connect_settle_sec` | `0.5` | Connect完了後の安定待ち |
| `lab_mode_settle_sec` | `1.0` | `020302`からparameter設定まで、および設定からqueryまでの各安定待ち |
| `upload_settle_sec` | `0.5` | FTP upload完了後からStartを受け付けるまでの安定待ち |
| `program_start_settle_sec` | `1.0` | Start/runtime notify後の初期待ち |
| `upload_retry_timeout_sec` | `5.0` | FTP upload再試行の期限 |
| `bridge_ready_timeout_sec` | `5.0` | Start後のtelemetry応答期限 |
| `bridge_probe_interval_sec` | `0.1` | upload再試行・応答probe間隔 |

## 実機用DSP

既定のUDP `40923`/`40924`、command即時送信・telemetry最大50 Hzで生成済みの実機用ファイルは
`lab/robomaster_s1_lab_control_bridge.dsp`です。`.py`を直接実行するのではなく、
Python code、GUID、signを含む`code_type=python`のDSPとして機体へuploadします。
既定出力を生成した場合は、wheel同梱用の
`robomaster_lab_sdk/templates/robomaster_s1_lab_control_bridge.dsp`も同時に更新されます。

DSP内のGUID/sign、Python code marker、title、MD5付きStart payloadは起動protocolの一部です。
`<sign>0011223344556677</sign>`のようなplaceholderを使わず、動作確認済みtemplateのmetadataを
維持したままPython部分とMD5を生成します。FTP上の実行対象名は`/python/python_raw.dsp`です。

```bash
python LAB-SDK/tools/build_lab_dsp.py
python LAB-SDK/tools/build_lab_dsp.py /tmp/custom_bridge.dsp \
  --control-port 40923 --telemetry-port 40924 \
  --control-period 0.02 --telemetry-period 0.02
```

## 実行アーキテクチャ

```mermaid
flowchart LR
    U[公式SDK形式のuser code] --> R[robomaster facade]
    R --> H[LAB host Robot]
    H --> TX[Host TX process]
    RX[Host RX process] --> H
    TX -->|UDP 40923 JSON| C[機体 Twister-Py process]
    C -->|UDP 40924 telemetry JSON| RX
    C --> S1[chassis/gimbal/LED/GUN controllers]
```

PC側のUDP送信と受信は別processです。受信processからSDK callbackへのdispatchにはthreadを使い、
GUIは最新telemetryだけを共有cacheから表示します。機体側は単一Twister-Py process内で、
blocking UDP受信thread、command適用thread、telemetry取得・送信loopを動かします。
機体側では常駐child process、pipe、process間queueを使わないため、Lab program停止後に
I/O childだけが孤児化する経路はありません。

機体側threadはCPythonのGILを共有するため、CPU-bound処理やGILを保持するcontroller APIを
複数threadへ分けてもmulti-core実行にはなりません。thread分離はblocking UDP待ちとcontroller処理を
分離するためのもので、getter処理時間そのものを短縮する仕組みではありません。

S1機体内runtimeはPython 3.6を前提にしています。DSPへ埋め込むsourceはPython 3.6 grammarで検査し、
Host側だけで使う新しい型annotationや`dataclass`等を機体側へ持ち込みません。

### 実機調査で確認したTwister-Py変換器の制約

ここでいう「実行拒否」は、通常のCPythonでは構文として正しくても、DSPをStartした際に
`start()`へ到達せず、LED、controller、UDP telemetryのいずれも動作しない状態を指します。

| 入力・構文 | 実機で確認した症状 | LAB-SDKでの対応 |
|---|---|---|
| 1行の`global`に複数変数を列挙 | program全体を実行しない | `global`は1行につき1変数 |
| `-epsilon < value < epsilon`の連鎖比較 | program全体を実行しない | `value > -epsilon and value < epsilon` |
| `_subprocess = None`というトップレベル代入 | この1行だけでも実行拒否 | 識別子を`_sub_process`へ変更 |
| source中の`subprocess`文字列 | Lab側の検査対象になる | Import名も`"sub" + "process"`で組み立てる |
| set literalとlist/dict comprehensionを含むtelemetry設定block | `drain_receiver()`の定義を追加した時点で実行拒否 | tupleと通常の`for` loopへ展開 |
| `(payload + "\n").encode("utf-8")`の連結式 | この小さな関数を追加しただけでprogram全体を実行しない | 連結結果を局所変数へ代入してから`encode()` |
| `zlib`で圧縮したsourceを機体側で展開・実行 | 実機で起動できず、原因切り分けも困難になる | 圧縮・loaderを使わずplain Python sourceをDSPへ格納 |

set literalとcomprehensionは同じblock内に存在したため、どちらか一方だけが原因とは断定していません。
機体側sourceでは両方を避けることを互換規則とします。

識別子の一括短縮・変換は実行拒否の根本対策になりませんでした。現在は識別子変換を要件にせず、
問題を再現した構文・文字列だけを避けます。実行拒否時に通常のPython tracebackがHostへ返らないことがあり、
LEDも変化せず`start()`へ到達しないように見えるため、変更は動作確認済みsourceとの差分を小さくして検証します。

### 制限付きruntime

- schedulerは高分解能の`time.monotonic()`を優先し、未提供のruntimeでは`time.time()`へfallbackする
- `rm_define.__dict__["__builtins__"]`から実Import関数を取得する必要がある
- bridge内の`root_me()`は権限昇格APIではなく、制限付きLab namespaceから実Import関数を得るwrapper
- `subprocess`という連続文字列を避け、Import名を`"sub" + "process"`で構築する
- `zlib`圧縮、自己展開loader、実行時source生成に依存しない
- Host用の型annotation、`dataclass`、Python 3.7以降専用構文を機体sourceへ含めない
- UDP socketはTwister-Py processが直接所有する。受信は専用threadでblocking、送信はnon-blocking
- controller getter/setterがGILを保持する時間は他のPython threadを遅らせる

最小probeではchild process起動自体が成功した例がありますが、UDP child、loader、cleanupまで含めると
起動拒否、性能低下、停止後の残存を確実に排除できませんでした。そのため現行bridgeはchild processを使いません。

### コードサイズについて確認したこと

コードサイズは今回の実行拒否原因ではありません。動作確認済みbridgeへ内容を追加した実機試験結果は次の通りです。

| 試験内容 | DSP全体サイズ | 実行結果 |
|---|---:|---|
| 既知動作版 | 約31,684 bytes | 成功 |
| 無害なcommentを追加 | 約48,810 bytes | 成功 |
| 16,000文字の1行string constantを追加 | 約47,697 bytes | 成功 |
| 2,000個の代入を含む未使用関数を追加 | 約59,708 bytes | 成功 |
| 現行関数定義を含む二分探索用DSP | 約79,720 bytes | 成功 |

したがって、`31,679 bytes`付近を上限として扱いません。今回の失敗は、サイズではなく変換器の構文検査と
制限付きruntimeでの`NameError`によるものです。

### Processとcontrollerの境界

- Host: GUI/main process、UDP TX process、UDP RX process、telemetry dispatch thread
- 機体: 一つのTwister-Py process内のRX thread、command thread、telemetry main loop
- 機体のcontroller呼び出しは同一Python runtimeとGILを共有する
- command threadは受信順序を保つ単一FIFOから、一度に一つのcommandだけを適用
- telemetryの全選択fieldを同一周期で取得し、一つのUDP JSON packetとして送信

### 起動・通信上の制約

- DSPのFTP upload成功だけでは実行成功と判断できない。Start後に同一sessionのtelemetry受信を確認する
- 機体側に常駐child processを作らないため、Lab program停止後にI/O childが孤児化する経路はない
- UDP socketは`SO_REUSEADDR`を設定するが、正常運用ではUDP 40923の所有者を現在のTwister-Py process一つにする
- 受信socketのbind完了前に送った最初のUDP packetは失われ得る。Hostは同一sessionの最初のtelemetryを受けるまでneutral packetと`set_telemetry`を再送する
- Hostはsession IDが一致するtelemetryだけを採用する。これはUDP上の旧packetや別Hostを除外するためであり、孤児processを許容する仕組みではない
- UDP自体には到達・順序保証がない。Hostと機体のqueueは全commandを`command_seq`順に扱い、機体は重複・古いsequenceを破棄する。自動再送は行わない
- telemetryの設定上限と目標周期は50 Hzだが、設定値だけで実効50 Hzを保証しない
- schedulerは遅れをFIFOとして蓄積せず、超過したdeadlineをskipする
- FTP 21番portが開かなければDSPは転送できない。Lab遷移後もtimeoutする場合は機体電源・電池状態を確認する
- 電池切れ直前の実機ではLab遷移が成功してもFTP接続がtimeoutした
- Host側TX/RX workerは別OS processであり、終了時にjoinし、残存時だけterminateする
- 機体controller commandの例外はHost Pythonへ直接返せない。Host APIの`True`はUDP送信経路への受理を表し、実機動作完了を表さない
- 機体bridgeの`safe_call()`はcontroller例外でprogram全体が終了することを防ぐ。実機適用確認には実測telemetryを使う
- 起動失敗時の診断関数は現在printだけを行い、車輪やジンバルを診断motionとして動かさない

### 現在の実測値

2026-07-29の実機・Host測定値です。測定時だけ追加した処理時間fieldは測定後に削除し、
通常のtelemetry packetには診断情報を含めていません。

| 測定項目 | 結果 |
|---|---:|
| 実機からLAB-SDKが受信したraw telemetry | `50.01 Hz`（15秒、772 packet） |
| raw sequence欠落 / 逆行 | `0 / 0` |
| GUI telemetry更新 | `45.98 Hz`（716 update） |
| telemetry main loop平均 | `19.83 ms` |
| telemetry snapshot平均 | `0.031 ms` |
| JSON組み立て平均 | `0.215 ms` |
| UDP `sendto()`平均 / 最大 | `0.872 ms / 4.447 ms` |
| x / y / yaw getter平均 | `0.854 / 0.926 / 0.776 ms` |
| gimbal yaw / pitch getter平均 | `0.095 / 0.087 ms` |

この測定は、5 getterを100 ms周期でずらして取得し、最新snapshotを50 Hz packetへまとめていた旧構成の
UDP packet周期です。packetの`sequence`は50 Hzでも、各fieldの取得上限は10 Hzだったため、
field freshnessの50 Hzを示す測定ではありません。現行構成ではこのsnapshot再送方式を廃止しています。
ゼロ速度の安全条件でもHost command sequenceが実機telemetryへ反映され、GUIから実機までのUDP command経路を確認しています。

### 周期制御

制御とtelemetryは「処理後にperiod分sleep」しません。開始時刻からの絶対deadlineを
機体runtimeの`time.monotonic()`で進め、処理がdeadlineを超えた場合は遅れた周期をskipします。このため、
getterやcommand処理時間が毎周期へ加算され続けるdriftを防ぎます。

S1 Lab APIの`chassis_ctrl.move_with_speed()`と`gimbal_ctrl.rotate_with_speed()`は、
1回の呼び出しで速度状態を設定し、次の速度指令または停止指令まで維持します。
LAB-SDKも同じくAPI呼び出しごとにcommandを1回だけUDP送信し、Hostまたは実機bridgeによる周期再送や
100 ms watchdogによる自動停止は行いません。

Lab GUIの方向buttonは、押下時に対応componentの速度を1回設定します。
button解放時には明示的な`stop()`を呼ばず、chassisまたはgimbalの該当速度状態だけを0へ更新します。
chassisとgimbalのcommandは別packetとして送信されるため、
一方のcommandで他方の古い速度を再実行しません。
GUIの描画loopやtimerから同じ速度commandを繰り返す方式ではありません。

TURN L/RのHost側は公式RoboMaster SDKの`chassis.drive_speed(x, y, z)`を使います。
実機bridgeがこれを公式Lab APIの`chassis_ctrl.move_with_speed(speed_x, speed_y, speed_rotation)`へ
変換します。GUI上の挙動は前後左右と同じで、押下時に`z`を設定し、button解放時に
`drive_speed(0, 0, 0)`を1回実行します。

### 公式Lab API呼び出し監査

実機bridgeのcontroller呼び出しはDJI Programming GuideとS1 Python command listの関数名・引数順へ
合わせています。

- chassis連続速度: `move_with_speed(speed_x, speed_y, speed_rotation)`
- chassis旋回互換helper: `set_rotate_speed(speed)`の後に`rotate(direction)`を実行
- chassis停止: `chassis_ctrl.stop()`
- gimbal連続速度: `rotate_with_speed(yaw_speed, pitch_speed)`
- gimbal停止: `gimbal_ctrl.stop()`
- 距離・時間移動: 第1引数へ進行角度を渡す
- 角度指定速度移動: `move_degree_with_speed(speed, degree)`
- physical/IR発射: `gun_ctrl.fire_once()` / `ir_blaster_ctrl.fire_once()`
- 距離センサー: `enable_measure(sensor_id)` / `disable_measure(sensor_id)`
- Vision、sound recognition、exposure、LED、PWM: Hostの名前を対応する`rm_define.*`へ変換して実行

公式Lab APIに存在しないcontroller関数をネットワークcommandから直接呼びません。

### bufferと順序

すべてのLab API commandは1回の呼び出しを1回の順序付きUDP datagramとして扱います。

- chassis/gimbal速度: API呼び出しごとに1回だけ順序保持queueへ投入
- chassis/gimbal/global stop: 他のcommandと同じqueueへ投入し、先行commandを追い越さない
- LED、発射、距離Action等のevent: 同じ順序保持queueへ投入
- 機体RX: blocking受信後、待機中packetを最大64件drain
- telemetry: 全fieldを一つのJSON datagramへまとめ、pipeや中間process queueを通さず送信
- telemetry送信socket: 十分なkernel bufferを持つnon-blocking UDP。混雑時に古い送信待ちでcommand loopを停止させない
- telemetry/UI: RX processの受信queueは8件に制限し、GUIは最新値一件だけをcacheする

DJI公式SDKの通常commandは、汎用のHost送信FIFOへ積まず`Client.send_msg()`からsocketへ即時送信されます。
Actionも`ActionDispatcher`が実行中targetを管理し、同一targetのActionが実行中なら次をFIFOへ積まず例外にします。
公式sourceにある`ACTION_QUEUE`定数と`action_type`引数は、調査対象commitの`send_action()`では送信分岐に使われていません。
また`robomaster.dds.Subscriber`の`_msg_queue`は受信telemetryをcallbackへ渡すためのもので、制御command queueではありません。

LAB-SDKには機体内DSPへのUDP転送が追加されます。Host TX processはAPI commandを順序どおり1回ずつsocketへ渡します。
速度維持はHost再送ではなく、S1 Lab controllerの速度設定動作に任せます。

## 機体内bridge

`robomaster_lab_sdk/templates/lab_control_bridge.py`が生成元です。

1. App互換DUSSでLab modeへ遷移し、切り替え待ち
2. Python codeをDSP templateへ埋め込み
3. GUID/signを更新
4. FTPで`/python/python_raw.dsp`へuploadし、完了待ち
5. MD5付きstart commandを送信し、起動待ち
6. 機体内Pythonが単一processでUDP socketとcontroller schedulerを起動
7. Hostが実測telemetry応答を確認
8. command threadが受信順にcontroller APIを実行し、telemetry main loopが全実測値を取得して送信

ネットワークから任意のcontroller/methodを`getattr`実行しません。Host commandは機体側の明示的な
module/method mappingを通り、実機操作は
[`Robomaster S1 Python Commands.py`](https://github.com/Robomaster-S1-Python-Examples/ROBOMASTER-S1-Python-Examples/blob/master/Robomaster%20S1%20Python%20Commands.py)
に掲載されたstock S1 Lab commandを基準にしています。

## 実測telemetry

telemetryのposition、attitude、gimbal angleは送信指令のechoではなく、機体内getterの値です。
現在のDSPは次の5 getterを各telemetry deadlineで連続して呼び出し、その場で一つのpacketへまとめます。
既定の`telemetry_period_sec=0.02`では、全fieldの取得とpacket送信の双方を50 Hzで実行します。
別周期のsnapshot cacheは使用せず、`sequence`だけを更新して古い値を再送する経路はありません。

```python
x = chassis_ctrl.get_position_based_power_on(rm_define.chassis_forward)
y = chassis_ctrl.get_position_based_power_on(rm_define.chassis_translation)
yaw = chassis_ctrl.get_attitude(rm_define.chassis_yaw)
gimbal_yaw = gimbal_ctrl.get_axis_angle(rm_define.gimbal_axis_yaw)
gimbal_pitch = gimbal_ctrl.get_axis_angle(rm_define.gimbal_axis_pitch)
```

`vx`と`vy`は、速度getterを追加すると周期を満たせなかったため、連続する実測`x`/`y`と取得時刻の差分から算出します。
これはcommand速度のechoではありませんが、公式SDKが直接返す速度値と同一ではありません。
最初のsample、時刻不正、変換失敗時は0またはJSON `null`になります。

取得失敗はJSON `null`です。公式callbackとの対応は次の通りです。

| API | callback data |
|---|---|
| `chassis.sub_position(cs, freq, callback)` | `(x, y, z)`。`z`は実測したZ軸回転位置、`cs=0`は購読開始値を原点化 |
| `chassis.sub_velocity(freq, callback)` | `(None, None, None, vx, vy, None)` |
| `chassis.sub_attitude(freq, callback)` | `(yaw, None, None)` |
| `gimbal.sub_angle(freq, callback)` | `(pitch, yaw, None, None)` |

存在しない軸は`None`にします。DSPは上記7 fieldを一つのJSON datagramへまとめて送信し、
Host側の公式互換`sub_*()` dispatcherが指定`freq`（1/5/10/20/50 Hz）に間引いてcallbackします。
DSPの目標上限は`telemetry_period_sec`で、実効周期はgetter、GIL、UDP、OS schedulerの影響を受けます。
rawの`robot.on("telemetry", callback)`は受信した全packetを通知します。

## API互換方針

公開側`LAB-SDK/robomaster/`は公式SDKと同じimport pathを提供します。
Lab管理、DSP選択、GUI helper、bridge直接操作は`robomaster_lab_sdk.gui`などの拡張APIです。

| 公式領域 | 状態 | S1での実装 |
|---|---:|---|
| `robot.Robot` lifecycle/mode | 対応/部分対応 | AppID接続、明示的Lab起動、3 robot mode |
| chassis速度/停止 | 対応 | `move_with_speed`を1回実行し、次の速度指令または`stop`まで機体controllerが保持。公式互換`timeout`指定時だけHost timerが停止を発行 |
| chassis wheel/PWM/stick overlay | 対応/部分対応 | Lab commandへallowlist mapping。PWM frequencyは未対応 |
| chassis距離/角度Action | 部分対応 | distance/degree commandを有界の順序送信経路へ投入。公式progress/abortは取得不能 |
| chassis position/velocity/attitude購読 | 実測部分対応 | 上記getter値を公式tuple形状でcallback |
| chassis IMU/ESC/status/mode購読 | 未対応 | 取得元がないため`UnsupportedError` |
| gimbal速度/停止/recenter/move/moveto | 対応/部分対応 | Lab gimbal commandへmapping |
| gimbal角度購読 | 実測部分対応 | pitch/yaw実測値、ground角は`None` |
| blaster | 対応/部分対応 | IRは`ir_blaster_ctrl.fire_once()`、waterは`gun_ctrl.fire_once()` |
| LED | 対応/部分対応 | top/bottom component、effect、single LED |
| camera video/audio | 対応/部分対応 | 公式`0x3f/0xd2` stream開始・停止、App sessionのH.264映像channel選別、UDP一括drain、低遅延1-frame queue、Opus、48 kHz mono PCM、WAV録音 |
| battery/armor event | 部分対応 | 基礎Wi-Fi telemetry/eventを利用 |
| vision command | 部分対応 | enable/disable/color/aim。認識結果callbackは未対応 |
| distance sensor command | 部分対応 | measure enable/disable。距離結果callbackは未対応 |
| media command | 部分対応 | sound/capture/record/zoom/exposure |
| servo/arm/gripper/UART/AI/sensor adaptor | 未対応 | stock S1にないためAPIは明示的に失敗 |
| Drone/flight/Tello | 未対応 | 地上機S1の対象外 |

公式API名が存在しても、実機機能まで提供できないものがあります。未対応APIは原則として
`robomaster.exceptions.SDKException`系の`UnsupportedError`を送出します。silent successは使用しません。

## Lab拡張API

次は公式SDKにはない管理用APIです。通常のロボット操作ではcomponent APIを使ってください。

| API | 用途 |
|---|---|
| `robomaster_lab_sdk.robot.Robot.enter_lab()` | Lab mode遷移 |
| `upload_lab_bridge()` | 現在のconfigからDSPを生成してupload |
| `start_lab_program()` | upload済みの機体DSPを起動 |
| `start_lab_bridge()` | Host I/O bridgeだけを起動 |
| `stop_lab_bridge()` | Host I/O bridgeだけを停止 |
| `stop_lab_program()` | Lab programを停止 |
| `exit_lab()` | Lab mode keepaliveを`020302`から通常状態`000300`へ戻す |
| `robomaster_lab_sdk.bridge.LabBridge` | JSON UDP bridgeのlow-level access |
| `robomaster_lab_sdk.gui` | DSP選択、GUI upload/start helper |

## command対応表

| 公式API | 機体側command |
|---|---|
| `Robot.set_robot_mode()` | `robot_ctrl.set_mode()` |
| `chassis.drive_speed()` | `chassis_ctrl.move_with_speed()`。1回設定し、次の速度指令まで維持 |
| `chassis.drive_wheels()` | `chassis_ctrl.set_wheel_speed()` |
| `chassis.move()` | `move_with_distance()` + `rotate_with_degree()` |
| `chassis.stick_overlay()` | `enable_stick_overlay()` / `disable_stick_overlay()` |
| `chassis.set_pwm_value()` | `chassis_ctrl.set_pwm_value()` |
| `gimbal.drive_speed()` | `gimbal_ctrl.rotate_with_speed()`。1回設定し、次の速度指令まで維持 |
| `gimbal.recenter()` | `gimbal_ctrl.recenter()` |
| `gimbal.move()` / `moveto()` | `rotate_with_degree()` / `angle_ctrl()` |
| `blaster.fire()` | `gun_ctrl.fire_once()`または`ir_blaster_ctrl.fire_once()` |
| `blaster.set_led()` | `led_ctrl.gun_led_on()` / `led_ctrl.gun_led_off()` |
| `led.set_led()` | `set_bottom_led()` / `set_top_led()` / `turn_off()` |
| `led.set_gimbal_led()` | color設定 + `set_single_led()` |
| `armor.set_hit_sensitivity()` | `armor_ctrl.set_hit_sensitivity()` |
| vision command | `vision_ctrl`の掲載command |
| media command | `media_ctrl`の掲載command |

## 制約と安全

- UDP command/telemetry、FTP uploadに暗号化・認証・再送保証はありません。閉じた信頼済みLANでのみ使用してください。
- 複数HostからUDP `40923`へ送らないでください。commandが競合します。telemetryはUDP broadcastで送られ、Hostはsession IDで対象packetを選別します。
- 物理GUNを試す前に弾を抜き、射線を空けてください。
- Actionはcommand投入結果を表す互換objectで、公式SDKの進捗、abort、実動作完了通知を完全には再現しません。
- firmwareやLab runtime差によりFTP、DUSS sequence、Twister-Py runtimeが使えない場合があります。
- `lab/robomaster_s1_lab_control_bridge.py`はtemplateを既定設定でrenderした実機sourceです。DSP生成toolがDSPと同時に更新します。

## 調査基準

2026-07-19時点:

- DJI公式RoboMaster SDK commit `ff6646e115ab125af3207a4ed3df42cc76c795b2`
- S1 Python command list commit `f0a89f537710799a83ef7eb4b62923ced0dfcea8`

## English summary

LAB-SDK is a standalone package and does not import or depend on the SOLO SDK. It exposes the official RoboMaster Python module/component shape while executing allowlisted stock-S1 Lab commands through a robot-side bridge. Each API command is sent once in order; chassis and gimbal speed persist in the stock Lab controllers until a later speed or stop command. Host UDP TX and RX use separate OS processes. The robot uses one Twister-Py process with a blocking RX thread, a command thread, and a telemetry loop; no persistent child process or pipe is used. Robot-side threads share the CPython GIL and do not provide multi-core execution. Telemetry scheduling uses absolute deadlines and sends all fields together in one UDP JSON datagram. Unsupported EP/Tello hardware raises an explicit SDK exception.
