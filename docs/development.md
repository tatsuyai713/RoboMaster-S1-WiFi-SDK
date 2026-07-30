# 開発・検証ガイド

## 1. 対象

この文書は、SDK、LAB-SDK、GUI、DSP template、ROS連携を変更する保守者向けです。利用だけなら[導入ガイド](getting-started.md)を参照してください。

## 2. ソース配置

### SOLO

| パス | 責務 |
|---|---|
| `SDK/robomaster/` | 公式SDK風facadeと定数 |
| `SDK/robomaster_s1_sdk/robot.py` | lifecycle、session、receive loop、component集約 |
| `protocol.py` | payload生成、media分類、telemetry decode |
| `transport.py` | outer envelope、DUSS、CRC、SOLO sequence |
| `discovery.py` / `qr.py` | discovery、AppID、QR |
| `chassis.py` / `gimbal.py` | motion |
| `camera.py` / `audio.py` | media |
| `settings.py` | S1 App固有設定 |
| `SDK/tests/` | API contract、GUI parity、ROS compatibility、audio |

### LAB

| パス | 責務 |
|---|---|
| `LAB-SDK/robomaster/` | 公式SDK風facade |
| `robomaster_lab_sdk/base/` | 独立したApp互換基礎transport |
| `robomaster_lab_sdk/robot.py` | Lab lifecycle、FTP、program、component集約 |
| `bridge.py` | Host TX/RX process、JSON、session、queue |
| `subscription.py` | frequency制限とcallback dispatch |
| `program.py` | DSP render、metadata、MD5、FTP |
| `templates/lab_control_bridge.py` | 機体側command mappingとtelemetry |
| `LAB-SDK/tests/` | lifecycle、process、motion、API contract、独立性、ROS |
| `LAB-SDK/tools/` | DSP生成と実機確認helper |

`SDK/build/`、`LAB-SDK/build/`、`*.egg-info`がローカル生成されていても、正規ソースとして編集しません。

## 3. 開発環境

各distributionを別virtualenvでテストします。

```bash
python -m venv .venv-solo-dev
source .venv-solo-dev/bin/activate
python -m pip install -e ./SDK
python -m unittest discover -s SDK/tests -v
```

```bash
python -m venv .venv-lab-dev
source .venv-lab-dev/bin/activate
python -m pip install -e ./LAB-SDK
python -m unittest discover -s LAB-SDK/tests -v
```

リポジトリ直下のGUIをimportするテストでは、rootが`PYTHONPATH`に必要な場合があります。

```bash
PYTHONPATH=.:SDK python -m unittest discover -s SDK/tests -v
PYTHONPATH=.:LAB-SDK python -m unittest discover -s LAB-SDK/tests -v
```

## 4. Test suiteの意味

### SOLO

- `test_official_api_contract.py`: facade signatureとSDK GUIの公開API使用。
- `test_gui_motion.py`: GUI motionと停止。
- `test_unified_parity.py`: 統合GUIにある実機機能がSDK経路から欠落していないこと。
- `test_audio.py`: Opus/PCM、queue、送信。
- `test_ros_compat.py`: `robomaster_ros`が期待するprivate/public shape。

### LAB

- `test_official_api_contract.py`: 公式component method集合、signature、media。
- `test_lab_lifecycle.py`: DUSS順序、登録済み再start、exit。
- `test_host_process_bridge.py`: TX/RX process、session、queue、終了。
- `test_motion_state.py`: motion送信回数、timeout、stop。
- `test_lab_bridge_template.py`: 機体mapping、scheduler、telemetry。
- `test_lab_gui_processes.py` / `test_lab_gui_motion.py`: GUI processと操作。
- `test_sdk_independence.py`: SOLO packageへの依存がないこと。
- `test_ros_compat.py`: ROS用互換shape。

実機不要の回帰テストに加え、protocolやlifecycle変更は必ず安全条件を整えた実機で確認します。

## 5. DSP生成

機体側sourceを変更したら、DSPを再生成します。

```bash
python LAB-SDK/tools/build_lab_dsp.py
```

