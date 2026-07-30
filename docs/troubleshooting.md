# 安全・トラブルシューティング

## 1. 安全チェック

接続前:

- バッテリー残量を確認する。
- 機体を安定した台へ載せ、車輪を浮かせる。
- 物理弾を抜く。
- Gimbalと車輪の可動範囲に物を置かない。
- Emergency Stopまたは電源へ手が届くようにする。
- S1とPC以外から制御packetが届かない閉じたLANを使う。

コード:

- motionは低速から始める。
- `try/finally`でstopとcloseを行う。
- callbackで長時間blockしない。
- `True`やAction完了を物理動作完了と見なさない。
- 接続断後に古いstateが残る前提で、再接続直後にneutral/stopする。

## 2. S1が見つからない

確認順:

1. PCとS1が同じWi-Fiへ参加している。
2. APのclient isolationが無効。
3. OS FirewallがUDP `56789`、`45678`を遮断していない。
4. VPN、Docker bridge、複数NICの優先経路がbroadcastを奪っていない。
5. `local_ip`へ正しいNICのIPを指定する。
6. S1のIPが分かる場合は`robot_ip`を明示する。

```python
from robomaster_s1_sdk import discover_robots
print(discover_robots(timeout=5.0))
```

Discoveryが空でも、IP指定とAppID claimが成功すれば接続できる場合があります。

## 3. AppID claimが失敗する

- QR生成時と`Robot(appid=...)`のAppIDが一致しているか確認する。
- AppIDは例の値を盲目的に使わず、S1へ設定した値を使う。
- 公式Appや別Hostが同じS1へ接続中なら終了する。
- S1とPCを再起動し、古いsessionを切る。
- `debug=True`でdiscovery/claim logを確認する。

Wi-Fi QR画像には認証情報が含まれるため、診断時に公開issueへ添付しないでください。

## 4. 接続するが動かない

### SOLO

- `initialize()`の後に`enter_solo()`を呼んだか。
- `robot.connected`と`robot.solo_enabled`を確認する。
- `drive_speed()`の値が小さすぎないか。
- timeout直後に停止していないか。
- バッテリー、車輪lock、機体modeを確認する。

### LAB

- `enter_lab()`、`upload_lab_bridge()`、`start_lab_program()`、`start_lab_bridge()`を順番に呼んだか。
- `start_lab_bridge()`がtelemetry確認まで成功したか。
- Host bridgeを止めた後にcomponent APIを呼んでいないか。
- UDP `40923`が別processに使われていないか。
- 同じS1を複数Hostが操作していないか。

## 5. LABのFTP uploadが失敗する

症状:

- connection refused
- timeout
- EOF
- FTP error

確認:

1. `enter_lab()`が完了している。
2. TCP `21`がFirewallで許可されている。
3. PCからS1 IPへrouteがある。
4. S1バッテリーが十分。
5. `upload_retry_timeout_sec`を長くする。
6. 以前の失敗後は`close()`して接続し直す。

```python
from robomaster_lab_sdk.config import LabSdkConfig

config = LabSdkConfig(upload_retry_timeout_sec=10.0)
```

FTP成功はprogram起動成功ではありません。その後のstartとtelemetry確認が必要です。

## 6. `start_lab_bridge()`がtimeoutする

このtimeoutは、Hostが現在sessionのtelemetryを受信できなかったことを表します。

- `start_lab_program()`を先に呼んだか。
- UDP `40923`と`40924`を双方向に許可したか。
- custom portでDSPとHost設定が一致しているか。
- 古いLab/GUI processがportを保持していないか。
- S1 Lab runtimeが対応しているか。
- `bridge_ready_timeout_sec`を無線環境に合わせて延ばす。
- DSPを再生成・再uploadする。

失敗時にはLAB-SDKがprogram停止を試みます。状態不明なら`stop_lab_bridge()`、`stop_lab_program()`、`close()`を呼び、新しい`Robot` objectで標準起動手順を実行してください。

## 7. Commandが欠落・順序違いに見える

LAB commandはUDPです。自動再送や到達保証はありません。

- Wi-Fi signalとpacket lossを確認する。
- Host/機体のCPU負荷を下げる。
- APIを極端な高頻度で呼ばない。
- GUI timerから同じcommandを無制限に連打しない。
- 発射やActionを通信品質の保証が必要な用途に使わない。

`command_seq`は重複と古いpacketを除外しますが、欠落を復元しません。

## 8. 機体が停止しない

直ちに:

1. アプリのEmergency Stopを使う。
2. Chassis stopとGimbal zeroを送る。
3. 反応しなければ機体電源を安全に切る。

SOLO:

```python
s1.chassis.stop()
s1.gimbal.stop()
s1.exit_solo()
```

LAB:

```python
s1.chassis.stop()
s1.gimbal.drive_speed(pitch_speed=0.0, yaw_speed=0.0)
s1.stop_lab_bridge()
s1.stop_lab_program()
```

速度設定は次の指令まで維持され得ます。PC processのkillやWi-Fi断が安全停止を保証する設計にはしないでください。

## 9. 映像が出ない

- `start_video_stream()`を先に呼ぶ。
- UDP `40921`とcontrol UDPを許可する。
- PyAVがimportできることを確認する。
- `resolution="720p"`で試す。
- 最初のSPS/PPS到着まで待つ。
- `strategy="newest"`でtimeoutを2〜5秒へ延ばす。
- 公式Appや別Hostのvideo streamを停止する。

```python
frame = s1.camera.read_video_frame(timeout=5.0, strategy="newest")
print(frame)
```

raw H.264が必要ならSOLOの`read_h264_chunk()`で受信有無を切り分けられます。

## 10. 音声が出ない

S1からHost:

- `start_audio_stream()`が`True`か。
- Opus packetを`read_audio_opus()`で受信できるか。
- sample rateを48 kHzにする。
- 録音結果が空なら受信packetとdecoderを切り分ける。

HostからS1:

- `sounddevice`と入力deviceを確認する。
- microphone permissionをOS設定で許可する。
- file decodeにPyAVが使えるか。
- 音量設定とS1 mute状態を確認する。

## 11. `UnsupportedError` / `NotImplementedError`

これは故障ではなく、そのbackendで正しい実機mappingがない機能を明示しています。

- SOLO: 主に`NotImplementedError`
- LAB: 主に`robomaster.exceptions.SDKException`系`UnsupportedError`

対応状況は[SOLO SDK API](sdk-api.md)または[LAB-SDK API](lab-sdk-api.md)を確認してください。例外を握りつぶして成功扱いにしないでください。

## 12. ImportしたSDKが意図と違う

```bash
python -c "import robomaster, pathlib; print(pathlib.Path(robomaster.__file__).resolve())"
python -m pip list | grep -i robomaster
```

SOLOとLABを同じ環境へ入れた場合は、両方を削除して対象だけを再インストールします。

```bash
python -m pip uninstall -y robomaster-s1-wifi-sdk robomaster-s1-lab-sdk robomaster
python -m pip install ./SDK        # または ./LAB-SDK
```

## 13. 問題報告に含める情報

- OS、Python version
- 使用backend（SOLO/LAB）とinstall元
- S1 firmware versionが分かる場合はその値
- 接続方式、S1/Host IPの最後のoctetだけを伏せた構成
- 実行した最小コード
- exception traceback
- `debug=True`の必要部分
- 再現頻度

含めないもの:

- Wi-Fi password
- QR画像
- private network全体のpacket capture
- 個人情報を含む音声・映像
- 公開不要なAppIDや機体識別情報
