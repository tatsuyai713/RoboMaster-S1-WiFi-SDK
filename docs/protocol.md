# 通信仕様

## 1. 適用範囲

この文書は、現在のSOLO SDKとLAB-SDKが使用する通信境界を説明します。公開APIの使い方ではなく、実装を保守・診断するための資料です。

本実装はpacket capture全体を再送しません。接続ごとにsession、tick、sequence、長さ、CRCを生成し、確認済みのpayloadだけを送ります。

## 2. 用語

| 用語 | 意味 |
|---|---|
| AppID | S1 App互換接続でHostを識別する8文字ID |
| Header8 | AppIDとQR生成で使う8-byte表現 |
| Outer envelope | UDP `10607`上でDUSSやcontrolを包むS1 App互換frame |
| DUSS | DJI機器内部で使われるcommand frame |
| Direct packet | 個別DUSS commandを包むouter packet |
| Control packet | 保持中の走行・Gimbal controlを包むouter packet |
| Lab DSP | S1 Lab runtimeへFTP転送するprogram container |
| LabBridge | Hostと機体DSP間のJSON/UDP bridge |

## 3. ポート

| Transport | 方向 | 用途 |
|---|---|---|
| UDP `56789` / `45678` | S1 ↔ Host | discovery、AppID claim |
| UDP `10607` | Host ↔ S1 | outer envelope、DUSS、control、応答 |
| UDP `40921` | S1 → Host | H.264 video payload |
| UDP `40922` | S1 → Host | audio payload |
| TCP/FTP `21` | Host → S1 | Lab DSPを`/python/python_raw.dsp`へ転送 |
| UDP `40923` | Host → 機体Lab DSP | LAB command JSON |
| UDP `40924` | 機体Lab DSP → Host | LAB telemetry JSON |

S1 firmwareやApp sessionによってmediaがcontrol socketへ多重化される場合があります。受信側は固定portだけでなくpacket channelを検査します。

## 4. Wi-Fi QR

`robomaster_s1_sdk.qr`はSSID、password、AppIDからS1用QR payloadを生成します。

```python
from robomaster_s1_sdk import build_wifi_qr_data, save_qr

data = build_wifi_qr_data("SSID", "PASSWORD", "b6359877")
save_qr(data.qr_text, "wifi.png")
```

QR payloadと画像はsecretとして扱います。SDKはQRをS1へ直接送信せず、利用者がS1 cameraへ提示します。

## 5. DiscoveryとAppID claim

1. HostはS1 broadcastを期限付きで待つ。
2. messageからIP、AppID/state情報を抽出する。
3. 指定AppIDのclaim packetを返す。
4. S1からの応答を確認する。
5. 解決したIPでcontrol sessionを開始する。

同じAppIDを複数Hostからclaimしないでください。Discoveryが見えない場合は`robot_ip`を指定できますが、AppID claim自体は必要です。

## 6. Outer session

`Dc68Envelope`がsessionとtick stateを管理します。

- DirectとControlは独立したtick更新規則を持つ。
- packet indexとsequenceは送信ごとに更新する。
- length/check fieldは完成payloadから計算する。
- sessionは現在接続から作り、過去captureの固定値を使わない。

outer packetには、種類、session、channel、tick、長さ、DUSS payloadなどが含まれます。field layoutと生成処理の正規実装は`SDK/robomaster_s1_sdk/transport.py`と`protocol.py`です。LAB-SDKの基礎transportは`LAB-SDK/robomaster_lab_sdk/base/`に同等実装を持ちます。

## 7. DUSS frame

DUSS frameは次の情報を持ちます。

- frame markerとlength
- sender、receiver
- sequence
- attribute
- command set、command ID
- payload
- header CRC、frame CRC

CRCとsequenceは送信時に生成します。アプリケーションからraw `send_duss()`を使うと、機体を意図せず動かす可能性があります。公開component APIにmappingがある場合はそちらを使ってください。

## 8. SOLO状態

### Enter

SOLO開始は単一commandではなく、mode、能力、GUN/LED設定、neutral controlなどの確認済みsequenceで構成されます。完了後はSOLO keepaliveとcontrol state送信を維持します。

### Control

- Chassisは`x`、`y`、`z`からpayloadを生成。
- Gimbalはpitch/yaw速度からpayloadを生成。
- 定義済みの前後左右・停止は確認済みcontrol payloadを使う。
- ChassisとGimbalの保持stateを定期送信する。
- stop時はneutralへ更新し、古い速度stateを再送しない。

### Exit

neutral controlを設定し、SOLO終了sequenceを送り、mode keepaliveを通常状態へ戻します。

## 9. Media

### Video

