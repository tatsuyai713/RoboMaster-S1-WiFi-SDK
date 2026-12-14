# RoboMaster S1 Wi-Fi SDK

RoboMaster S1をWi-Fi経由でPCから操作する非公式Python SDKです。機体にブリッジを登録しておくと、次回からは本体側面のボタンで起動し、PCから接続できます。毎回のファイル転送は不要です。

| やりたいこと | 使用するアプリ | 操作の流れ |
|---|---|---|
| 自作PythonをDSPとして保存する | `robomaster_s1_lab_app.py` | New DSP → 名前とコードを入力 → Save |
| 初めて本体ボタンに登録する | `robomaster_s1_lab_app.py` | Connect → Register Autonomous → 上書き確認 |
| 登録したブリッジを使う | `robomaster_s1_lab_app.py` | Connect → 本体ボタン → Start Bridge |
| LABで一時的に試す | `robomaster_s1_lab_app.py` | Connect → Enter Lab → Upload → Start → Start Bridge |
| 機体にプログラムを転送せず直接操作する | `robomaster_s1_sdk_app.py` | [SOLO SDKの手順](SDK/README.md) |

> [!IMPORTANT]
> **Register Autonomous は現在の自律プログラムの割り当てを置き換えます。** 元のプログラムを再登録できるように、必要なプロジェクトは純正アプリに残してください。登録操作だけでは走行を開始しません。

## WindowsでLABアプリを起動する

Python 3.10以降とTkinterが必要です。PowerShellでリポジトリのルートを開き、初回だけ次を実行します。ROS 2やWiresharkは不要です。

```powershell
py -3 -m venv .venv-lab
.\.venv-lab\Scripts\python.exe -m pip install -e "./LAB-SDK[media]" "Pillow>=10"
```

起動するときは次の1行を実行します。仮想環境の有効化は不要です。

```powershell
.\.venv-lab\Scripts\python.exe .\robomaster_s1_lab_app.py
```

<details>
<summary>Linuxでのセットアップと起動</summary>

Python 3.10以降とTkinterを用意します。Ubuntuでは必要に応じて `python3-venv` と `python3-tk` をインストールしてください。

```bash
python3 -m venv .venv-lab
.venv-lab/bin/python -m pip install -e "./LAB-SDK[media]" "Pillow>=10"
.venv-lab/bin/python robomaster_s1_lab_app.py
```

</details>

SOLOとLABはどちらも `robomaster` という名前で読み込むため、別々の仮想環境を使用してください。

## Pythonから新しいDSPを作る

**Program欄には `lab/programs/` にあるDSPだけが表示されます。** 一覧を開くとファイルが再読み込みされます。UploadとRegister Autonomousは選択したファイルを送信します。

機体が手元になくても作成・編集できます。アプリを起動し、Program欄の右側にある **New DSP** を押します。Nameに拡張子なしの名前（例 `あいさつ`）を入力し、エディターにPythonコードを記述します。

```python
print("Hello S1")
```

**Save** または **Ctrl+S** で `lab/programs/あいさつ.dsp` が作成され、Program欄に選択されます。既存のファイルを使う場合は **Import .py / .dsp** から読み込みます。DSPの取り込みはPythonコードだけを新しいプロジェクトにコピーします。

| 操作 | 結果 |
|---|---|
| Edit → Save | 同名なら確認後に更新。別名なら元のDSPを残して新規保存 |
| Delete | 確認後、選択した自作DSPをPCから削除。機体の割り当てと取り込み元は残る |
| Connect → Enter Lab → Upload → Start | 選択中のプログラムを転送し、PCから一時実行 |
| Connect → Register Autonomous | 選択中のプログラムを転送し、本体ボタンに割り当てる |
| Save + Register Autonomous | 接続中のエディターからローカル保存と登録を続けて実行。登録を取り消しても保存したファイルは残る |

自作プログラムは **Registration acknowledged** が表示されたら本体ボタンで起動します。通常のPythonプログラムには **Start Bridge は不要** です。PC操作用ブリッジに戻すには **LabBridge.dsp** を選び、再登録します。

