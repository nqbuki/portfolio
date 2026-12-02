"""入力の型と抽象クラス。動きの処理はこの InputState だけを見る。"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Optional


@dataclass
class InputState:
    move_x: float = 0.0  # -1.0(左) 〜 1.0(右)   カメラから見た方向
    move_z: float = 0.0  # -1.0(手前) 〜 1.0(奥)
    run: bool = False
    jump: bool = False  # このフレームでジャンプを押したか
    attack: bool = False  # このフレームで攻撃を押したか
    aim: bool = False  # 銃を構えているか（押している間 True）
    aim_pitch: float = 0.0  # 構え中の狙いの上げ下げ -1.0(下げる) 〜 1.0(上げる)
    reload: bool = False  # このフレームでリロードを押したか
    weapon_select: Optional[int] = None  # このフレームで選んだ武器の番号（0 から）。選んでいなければ None
    weapon_cycle: int = 0  # このフレームで武器を次へ(+1)/前へ(-1)
    dance: bool = False  # このフレームで踊りのボタンを押したか（踊る/やめる）
    guard: bool = False  # ガードしているか（押している間 True）
    special: bool = False  # このフレームで必殺技（次の攻撃を強くする）を押したか
    camera_turn: float = 0.0  # 視点を回す -1.0(右へ) 〜 1.0(左へ)。Q / E と同じ向き（頭のセンサー）
    face_camera: bool = False  # 止まっていても視点の向きへ体を向ける（頭のセンサー：向いた方へ進む）


class InputSource(ABC):
    @abstractmethod
    def poll(self) -> InputState:
        """毎フレーム1回呼ばれ、そのフレームの入力を返す。"""