既定出力:

- `lab/robomaster_s1_lab_control_bridge.dsp`
- `lab/robomaster_s1_lab_control_bridge.py`
- wheelへ同梱する`LAB-SDK/robomaster_lab_sdk/templates/robomaster_s1_lab_control_bridge.dsp`

custom出力:

```bash
python LAB-SDK/tools/build_lab_dsp.py /tmp/custom_bridge.dsp \
  --control-port 40923 \
  --telemetry-port 40924
```

生成後:

1. DSP内にPython sourceが埋め込まれている。
2. GUID、sign、marker、titleが有効。
3. Host configとportが一致。
4. package dataにtemplateが含まれる。
5. `test_lab_bridge_template.py`が通る。
6. FTP転送後にtelemetry確認まで成功する。

機体sourceはPython 3.6互換を維持します。Host用の`dataclass`、`X | Y`型、match、その他の新構文をDSP sourceへ入れません。

## 6. API変更

公開APIを変更する場合:

1. DJI公式SDK風facadeとS1固有APIを分ける。
2. 公式methodのparameter名とdefaultを維持する。
3. 実機mappingがない機能をsilent successにしない。
4. 戻り値が送信受理か物理完了かを明記する。
5. SOLOとLABの両方に同名APIがある場合、それぞれの状態を更新する。
6. API contract testを更新する。
7. `docs/sdk-api.md`または`docs/lab-sdk-api.md`を更新する。

stock S1にないEP/Tello hardwareは、import互換と実機対応を明確に区別します。

## 7. Protocol変更

### SOLO

- 現在sessionからouter headerを生成する。
- length、CRC、sequenceを再計算する。
- directとcontrol tickを混同しない。
- stop/neutral packetを確認する。
- media channel分類が短い最終fragmentを拒否しないことを確認する。

### LAB

- HostとDSP templateのJSON fieldを同時に変更する。
- session ID検査を維持する。
- `command_seq`の重複・逆行排除を維持する。
- queueを無制限にしない。
- 任意module/method実行を導入しない。
- start成功はtelemetryで確認する。
- 未取得telemetryをcommand stateで補完しない。

## 8. 実機検証

順番:

1. 車輪を浮かせ、GUNを空にする。
2. 接続とstopだけを確認する。
3. 最小速度を短時間だけ送る。
4. Chassis、Gimbalを別々に確認する。
5. telemetryの値・軸・符号を確認する。
6. mediaをmotionと分けて確認する。
7. LABではupload、start、bridge、stop、restart、exitを個別に確認する。
8. process/socketが終了後に残っていないことを確認する。

実機未確認のpacket候補は公開component APIへ追加しません。

## 9. ドキュメント変更

文書は次の責務に分けます。

- root README: 選択、最短導入、索引。
- SDK README: distribution単体の入口。
- `docs/getting-started.md`: 初回利用。
- API文書: 公開挙動、戻り値、対応状況。
- architecture/protocol: 内部設計と通信境界。
- lifecycle: LAB状態操作。
- troubleshooting: 安全と問題解決。

解析過程、時系列の試行錯誤、未検証の仮説、個別packet captureの長い列は正規利用者文書へ含めません。確定した挙動だけを現在形で記述し、実装またはテストへの参照を添えます。

## 10. リリース前チェック

```bash
PYTHONPATH=.:SDK python -m unittest discover -s SDK/tests -v
PYTHONPATH=.:LAB-SDK python -m unittest discover -s LAB-SDK/tests -v
python LAB-SDK/tools/build_lab_dsp.py --help
```

機体templateを変更したリリースでは`python LAB-SDK/tools/build_lab_dsp.py`を実行し、生成差分を検査してください。

追加で:

- fresh virtualenvへwheel/sourceをinstallできる。
- SOLOとLABを別環境でimportできる。
- Markdownの相対linkが存在する。
- READMEのsampleが実API signatureと一致する。
- 機密情報やQR画像を含まない。
- `git status`で生成物と意図した変更だけになっている。
