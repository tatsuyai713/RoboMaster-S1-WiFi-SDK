# ドキュメント案内

このディレクトリは、実装済みのSOLO SDKとLAB-SDKを利用・保守するための正規ドキュメントです。記載内容は現在のソースコード、公開API、テストを基準にしています。

## 利用者向け

| 文書 | 読む目的 |
|---|---|
| [導入ガイド](getting-started.md) | 初回準備、接続方式、インストール、最初の実行 |
| [SOLO SDK API](sdk-api.md) | `SDK/`の公開API、戻り値、制限 |
| [LAB-SDK API](lab-sdk-api.md) | `LAB-SDK/`の公式互換API、対応・未対応範囲 |
| [Labライフサイクル](lab-lifecycle.md) | 接続、Lab遷移、DSP転送、起動、停止の正しい順序 |
| [安全・トラブルシューティング](troubleshooting.md) | 安全条件、接続・映像・音声・FTP・UDPの問題解決 |

## 設計・保守者向け

| 文書 | 読む目的 |
|---|---|
| [システム構成](architecture.md) | コンポーネント、プロセス、状態、データフロー |
| [通信仕様](protocol.md) | 使用ポート、AppID、outer envelope、DUSS、メディア、Lab bridge |
| [開発・検証ガイド](development.md) | ソース配置、テスト、DSP生成、変更時の確認項目 |

## SDK固有の入口

- [SOLO SDK README](../SDK/README.md)
- [LAB-SDK README](../LAB-SDK/README.md)
- [ROS 2 README](https://github.com/tatsuyai713/robomaster_ros)

## 表記

- **対応**: 公開APIから実機処理まで接続されている。
- **部分対応**: 実機処理はあるが、公式SDKの全引数、全field、進捗、完了通知の一部を再現しない。
- **未対応**: 明示的な例外、`False`、または未取得を返し、成功を装わない。
- **S1拡張**: DJI公式Host SDKにはない、本プロジェクト固有の機能。

通信packetの固定値や内部helperは公開APIではありません。アプリケーションからは原則として`robomaster` facade、S1固有機能が必要な場合だけ`robomaster_s1_sdk`または`robomaster_lab_sdk`を使用してください。
