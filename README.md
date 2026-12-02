# ポートフォリオ

**Web サイト版：https://nqbuki.github.io/portfolio/** ／ **ソースコード：https://github.com/nqbuki/portfolio**

高校・大学で作ったものと、家で個人的に作ったものをまとめています。

## 作品

### 業務改善のしくみ

#### 1. [BreedQR：昆虫の幼虫を QR コードで1匹ずつ管理](breed-qr/)
<img src="breed-qr/images/labels.jpg" width="170" align="right">

QR を読むとスマホに入力画面が開き、体重などを送信すると Google スプレッドシートに記録がたまります。
- **担当**：個人で制作（2025年）。生成 AI でコードを書き、設計・仕様決め・検証・手順書づくりは自分で行った
- **技術**：Python（QR・Excel の一括作成ツール、exe 化）、Google Apps Script、HTML / JavaScript
- **アピールポイント**
  - Google フォーム版から専用の Web アプリへ作り直した
  - 他の飼育者も導入できるよう、手順書と exe を用意した

<br clear="right">

#### 2. [イベント会計レジ：即売会用の POS レジ](event-pos/)
<img src="event-pos/images/register.png" width="240" align="right">

ブラウザで開くだけで動く、オフライン対応の POS レジです。即売会で実際に使っています。**[▶ ブラウザで試す](https://nqbuki.github.io/portfolio/event-pos/event-register.html)**
- **担当**：個人で制作（2026年）。生成 AI でコードを書き、機能の決定・現場での検証・修正の指示は自分で行った
- **技術**：HTML / CSS / JavaScript、localStorage、SheetJS
- **アピールポイント**
  - 委託販売と担当者の記録、割引、レシート、操作ログ
  - 販売者別・店員別に集計して Excel に出力
  - 会計ミスを防ぐ画面の作り

<br clear="right">

### ものづくり（ハードウェア × ソフトウェア）

#### 3. [知育ドローン：スマホで命令を並べて動かすプログラミング教材](edu-drone/)
<img src="edu-drone/images/run.gif" width="130" align="right">

子どもがスマホで命令を並べると、ロボットがそのとおりに動きます。**[▶ フローチャートのデモを試す](https://nqbuki.github.io/portfolio/edu-drone/demo/)**
- **担当**：チーム制作（高校の課題研究）で、プログラミングをすべて担当
- **技術**：ESP32（C++）、Wi-Fi、HTTP / JSON、JavaScript
- **アピールポイント**
  - 実行する前に検証して、危ない動きをさせない設計
  - ループ展開のアルゴリズムを紙で設計した

<br clear="right">

#### 4. [16×16 LED マトリックス](led-matrix/)
<img src="led-matrix/images/led_heart.jpg" width="170" align="right">

PC で描いたドット絵をリアルタイムに LED に映す装置です。文字の表示と読み上げ、カメラ映像の表示もできます。**[▶ ドット絵エディタのデモを試す](https://nqbuki.github.io/portfolio/led-matrix/demo/)**
- **担当**：大学のゼミで2人で制作し、プログラミングを半分ずつ担当（2025〜2026年）。生成 AI も使用
- **技術**：Raspberry Pi、Python（pygame、Pillow、OpenCV）

<br clear="right">

### ゲーム開発

#### 5. [Walk Demo（仮称）：体につけたセンサーで操作する 3D 対戦アクションゲーム](walk-demo/)
<img src="walk-demo/images/sensor_guide.jpg" width="200" align="right">

11人のキャラクターと3つのステージで CPU と戦う 3D アクションゲームです。**頭と手首につけたセンサー（ESP32）で操作できます。** 最終的には、**3人で協力して1人のキャラクターを動かす**ことを目指して制作中です。
- **担当**：大学のゼミで3人のチームで制作中（2026年〜）。構想はほぼ自分が担当し、プログラミングには生成 AI を使用
- **技術**：Python、raylib（pyray）、pytest、ESP32（MicroPython）、Wi-Fi・UDP、Raspberry Pi
- **アピールポイント**
  - 指だけでなく、体全体を使って遊べるゲームを目指した
  - 頭の向きで視点が回り、技と同じ形に腕を振ると技が出る
  - Windows で大枠を作り、機能を少しずつ足して、Raspberry Pi に移し、操作方法を増やしていった
  - 入力部分を差し替えられる設計にしたので、キーボードからセンサーへ、ゲームの部分をほとんど変えずに切り替えられた
  - 素材のライセンスを確認し、配布できない物は公開物から外した

<br clear="right">

### 自動化・小さな道具

#### 6. [風向き bot：自転車通学の道が追い風か向かい風かを自動でツイート](wind-bot/)
- 天気のサイトから取り出した風向きを、「家を出るなら追い風」のような行動の判断に変換して投稿します
- **担当**：個人で制作（2022年、高校時代）
- **技術**：Python、Selenium、Twitter API

#### 7. [ブラウザ操作の自動化（Selenium）の練習](browser-automation/)
- Web ページの文字を読み取ってキー入力する、RPA の基礎になるプログラムです。タイピング練習と計算練習のページを練習台にしました
- **担当**：個人で制作（2022年、高校時代）
- **技術**：Python、Selenium、pyautogui

#### 8. [ナワバトラーの対戦の自動化](tableturf-macro/)
- ゲーム内の対戦の繰り返し作業を、マクロで自動化しました（CPU 対戦と、自分の Switch 2台どうしのローカル通信対戦）。最後の版は画像認識でターンを見分けます
- **担当**：個人で制作（2023年）

### [生成 AI との関わり](ai/)

- **AI を使った開発**：個人の作品（BreedQR、POS レジ）でも、ゼミのチーム開発（LED、Walk Demo）でも、生成 AI を使ってコードを書いています。自分の役割は、何を作るかを決めること、AI に指示すること、動かして確かめ、直させることです
- ChatGPT と Stable Diffusion（2023年3月〜）、Suno（2023年12月〜）に早い段階から触れてきました
- Claude・Seedance・Suno を組み合わせて、宣伝動画を生成 AI だけで作った（2026年）
- AI と会話できるキャラクター、姿勢推定 AI でキャラクターを動かすしくみ（2026年）
- 今の開発では、Claude Codeをいちばんよく使っています

## 使える技術

| 分野 | 内容 |
|---|---|
| 言語 | Python（ほかに少し：JavaScript、HTML / CSS、C++ / Arduino） |
| Web・クラウド | Google スプレッドシート、HTTP、JSON、各種 API（Twitter、Azure Speech） |
| 組み込み・電子工作 | ESP32（Arduino・MicroPython）、Raspberry Pi、センサー（I2C、加速度・角速度・地磁気）、Wi-Fi・UDP、PWM、GPIO、フルカラーLED（WS2812B） |
| AI | 生成 AI を使った開発、Azure Speech、MediaPipe、Stable Diffusion |
