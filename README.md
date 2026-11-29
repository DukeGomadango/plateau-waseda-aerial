# PLATEAU 早稲田周辺 空撮映像プロジェクト

PLATEAUの3D都市モデル（東京都新宿区・早稲田周辺）とBlender・Google Colab Proを組み合わせ、フォトリアルなドローン空撮風動画を自動レンダリングするパイプラインです。

## 🎯 MVPゴール
- **対象エリア**: 早稲田周辺（大隈講堂・早稲田キャンパス〜神田川・周辺市街地）
- **出力仕様**: 1920×1080 (Full HD) / 30fps / 5〜10秒（150〜300フレーム）のMP4動画
- **レンダリング環境**: Google Colab Pro（L4 / A100 GPU）上でBlender Cyclesをヘッドレス実行

## 📁 ディレクトリ構成

```text
plateau-waseda-aerial/
├── config/
│   └── render_config.json         # 解像度・フレーム範囲・サンプル数などのデフォルト設定
├── notebooks/
│   └── render_plateau_colab.ipynb # Google Colab Pro 実行用ノートブック
├── scripts/
│   ├── render_scene.py            # BlenderヘッドレスGPUレンダリング用スクリプト
│   └── create_test_scene.py       # パイプライン疎通テスト用ミニマルシーン生成スクリプト
├── .gitignore
└── README.md
```

## 🚀 使い方（ワークフロー）

1. **ローカルでシーン作成（またはテストシーン生成）**
   - 本番用: BlenderでPLATEAUデータを読み込み、カメラパス・ライティングを設定して `.blend` ファイルを保存
   - パイプライン疎通テスト用:
     ```bash
     blender -b -P scripts/create_test_scene.py -- --output test_scene.blend
     ```
2. **Google Driveへ配置**
   - `.blend` ファイルと外部テクスチャ類を Google Drive（例: `MyDrive/plateau-waseda-aerial/scenes/`）にアップロードします。
3. **Google Colab Proでレンダリング**
   - `notebooks/render_plateau_colab.ipynb` を Google Colab で開きます（GPUランタイム: L4 または A100 を選択）。
   - Driveマウント・リポジトリClone・Blenderインストール・Cycles GPUレンダリング・FFmpegによるMP4化までを順番に実行します。
   - 連番PNGは1フレームごとにGoogle Driveへ保存されるため、万が一ランタイムが切断されても未完了フレームから再開できます。