コード内の `def start():` は省略できます。保存・転送時にはPythonの構文を確認し、関数を自動追加せずに入力したコードをDSPに格納します。従来の `def start():` を含むコードも使えます。PCではコードを実行しません。機体での実行結果までは確認できないため、内容を確認したコードだけを送信してください。配布用の `lab/programs/LabBridge.dsp` を除き、ユーザーが作成したDSPはGit管理外です。必要なDSPは別途バックアップしてください。

## 機体に接続する

1. S1とPCを相互通信できる同じWi-Fiに接続します。初めてWi-Fiを設定するときは[導入ガイド](docs/getting-started.md)を参照してください。
2. PCの純正RoboMasterアプリと他のSDKアプリを終了します。純正アプリがバックグラウンドに残っている場合もポートが競合します。
3. LABアプリの **Search** で機体を探し、**Robot IP** を確認します。IPアドレスが分かっていれば直接入力できます。
4. 下表の設定を確認して **Connect** を押します。ポートを変更した場合は、接続し直して設定を反映してください。

| 項目 | 初期値 | 用途 |
|---|---|---|
| Robot IP | 空欄 | 操作するS1のIPv4アドレス |
| AppID | `b6359877` | 機体の接続設定に合わせる8桁の16進数 |
| Local IP | `0.0.0.0` | PC側の待ち受けアドレス |
| Control UDP | `40923` | 機体側でPCからの操作を受け取るポート |
| Telemetry UDP | `42024` | PC側で機体からの状態を受け取るポート |

> [!WARNING]
> 初回は車輪を浮かせ、停止操作を確認してから低速で試してください。ブリッジのUDP通信とFTP転送には暗号化がありません。信頼できる閉じたネットワークで使用してください。

## PC操作用ブリッジを初めて登録する

1. 接続後、Program欄で **LabBridge.dsp** を選び、**Register Autonomous** を押します。通常の **Enter Lab** や **Upload** を先に押す必要はありません。
2. 確認画面で機体のIPアドレスを確認し、上書きする場合だけ **Yes** を選びます。
3. **Registration acknowledged** が表示されるまで待ちます。ここまでで、転送したプログラムの照合と登録に機体が応答しています。
4. 本体側面の自律プログラムボタンを押してから **Start Bridge** を押します。**Host bridge running** と表示され、**Lab Telemetry** の `seq` が更新されることを確認します。

[LabBridge.dsp](lab/programs/LabBridge.dsp) は編集・削除できる通常のファイルです。登録時にコードやポート番号は書き換えません。UDPポートを変える場合は **Edit** で冒頭の `COMMAND_PORT` と `TELEMETRY_PORT` を変更・保存し、画面にも同じ値を指定して再接続・再登録してください。

## 登録済みブリッジを次回から使う

**Connect → 本体側面のボタン → Start Bridge** の順に操作します。すでに機体でブリッジが動いている場合は、本体ボタンをもう一度押さずに **Start Bridge** を選びます。

- **Start** は通常のLABプログラムをPCから起動します。自律版の起動には使いません。
- **Start Bridge** はPC側の通信を開始し、この接続に対応するテレメトリを待ちます。
- **Stop Bridge** はPC側の通信を停止します。登録を消去する操作ではありません。機体の停止を確認してから **Disconnect** を押してください。
- 通常のLAB起動で終了するときは **Stop Bridge → Stop Program → Exit Lab → Disconnect** の順に操作します。

再登録が必要になるのは、機体に埋め込むUDPポートやブリッジのコードを変更したとき、または別の自律プログラムを割り当てたときです。PCの再起動だけなら再登録は不要です。

## うまくいかないとき