- stream controlはDUSS `0x3f/0xd2`系sequenceを使う。
- H.264 fragmentはvideo channelだけを選別する。
- decoderはSPS/PPSを含むparameter setまで待って開始する。
- decoder input overflow時は古いchunkを破棄しdecoderをresetする。
- 完成frame queueは最新1枚。

対応解像度は公開API上`720p`と`1080p`です。LAB facadeには公式互換上の制限があるため、利用するclassのAPIを確認してください。

### S1からHostへのAudio

- S1 payloadはOpusとして扱う。
- `read_audio_opus()`はcompressed packetを返す。
- `read_audio_frame()`は48 kHz、mono、signed 16-bit PCMへdecodeする。
- WAV録音は1 channel、16-bit、48 kHz。

### HostからS1へのAudio

- Host音声を48 kHz mono PCMへ変換する。
- audio TX sessionを開始する。
- blockを実時間に合わせて送る。
- microphone/file終了時にTX sessionを停止する。

## 10. LAB modeとDSP

LAB-SDKの正規順序は次です。

1. App互換接続
2. Lab mode keepaliveへの切替
3. metadataとupload size送信
4. FTP転送
5. MD5付きcontent登録
6. runtime metadata/notify
7. start request
8. Host bridge開始
9. 同一sessionのtelemetry確認
10. armとneutral stop

DSPを再変更しない再startでは、登録sequenceを繰り返さずstart requestだけを送ります。`exit_lab()`はDSP登録を削除しません。

## 11. LAB JSON command

Hostは1 API呼び出しを1 JSON datagramとしてUDP `40923`へ送ります。概念上のfieldは次です。

```json
{
  "session_id": "host-session",
  "command_seq": 42,
  "module": "chassis",
  "method": "drive_speed",
  "params": {"x": 0.2, "y": 0.0, "z": 0.0}
}
```

実際のserializerとfield追加は`bridge.py`およびDSP templateを正とします。

機体側は:

- sessionを検査する。
- `command_seq`が古い・重複するpacketを破棄する。
- module/methodの固定mappingを選ぶ。
- 数値を上限へclampする。
- 対応するcontroller APIを1回呼ぶ。
- 任意のPython objectやmethodをネットワーク名から解決しない。

UDPなので到達、順序、再送はtransportとして保証されません。sequenceは重複・逆行を除外するためのもので、欠落を再送する仕組みではありません。

## 12. LAB telemetry

機体からUDP `40924`へJSON datagramを送ります。概念上は次の情報を持ちます。

```json
{
  "session_id": "host-session",
  "sequence": 120,
  "time_ms": 123456,
  "rx_command_seq": 42,
  "x": 0.1,
  "y": 0.0,
  "yaw": 2.5,
  "vx": 0.02,
  "vy": 0.0,
  "gimbal_yaw": 10.0,
  "gimbal_pitch": -2.0
}
```

- Getter失敗値は`null`。
- Hostは現在sessionだけを受理する。
- sequenceは欠落・逆行の診断に使える。
- packetは最新値として扱い、無制限に蓄積しない。
- 指定50 Hzは目標上限であり、実効値を保証しない。

## 13. 実装時の不変条件

- 過去sessionのouter header、tick、sequenceを固定再生しない。
- DUSS CRCをpayload変更後に再計算する。
- 解析・実機確認できていないcommandを対応済みAPIとして送信しない。
- stopを通常commandと同じ順序境界で扱う。
- callbackやGUI描画の遅延をmedia/control queueへ無制限に蓄積しない。
- LABの任意method実行を許可しない。
- FTP成功だけで機体program起動成功としない。telemetryを確認する。
- 未取得telemetryをcommand echoで補わない。

## 14. 仕様変更の場所

| 対象 | 正規実装 |
|---|---|
| SOLO protocol helper | `SDK/robomaster_s1_sdk/protocol.py` |
| SOLO outer/DUSS/control | `SDK/robomaster_s1_sdk/transport.py` |
| SOLO lifecycle | `SDK/robomaster_s1_sdk/robot.py` |
| LAB基礎transport | `LAB-SDK/robomaster_lab_sdk/base/` |
| Host LAB JSON/queue/process | `LAB-SDK/robomaster_lab_sdk/bridge.py` |
| LAB lifecycle/FTP/start | `LAB-SDK/robomaster_lab_sdk/robot.py` |
| DSP生成 | `LAB-SDK/robomaster_lab_sdk/program.py` |
| 機体command mapping | `LAB-SDK/robomaster_lab_sdk/templates/lab_control_bridge.py` |

protocol文書と実装が矛盾した場合は、テスト済みの現行実装を基準に文書を更新してください。
