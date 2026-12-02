# Walk Demo

アニメーション付きの人間型3Dキャラクターを、キーボードで歩かせ・走らせ・跳ばせ、CPU と戦うデモ。
キャラクター 11 人（アニメ風・リアル寄り・マネキン）、ステージ 3 つ（道場・神社・屋上）と試し打ち場がある。
描画と入力は raylib 6.0（PyPI の `raylib` パッケージ、コードでは `import pyray`）。

## 起動方法

Python 3.12 と [uv](https://docs.astral.sh/uv/) が必要。**このフォルダ（walk_demo）で**実行する。

```
uv sync
uv run python main.py
```

### Raspberry Pi で動かすとき

ラズパイ（ARM の CPU）では自動で軽い画質（`--quality low`）になる（MSAA なし・画面表示を 2 倍で描かない・
体の動きの計算を 2 フレームに 1 回・輪郭線なし・倉庫の影を粗く）。ラズパイの GPU（OpenGL 3.1）は、main.py が
`MESA_GL_VERSION_OVERRIDE=3.3` `MESA_GLSL_VERSION_OVERRIDE=330` を自分で設定して OpenGL 3.3 として動かすので、
ふつうに `uv run python main.py` で起動すればよい（陰影・アニメ調の塗り・倉庫の影のシェーダーが使える）。

`--quality high` で今までの画質、`--quality low` でパソコンでも軽い画質にできる（環境変数 `WALK_DEMO_QUALITY` でも可）。

起動するとタイトル画面になる。**VS CPU**（キャラクター → 相手 → ステージを選んで対戦）か
**TRAINING**（キャラクターを選んで試し打ち場へ）を選ぶ。遊んでいる途中で Esc を押すとタイトルに戻り、
タイトルで Esc を押すと終了する。

動作確認用のオプション：

```
uv run python main.py --frames 120 --screenshot shot.png
uv run python main.py --mode vs --player vroid_shino --cpu umc_m_swat --stage shrine
uv run python main.py --mode training --player umc_m_punk
```

- `--frames N` … N フレーム描画したら自動で終了する
- `--screenshot ファイル名` … 終了直前の画面を画像で保存する
- `--mode vs|training` `--player ID` `--cpu ID` `--stage dojo|shrine|rooftop` … 選ぶ画面を飛ばしてすぐ始める
  （ID は `config.py` の `CHARACTERS` の `id`）

初めて選んだキャラクターは、アニメーションの移し替えに数秒かかる（結果は `assets/cache/` に保存され、
2回目からは1秒ほどで読み込める。`assets/cache/` は消しても自動で作り直される）。

テスト：

```
uv run pytest
```

## 操作

| キー | 動作 |
|---|---|
| W / S / A / D | 移動（カメラから見て 奥 / 手前 / 左 / 右） |
| Shift + 移動 | 走る |
| Space | ジャンプ（接地しているときだけ） |
| 1 / 2 / 3 / 4 / 5 | 武器を選ぶ（素手 / キック / 剣 / 銃 / 魔法）。画面下のボタンをクリック、Tab、マウスホイールでも切り替えられる。続けて攻撃すると、素手はジャブ → ストレート、キックは右の蹴り → 左の蹴り、剣は振り下ろし → 横振り。魔法は杖を握って、体の正面に魔法陣を出す |
| J または 左クリック | 攻撃（素手：ジャブ → ストレートと交互、剣：斬る、銃：撃つ、魔法：目の前の魔法陣から竜巻を出す） |
| K または 右ボタン（押している間） | 銃を構える（カメラの向きを向く）。構え中は ↑ / ↓ で狙いを上げ下げ |
| T | 銃のリロード（弾は8発。撃ち切ると次の攻撃で自動リロード） |
| F（押している間） | ガード（正面からの攻撃のダメージが 20% になる。動けない） |
| V | 奥義（ゲージが満タンのとき）。技の名前のあと、画面に出る輪が内側の輪に重なった瞬間に J（またはクリック）を押す。4回うまく押せたらとどめの一撃で大ダメージ。早すぎ・遅すぎは失敗してよろける。技は持っている武器で変わる（拳『烈風百裂拳』・蹴り『旋風脚』・刀『桜花一閃』・銃『流星連弾』・魔法『天嵐陣』） |
| P | CPU の強さを切り替える（EASY / NORMAL / HARD）。試し打ち場では練習相手の動き（STAND / GUARD / FIGHT） |
| Space / J / Enter（テンキーの Enter も可）| 試合が終わったあと、もう一度戦う。ラウンドの始まりの演出の途中で押すと飛ばす（画面の REMATCH ボタンでも） |
| Backspace | キャラクター選びに戻る（画面右上の SELECT ボタンでも） |
| M | タイトルに戻る（画面右上の MENU ボタンでも） |
| B または 画面の DANCE ボタン | 横揺れダンスを踊る / やめる（会場の踊り手も同じ踊りを一緒に踊る）。動く・跳ぶ・攻撃するとやめる。CPU との対戦中は踊れない（試し打ち場では踊れる） |
| Q / E | カメラを左 / 右に回す |
| R | 試合を最初からやり直す（対戦なしのときは最初の位置に戻る） |
| F3 | デバッグ表示（状態・速さ・再生中のアニメーション） |
| G | 左の操作ガイドを隠す / 出す |
| H | 当たり判定の表示（的＝緑の円柱、当たった瞬間は赤、攻撃の判定＝赤、自分＝水色） |
| Esc | タイトルに戻る（タイトルでは終了） |

キーの割り当ては `config.py` の `KEYS` で変えられる。

## ファイル構成

```
main.py               起動・メインループ
config.py             調整用の数値（すべてここ）
input/base.py         入力の型 InputState と抽象クラス InputSource
input/keyboard.py     KeyboardInput
game/character.py     位置・速度・向き・接地・状態（pyray を使わない）
game/animation.py     再生するアニメーション・再生速度・ブレンドの決定（pyray を使わない）
game/world.py         箱のデータ
render/scene.py       地面・箱・影・追従カメラ（道場では壁の外に出ない）
game/fight.py         対戦：HP・必殺技ゲージ・攻撃の当たり・ラウンドの進行（pyray を使わない）
game/ai.py            CPU の考え（pyray を使わない）
game/stage.py         ステージの壁・箱（pyray を使わない）
render/stage.py       ステージの見た目（道場・神社・屋上・試し打ち場）
render/menu.py        タイトル・キャラクター選び・ステージ選びの画面
session.py            1回分の遊び（対戦 / 試し打ち場）：読み込み・毎フレームの動きと描画
game/rigs.py          骨組みごとの骨の名前（アニメーションの移し替え用。pyray を使わない）
assets/models/characters/  選べるキャラクター（LICENSE は assets/models/LICENSE.txt）
assets/cache/         アニメーションの移し替えの結果（自動で作られる）
render/fight_hud.py   対戦の画面表示（HP・ゲージ・時間・ROUND / K.O.・相手の方向の矢印）
render/character.py   モデルの読み込みとアニメーション再生
render/lighting.py    ライティング用シェーダー（読み込めなければ使わない）
render/dancer.py      会場で踊り続けるキャラクター（操作キャラクターが踊ると同じ踊りに切り替わる）
game/retarget.py      別の骨組みのモデル用のアニメーションを自分の骨に移し替える（pyray を使わない）
render/hud.py         画面下の武器ボタンと操作の説明
game/combat.py        武器の切り替え・攻撃・リロード・構え（pyray を使わない）
game/projectiles.py   弾と竜巻（pyray を使わない）
game/targets.py       木人・踊り手の的と当たり判定、ダメージの数字（pyray を使わない）
render/effects.py     木人・魔法陣・竜巻・ダメージの数字・当たり判定の表示
render/audio.py       効果音と BGM（ゲームの出来事を受け取って鳴らす）
assets/sounds/        効果音・BGM（Kenney ほか。LICENSE.txt）
assets/fonts/         画面表示のフォント（M+ 1p・Russo One。SIL OFL。LICENSE.txt）
tools/fix_glb.py      raylib で表示できない GLB を直すツール
assets/models/        human.glb（Quaternius, CC0）と LICENSE.txt
assets/shaders/       raylib 公式サンプルの lighting.vs / lighting.fs
tests/                pytest
```

## config.py の主な項目

| 項目 | 内容 |
|---|---|
| `WINDOW_WIDTH` / `WINDOW_HEIGHT` / `TARGET_FPS` | ウィンドウの大きさと FPS 上限（1280×720・60） |
| `WALK_SPEED` / `RUN_SPEED` | 歩き 1.1 m/s・走り 4.5 m/s |
| `GROUND_ACCEL` / `AIR_ACCEL` | 加速・減速の速さ（地上 20 m/s²、空中 4 m/s²） |
| `TURN_SPEED_DEG` | 向きを変える速さ（720 度/秒） |
| `GRAVITY` / `JUMP_SPEED` | 重力 −20 m/s²、ジャンプ初速 7 m/s |
| `WEAPONS` / `WEAPON_LABELS` / `START_WEAPON` | 武器の並び（ボタンと 1〜5 キーの順）、ボタンの表示名、最初の武器 |
| `COMBOS` | 続けて押したときの攻撃の順番。キック・剣の横振り・攻撃を受ける動きは Quaternius Ultimate Modular Characters（CC0）のモデルに入っている動きを使う（`UMC_ANIMS`） |
| `ACTION_TIME` / `ACTION_ANIM_SPEED` | 攻撃・リロード・魔法の出し入れの長さ（この間は立ち止まる）と再生速度 |
| `PUNCH_COMBO_TIME` / `ATTACK_BUFFER_TIME` | 連続パンチを受け付ける時間、攻撃の終わり際の先行入力 |
| `PISTOL_AMMO` / `AIM_PITCH_SPEED` / `AIM_PITCH_MAX_DEG` | 弾の数、構え中の狙いの上げ下げ |
| `PROJECTILES` | 弾・竜巻の速さ・射程・ダメージ・判定の大きさ・見た目 |
| `MELEE` | 殴る・剣の判定が出る時間・位置・大きさ・ダメージ |
| `MP_MAX` / `MP_REGEN` / `SPELL_MP_COST` / `SPELL_INTERVAL` | MP の量・回復の速さ、魔法1回の MP、次に撃てるまでの間隔 |
| `MAGIC_CIRCLE` | 魔法陣の位置・大きさ・出ている時間 |
| `DUMMIES` / `DUMMY_HP` / `TARGET_*` | 木人の位置・HP、当たったときの反応、起き上がるまでの時間 |
| `MOUSE_LEFT_ATTACK` / `MOUSE_RIGHT_AIM` / `MOUSE_WHEEL_WEAPON` | マウスでの操作を使うか |
| `HUD_*` | 画面下の武器ボタンの大きさ・色 |
| `DANCE_ANIM_SPEED` / `DANCER["together"]` | 操作キャラクターの踊りの速さ、踊り手が一緒に踊る踊り |
| `BONE_MAPS` | アニメーションを移し替えるときの骨の対応表 |
| `BLEND_TIME` | アニメーションを切り替えるときのブレンド時間（0.2 秒） |
| `WALK_ENTER_SPEED` など | 待機・歩き・走りを切り替える速さ（行き来がばたつかないよう出入りで差をつけている） |
| `MODEL_SETTINGS` | モデルごとのアニメーション対応表・向きの補正・基準速度 |
| `TARGET_HEIGHT` | モデルを自動で拡大縮小するときの身長（1.7 m） |
| `JUMP_START_SKIP` / `JUMP_START_ANIM_SPEED` / `LAND_ANIM_TIME` など | ジャンプ系アニメーションの見せ方 |
| `CAMERA_DISTANCE` / `CAMERA_HEIGHT` / `CAMERA_FOLLOW_SHARPNESS` | 追従カメラの位置と追従の速さ |
| `BOXES` | 箱の位置・大きさ・色 |
| `USE_LIGHTING` / `LIGHTS` / `AMBIENT` | 陰影の有無、光の向きと色、全体の明るさ |

## モデルの差し替え方

1. メッシュとアニメーションが1つに入った GLB（または glTF）を `assets/models/` に置く。
2. `config.py` の `MODEL_PATHS` の先頭にそのファイルを書く（先頭から順に探し、最初に見つかったものを使う。
   どれも無ければカプセル形で代用する）。
3. `MODEL_SETTINGS` にファイル名をキーとして項目を足す。
   - `anims`：用途 → アニメーション名。起動時にコンソールへ全アニメーションの名前とフレーム数が出るので、そこから選ぶ。
     用途は `idle` `walk` `run` `jump_start` `jump_air` `jump_land`、
     攻撃・武器用に `punch_jab` `punch_cross` `sword_idle` `sword_attack` `pistol_idle` `pistol_shoot` `pistol_reload`
     `pistol_aim_up` `pistol_aim_neutral` `pistol_aim_down` `spell_enter` `spell_idle` `spell_shoot` `spell_exit`。
     無いものは書かなくてよい（攻撃のアニメーションが無ければ、その間は今の動きのまま止まる。武器の待機が無ければ普通の待機）。
     - ジャンプが3つに分かれていれば 踏み切り → 空中 → 着地 の順につなぐ
     - `jump_start` だけなら、1回再生して最後のポーズを保つ
     - ジャンプ用が無ければ、空中では走りのポーズを保つ
   - `yaw_offset_deg`：キャラクターが進む向きと体の正面がずれていたら、ずれの角度を入れる（例：90、180）。
   - `retarget_anims`（任意）：別の骨組みのモデル用のアニメーションを、骨の対応表 `BONE_MAPS` で移し替えて使う。
     両方のモデルの基本姿勢が同じ形（T ポーズどうしなど）で、正面が同じ向きのときに使える。
   - `props`（任意）：手に持たせる物。武器ごとに、持たせる手の骨の名前 `bone` と、骨から見た向きを書く
     （剣は刃の向き `axis`、銃は銃口の向き `forward` と上 `up`、魔法は光の玉の位置 `offset`）。
     向きがおかしいときは `(1,0,0)` `(0,0,-1)` などに変えて試す。
   - `ref_speed`：歩き・走りのアニメーションを等倍で再生したとき足が滑らない速さ [m/s]。
     再生速度は「実際の速さ ÷ この値」になる。足が前へ引きずられて見える（足の動きが遅い）なら値を小さく、
     足が後ろへ空回りして見える（足の動きが速い）なら値を大きくする。
4. 大きさは身長が `TARGET_HEIGHT` になるよう自動で合わせる。アニメーションに含まれる水平移動（ルートモーション）は
   読み込み時に打ち消すので、その場で動くアニメーションでなくてもよい。

## キャラクター

| 名前 | 分類 | もとのモデル |
|---|---|---|
| MANNEQUIN | マネキン | Quaternius Universal Animation Library（human.glb） |
| AVATAR D / AVATAR E / FUMIRIYA / SHINO | アニメ風 | VRoid Studio の CC0 サンプルモデル（VRM） |
| SUIT (M) / SWAT / PUNK / SOLDIER / SUIT (F) / ADVENTURER | リアル寄り | Quaternius Ultimate Modular Men / Women |

- アニメーションは全員 human.glb のものを、それぞれの骨組みに移し替えて使う（動き・攻撃の速さ・当たり判定は全員同じ）
- 骨組みの違いは `game/rigs.py` に「共通の呼び名 → そのリグの骨の名前」で書いてあり、対応表は自動で作られる
- 同じキャラクターどうしのときは、CPU が少し青っぽくなる（マネキンは青く塗り替える）
- 足の骨が体の根元にぶら下がっているモデル（Ultimate Modular）でも、元の骨組み（すね → 足）の親子関係で位置を決めるので
  足が置いていかれない

### キャラクターを足す方法

1. GLB / VRM を `assets/models/characters/` に置く。raylib で崩れるときは `tools/fix_glb.py` で直す
   （`--bind-from-ibm`：手足が引き伸ばされる、`--drop-colors`：体が見えない、`--drop-mesh=名前`：付いている小物を外す、
   `--compact`：VRM がとても重い。VRoid の VRM は部品ごとに頂点データを共有していて、raylib で読むと頂点が何十倍になる、
   `--prune-joints`：骨が 256 本以上あって足などがねじれる。raylib は頂点の骨の番号を 0〜255 でしか持てない）
2. `config.py` の `CHARACTERS` に1行足す。`rig` は骨組み（`vrm` / `umc` / `rigify` / `jnt`）、
   正面が -Z のモデル（VRM 0.x）は `facing_back: True`、基本姿勢が T ポーズでなければ `align: True`
3. 新しい骨組みなら `game/rigs.py` にその骨の名前を書き足す

## ステージ

| ステージ | 内容 |
|---|---|
| DOJO | 和風の道場。畳・柱・漆喰の壁・障子・掛け軸・提灯。四方は壁 |
| SHRINE | 夕暮れの神社。朱色の鳥居・拝殿・石灯籠・桜。花びらが舞う。低い柵で囲む |
| ROOFTOP | 夜のビルの屋上。ヘリポート・室外機・貯水タンク・手すり。まわりに窓あかりのビルとネオン |
| TRAINING | 試し打ち場（下を参照） |

ステージごとに光の色が変わる（`config.py` の `STAGE_LIGHTS`）。大きさや置き物は `DOJO` `SHRINE` `ROOFTOP` `TRAINING`。

## 試し打ち場（TRAINING）

- 木人5体、射撃場（5m / 10m / 14m の線と的4枚）、練習相手（P で STAND：立っているだけ / GUARD：ガードし続ける /
  FIGHT：CPU として戦う）
- MP と弾が減らない。練習相手は倒れても起き上がり、3秒攻撃しないと HP が全回復する
- 左上に与えたダメージの合計と、続けて当てた回数・ダメージ（コンボ）が出る。R でやり直し

## 対戦（CPU と戦う）

選んだステージで CPU と戦う。

- 2ラウンド先取で勝ち。1ラウンド 60 秒、HP 100。時間切れは HP が多い方の勝ち
- 「ROUND 1 → FIGHT!」で始まり、「K.O.」で決着。負けた方は倒れ、勝った方は1回踊ってから待機する
- 攻撃を受けるとのけぞって（約0.3〜0.6秒）操作できなくなり、後ろへ飛ばされる。していた攻撃も止まる
- ガード（F）は正面から来た攻撃だけ防げる。ダメージは 20%
- 必殺技ゲージは、与えたダメージ・受けたダメージでたまる。満タンで V を押すと、次の攻撃1回が強くなる（体が光る）
- 攻撃を始めたとき、相手の方へ向き直る（殴る・剣は 75 度以内、銃・魔法はほぼ正面の 20 度以内のときだけ。
  それ以外は向いている方へ撃つ）。相手が画面の外にいると、画面の端に矢印が出る
- CPU は距離に応じて武器を持ち替え（近いと素手・剣、遠いと銃・魔法）、近づく・攻撃する・ガードする・離れる・
  横に回るを使い分ける。強さは P で切り替え（考え直す速さ・ガードする確率・攻めっ気が変わる）
- 数値は `config.py` の「対戦」の部分（`ROUND_TIME`、`FIGHTER_HP`、`HIT_STUN`、`KNOCKBACK`、`GUARD_*`、
  `GAUGE_*`、`POWER_*`、`CPU_LEVELS` など）で変えられる

## 攻撃と的

会場の木人（4体）と踊り手に攻撃が当たる。

- 木人：HP 100。当たると赤く光って攻撃の向きに傾き、ダメージの数字が出る。HP が 0 になると倒れ、3秒後に起き上がる
- 踊り手：当たると赤く光り数字が出るが、倒れずに踊り続ける
- 殴る・剣：アクションの決まった時間だけ、キャラクターの前に球の判定が出る（1回の攻撃で同じ的には1度だけ）
- 銃：弾が当たったら消える
- 魔法：目の前に魔法陣が出て、その真下から竜巻が前へ進む。的を通り抜け、同じ的に 0.2 秒ごとに何度も当たる。
  1回に MP 25 を使い（MP は時間で回復、左下にバー）、撃ったあと 1.5 秒は次を撃てない

## 効果音・BGM

足音・ジャンプ・着地、攻撃の振り・当たり・銃声・リロード、魔法陣と竜巻の風（近いほど大きい）、
木人が倒れる/起き上がる、武器の切り替えなどに効果音が鳴る。踊っている間は BGM が流れる（フェードイン・アウト）。

- 音のファイルは `assets/sounds/`。入手元とライセンスは `assets/sounds/LICENSE.txt`
  （ほとんど CC0。銃声だけ念のため CC-BY 3.0 として作者 Vincent Sevedge を表記）
- 音量や使うファイルは `config.py` の `SOUNDS`・`MASTER_VOLUME`・`DANCE_BGM` などで変えられる。
  `USE_SOUND = False` で無音。音声デバイスが無い環境では自動で無音のまま動く
- ゲームの処理は「何が起きたか」（`events`）だけを出し、`render/audio.py` がそれを音にする

## 踊り手

`assets/models/dancer.glb` があると、会場に踊り続けるキャラクターが立つ（操作はしない。ぶつかると止まる）。
位置・向き・再生するアニメーション名・速さは `config.py` の `DANCER` で変えられる。ファイルが無ければ出ない。
踊りは最後まで再生したら、最後のポーズから最初のポーズへ `loop_blend_time` 秒かけてつないで繰り返す。

### raylib で表示できない GLB を直す

1頂点に5本以上の骨が効いている GLB（`JOINTS_1` / `WEIGHTS_1` がある）は、raylib 6.0 では読み込むとモデルが消える。
次のツールで、効きの大きい4本に絞った GLB を作ってから置く（元のファイルはそのまま）。

```
uv run python tools/fix_glb.py 元のファイル.glb assets/models/dancer.glb
```

※ raylib は日本語を含む絶対パスのファイルを開けないことがある。`assets/` に置いて相対パスで指定する。

## 頭につけたセンサーで操作する（`--head`）

ESP32 + 9DoF Sensor Stick（`~/Downloads/programing/esp32/head/main.py` を書き込んだもの）を頭につけ、Wi-Fi（UDP 5006）で受け取る。
地磁気（方位）も使うので、時間がたっても左右の向きがずれない。MPU6050 の ESP32 を頭に使うときは `--head-port 5005`。

```
uv run python main.py --head --mode training
```

正面（画面）を向いて静止し、Y を押す（センサーの付け方は自由。真上の向きは重力でわかる）。

- 左右を向く：その方向へ視点が回り続ける（大きく向くほど速い。正面に戻すと止まる）。下を向く・首をかしげる動きでは回らない
- 正面を変えたいときは、その向きを向いて静止し Y（MPU6050 のときは方位がわからないので、ずれてきたらこれで直す）
- 進むのはいつも頭（視点）の向き。キャラクターは止まっていても視点の向きへ体を向ける
- 足の操作は足踏みで「進む」だけを決める予定なので、今は W が足踏みの代わり（A / S / D は使わない）
- 角度のしきい値は `game/head_pose.py` の `TURN_DEADZONE_DEG` `TURN_FULL_DEG`

## 手首につけたセンサーで攻撃する（`--hand`）

```
uv run python main.py --hand --mode training
```

両手首にセンサー（esp32/device：右手 MPU6050 → 5005、左手 MPU6500 → 5007）をつける。
次に出る攻撃と同じ形に、その攻撃で使う手を動かすと、その攻撃が出る。武器はいつもどおり 1〜5 キー・画面下のボタンで選ぶ。
校正：両腕を下ろして静止 → U、両腕を前にまっすぐ上げる → U（向きがずれてきたら、両腕を下ろして静止して U）。
使う手はアニメーションと同じ（ジャブ・魔法は左手、ストレート・剣・銃は右手、キックはどちらでも）。
片方のセンサーしか届いていなければ、届いている方の手で全部の攻撃を出す。

| 攻撃 | 手の動き |
|---|---|
| ジャブ・ストレート（素手） | 前へ強く突く |
| 袈裟斬り（剣の1段目） | 右上から左下へ斜めに振る |
| 横振り（剣の2段目） | 左から右へ振る |
| 振り下ろし（剣の3段目） | 右上の頭の上から振り下ろす |
| 跳び斬り（剣の4段目） | 真上から真下へ振り下ろす |
| 撃つ（銃） | 前に向けて止めてから、手首を大きく上へはねる |
| 魔法 | 空中に大きく円をかく（魔法の間隔・MP が足りないあいだは見分けない） |
| キック | 手を大きく振る |

剣の向きは、アニメーションの右手の通り道（`game/motion.py` の `SWING_PATHS`）と同じ。左手につけたときは左右が逆になる。
その向きに、通り道の 3/4 以上の大きさで速く振ると出る。

- 画面の左に案内が出る：次のモーションの名前・動き方・形（オレンジの矢印や円）と、連続攻撃の何段目か。
  そこに今の腕の向き（MPU6050）が水色の軌跡で重なるので、形に沿うように振る。合うと「OK!」
- 連続攻撃は、攻撃が終わってから 1.2 秒以内に次の動きをすると続く（キーボードのときは 0.4 秒）
- 案内は操作ガイドの場所に出る（G で操作ガイドに切り替え）。右上の ● / ○ は両手のセンサーが届いているか
- 判定の細かい値（角度・速さ・加速度）は `game/motion.py` の冒頭
- 頭（esp32/head、5006）と手（esp32/device、5005）はポートが分かれているので、`--head --hand` で両方使える

手首につけて腕をそのまま動かすデモは `uv run python hand_demo.py`（センサー無しで試すなら `--fake`）。

## 別の入力を足す方法（センサなど）

動きの処理はキーボードを直接見ず、毎フレーム `InputState` だけを受け取る
（`move_x` `move_z` `run` `jump` `attack` `aim` `aim_pitch` `reload` `weapon_select` `weapon_cycle`）。

1. `input/` に新しいファイルを作り、`input.base.InputSource` を継承したクラスを書く。
2. `poll()` で毎フレーム `InputState` を返す（`move_x` / `move_z` / `aim_pitch` は −1.0〜1.0、
   `jump` `attack` `reload` は「押した瞬間」だけ True、`aim` は押している間 True）。
3. `main.py` の `controls = KeyboardInput()` をそのクラスに置き換える。

## 素材のライセンス

- `assets/models/human.glb`：Quaternius「Universal Animation Library」(Standard)、CC0。詳細は `assets/models/LICENSE.txt`
- `assets/shaders/`：raylib 公式サンプル、zlib/libpng License。詳細は `assets/shaders/LICENSE.txt`
- `assets/textures/warehouse/`：Poly Haven のテクスチャ（CC0）。廃倉庫のステージで使う。詳細は `assets/textures/warehouse/LICENSE.txt`
- `assets/fonts/`：M+ 1p（M+ FONTS Project）・Russo One（Jovanny Lemonad）・Barlow Condensed（The Barlow Project）、どちらも SIL Open Font License 1.1。詳細は `assets/fonts/LICENSE.txt`
- `assets/sounds/ougi_*.ogg`：このデモのために合成した奥義の効果音（`tools/make_sfx.py` で作り直せる）
- `assets/sounds/`：Kenney（CC0）、OpenGameArt の CC0 素材、銃声は Vincent Sevedge（CC-BY 3.0）。詳細は `assets/sounds/LICENSE.txt`