| 症状 | 確認すること |
|---|---|
| Searchで `WinError 10013` | 純正アプリがUDP 45678を使用していないか確認します。Control UDPやTelemetry UDPを変更しても検索ポートは変わりません。 |
| Start Bridgeで `rx-fatal`、`WinError 10013` または `10048` | PC側のTelemetry UDPを確認します。他の受信アプリを終了するか、空いているポートに変更します。変更した場合はそのポートで再登録し、本体ボタンで起動し直してください。次回も同じ番号を指定します。 |
| Searchに機体が出ない | 同一ネットワークにいるか、Wi-Fiの端末間通信が許可されているかを確認します。Robot IPの直接入力も試せます。 |
| Connectに失敗する | Robot IP、AppID、他のアプリとの競合を確認します。機体との制御通信は通常PC側UDP 10609、機体側UDP 10607を使用します。 |
| Registration unconfirmed | Logのエラーを確認します。FTPではTCP 21とデータ接続を使います。転送完了だけでは登録まで成功したか判断できません。 |
| Start Bridgeがタイムアウトする | 本体でプログラムが起動しているか、登録時のUDPポートと現在の設定が一致しているか、PCで受信が許可されているか確認します。 |
| 以前のプログラムに戻したい | LABアプリを切断・終了し、純正アプリから元のプロジェクトを自律プログラムとして再登録します。 |

Windowsで検索ポートを使用しているプロセスを調べるには、PowerShellで次を実行します。

```powershell
Get-NetUDPEndpoint -LocalPort 45678 -ErrorAction SilentlyContinue |
    ForEach-Object { Get-Process -Id $_.OwningProcess } |
    Select-Object Id, ProcessName
```

詳しい切り分けは[トラブルシューティング](docs/troubleshooting.md)を参照してください。

## Pythonから使う

LAB用仮想環境で次の例を実行します。IPアドレスは実際の機体に合わせてください。登録済みのブリッジに接続する例です。

```python
from robomaster import robot

s1 = robot.Robot(robot_ip="192.168.23.149", appid="b6359877", telemetry_port=42024)
try:
    if not s1.initialize(conn_type="sta", proto_type="udp"):
        raise RuntimeError("機体に接続できませんでした")
    input("本体ボタンでブリッジを起動してからEnterを押してください")
    s1.start_lab_bridge(externally_started=True)
    input("テレメトリを受信しました。EnterでPC側の通信を終了します")
finally:
    s1.close()
```

リポジトリのルートからPythonでLabBridge.dspを登録する場合は、接続成功後に一度だけ `digest = s1.register_autonomous_bridge()` を呼びます。**APIからの登録にはGUIの上書き確認がありません。** 戻り値は送信したDSPのMD5です。通常の起動処理と分けてください。

## 検証範囲と開発資料

純正アプリでの転送・登録・実行時の通信を記録し、SDKではその応答を再現したテストを行っています。配布するLabBridge.dspについて、実機への上書き、電源再投入後の本体ボタン起動、PCとの接続は未検証です。

LABのテストはリポジトリのルートから実行できます。

```powershell
.\.venv-lab\Scripts\python.exe -m unittest discover -s LAB-SDK/tests
```

| 資料 | 内容 |
|---|---|
| [LAB-SDK](LAB-SDK/README.md)・[API](docs/lab-sdk-api.md) | Lab制御、テレメトリ、対応する機能 |
| [Labライフサイクル](docs/lab-lifecycle.md) | 一時起動と本体ボタン起動、接続・終了手順 |
| [SOLO SDK](SDK/README.md)・[API](docs/sdk-api.md) | PCからの直接制御 |
| [通信仕様](docs/protocol.md)・[システム構成](docs/architecture.md) | 使用ポート、通信経路、プロセス構成 |
| [開発ガイド](docs/development.md) | テスト、DSP生成、変更時の確認項目 |

## ROS 2との連携

ROS 2ドライバは別リポジトリの [robomaster_ros](https://github.com/tatsuyai713/robomaster_ros) で管理しています。ROS 2側がこのSDKをサブモジュールとして参照します。ROS 2、キーボード操作、DualSenseの導入はリンク先のREADMEを参照してください。

## ライセンス

リポジトリのルートにプロジェクト全体を対象とする `LICENSE` はありません。再配布・派生利用の条件は権利者に確認してください。
