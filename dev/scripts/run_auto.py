"""자율 실행: YOLO로 물체 판별 → 물체별 ACT 정책이 집어서 살짝 들어올림 → (쥠 감지) poses.json 자세로 수거함까지 → 놓고 home. 물체가 없을 때까지 반복.
사용 (dev 폴더에서): python scripts/run_auto.py [--seconds 20] [--device cpu] [--fps 15] [--n_action_steps 40]
- --ver v2|v3|v4|v4b|v5|v5t + --step: 체크포인트 고르기. 예) v5 26만: --ver v5 --step 260000 (v3는 지우개·종이만, v4 지우개는 v4a)
- --n_action_steps: 작게(예: 40) 하면 물체 가까이서 다시 보고 위치를 보정 (빗나갈 때 시험). 100 40처럼 여러 개면 예측 순서대로 (첫 예측만 길게 → 출발 움찔거림 없앰)
- 좌우 회전 보정: 기본으로 물체 위치(YOLO 박스 x)에 따라 PAN_FIT 적용 (양 끝에서 바깥쪽으로 더 도는 버릇 상쇄). --no_pan_fit으로 끄기,
  --pan_offset 값을 주면 그 값으로 고정
- --smooth: 예측 동작 평활 (기본 0.3, 1이면 끔). 뚝뚝 끊기면 낮추고, 너무 굼뜨면 올림
- --fps: 정책 루프 속도. 학습 데이터는 30Hz라 15면 같은 동작을 절반 속도로 (처음 시험할 때 추천)
- 정책 실행 중 스페이스 = 지금 놓기(남은 시간 건너뜀), q = 이번 시도만 중단(그리퍼 열고 home → 다음 시도)
- 전체 종료 = 성공 질문에 q, 급하면 Ctrl+C
- 시도마다 성공 여부(y/n)와 실패 이유(번호 또는 직접 입력)를 입력받아 outputs/run_log.csv에 기록, 클래스별 성공률 출력 (로봇 없이 보기: --stats)
- 카메라 번호는 record_pick.yaml 그대로 씀 (실행마다 head/wrist가 바뀔 수 있으니 시작 화면 확인)
- 측정용이라 기본은 쥐고 들어 올린 뒤 그 자리에서 놓고 home. 수거함까지 옮기려면 --bin (웹 앱은 항상 수거함까지)
- --approach: YOLO 위치 → 접근 자세(approach_map.py로 시연에서 맞춘 식)로 먼저 옮기고 ACT가 이어서 집음 (가장자리 실패 보완 시험)
- --use_policy tape --obj tape2: 교차 시험. 놓은 물체와 상관없이 지정한 정책으로 집음 (새 물체 일반화 확인). YOLO가 못 찾아도 Enter로 실행. 기록 outputs/run_log_cross.csv
- --knn: 비교 기준. 정책 없이 물체 위치와 가장 가까운 시연(_v2, _demo)의 동작을 그대로 재생. 기록은 outputs/run_log_knn.csv
  시연 위치 표가 먼저 있어야 함: python scripts/demo_map.py pick_tape_v2 pick_tape_demo ...
- --collect: 데이터 모으기 (리더 암 연결 필요). 기록은 outputs/run_log_collect.csv (기준 성공률과 섞이지 않음)
  · 빗나가려 하면 i → 팔 멈춤 → 리더를 팔로워 자세에 맞춤 (차이 표시) → i → 직접 집어 들어 올림 → i → 저장 여부. 넘겨받은 구간만 pick_<물체>_dagger에 저장. 수집 중엔 수거함까지 안 가고 그 자리에서 놓고 home
  · 정책이 혼자 깔끔하게 성공하면 쥐고 들어 올릴 때까지를 pick_<물체>_success에 저장
"""
import argparse
import csv
import ctypes
import glob
import json
import logging
import msvcrt
import os
import subprocess
import threading
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

import cv2
import draccus
import numpy as np
import pandas as pd
import torch
import yaml
from lerobot.cameras import opencv  # noqa: F401  (opencv 카메라 타입 등록)
from lerobot.configs.policies import PreTrainedConfig
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.datasets.utils import build_dataset_frame, hw_to_dataset_features
from lerobot.policies.act.modeling_act import ACTPolicy
from lerobot.policies.factory import make_pre_post_processors
from lerobot.policies.utils import make_robot_action
from lerobot.robots import RobotConfig, make_robot_from_config
from lerobot.robots import so_follower  # noqa: F401  (so101_follower 타입 등록)
from lerobot.utils.constants import ACTION, OBS_STR
from lerobot.policies.utils import prepare_observation_for_inference
from lerobot.utils.control_utils import predict_action
from ultralytics import YOLO

ctypes.windll.winmm.timeBeginPeriod(1)  # 윈도우 sleep 해상도 15.6ms → 1ms (60Hz 전송 간격 유지용)
os.chdir(Path(__file__).resolve().parent.parent)  # 아래 상대경로는 dev 기준: 어느 폴더에서 실행해도 되게
CFG =Path("configs/robot/record_pick.yaml")
POSES = json.loads(Path("configs/robot/poses.json").read_text(encoding="utf-8"))
LOG = Path("outputs/run_log.csv")
COLLECT_LOG = Path("outputs/run_log_collect.csv")
V2_TO_NOW = (-23, 2)  # 10/30 시연 화면 → 11/6 화면 어긋남(px, check_head). ponytail: 카메라를 다시 옮기면 여기도 다시 잴 것
HEAD_SHIFT = None  # --head_shift: 정책·교정 녹화에 들어가는 head 화면 이동 (dx, dy)
LOG_COLS = ["time", "class", "conf", "seconds", "success", "reason", "step", "fix", "pan", "reach", "x", "y",
            "policy", "fps", "n_action_steps", "smooth", "max_seconds", "yolo", "commit"]
COMMIT = subprocess.run(["git", "describe", "--always", "--dirty"], capture_output=True, text=True).stdout.strip()  # -dirty = 커밋 안 한 수정 있음
DATA_ROOT = Path("outputs/datasets")
INTERVENE = ("i", "I", "ㅑ")  # 교정 키 (한글 입력 상태면 ㅑ로 들어옴)
ALIGN_MAX = 8.0  # 리더-팔로워 차이가 이 안이어야 넘겨받음. 쥔 물체를 떨어뜨리지 않을 정도로. 실물 보고 조정
TAKEOVER_FPS, TAKEOVER_MAX_S = 30, 40  # 시연과 같은 30Hz. 상한은 메모리 보호용 (초당 약 55MB)
REASONS = {"1": "탐지 실패", "2": "빗나감-왼쪽", "3": "빗나감-오른쪽", "4": "빗나감-앞뒤", "9": "너무 뻗음(앞)", "0": "덜 뻗음(뒤)",
           "5": "쥐었다 놓침", "6": "쥠 감지 안 됨", "7": "수거함 잘못", "8": "멈춤/시간 초과",
           "h": "높이-덜 내려감"}  # 11/13 추가: 전엔 높이 실패가 앞뒤(9/0)에 섞여 기록됨
# 빗나감 방향 = 그리퍼가 물체보다 어느 쪽으로 갔나, 로봇 기준 (로봇 왼쪽 = head 화면 오른쪽). 앞뒤 = 로봇에서 멀게/가깝게
REASONS_HELP = " ".join(f"{k}={v}" for k, v in REASONS.items())
REASONS["ㅗ"] = REASONS["h"]  # 한글 입력 상태에서 h
CKPT = "outputs/train/act_pick_{}/checkpoints/{}/pretrained_model"  # 서버에서 받은 스텝 폴더. v2 = 2026-10-30 새 환경 데이터
V3 = {"eraser", "paper"}  # v3(약한 위치 보강 녹화)가 있는 물체
VERS = ("v2", "v3", "v4", "v4b", "v5", "v5t", "v6t", "v4rl")  # v4rl = 테이프만: v4 + 강화학습 성공 시도, v4 10만에서 이어 학습 (train_tape_b.sh)  # --ver. v4 = 칸당 시연 2~3개, v5 = 약 4개 (11/6 녹화), v5t = v5 앞 대기 자르고 v5 10만에서 이어 학습 (스텝 010000 = 10만+1만)


def ver_dir(name, ver):
    """물체별 실제 폴더 버전. v3는 지우개·종이만 있어 나머지는 v2, 지우개 v4는 A/B 두 개(v4 = v4a, v4b), v4b는 지우개 외엔 v4.
    ver=True/False는 예전 --v3 호출 (웹 앱)과 호환"""
    ver = "v3" if ver is True else ver or "v2"
    if ver == "v3" and name not in V3:
        return "v2"
    if name == "eraser" and ver == "v4":
        return "v4a"
    return "v4" if ver == "v4b" and name != "eraser" else ver


PART_VER, PART_STEP = "k10", "010000"  # 부품 정책 버전·스텝 (--part_ver, --part_step으로 바꿈). 11/20 실물 비교에서 k10 1만 9/9 (나머지 8/9)


def ckpt_path(name, step, ver="v2"):
    if name in PART_POLICY:  # 부품은 사무용품 버전·스텝과 따로
        return CKPT.format(f"{PART_POLICY[name]}_{PART_VER}", PART_STEP)
    return CKPT.format(f"{name}_{ver_dir(name, ver)}", step)


def step_label(name, step, ver="v2"):
    if name in PART_POLICY:
        return f"{PART_VER}-{PART_STEP}"
    """기록·보정표의 스텝 이름. v2 외에는 'v3-050000'처럼 구분 (v2 스텝용 보정값이 적용되거나 기록이 섞이지 않게)"""
    v = ver_dir(name, ver)
    return step if v == "v2" else f"{v}-{step}"


# 물체 → 놓는 수거함 자리. 자세는 물체별로: save_poses.py로 bin_<물체>_above / bin_<물체>_drop (예: bin_stepM_drop)을 저장하면 그걸 쓰고,
# 없으면 그 자리 수거함 자세(bin_<수거함>_...)를 씀 (11/27: 물병용 쓰레기 수거함이 높아 부품이 크게 떨어짐 → 물체마다 높이를 따로 맞추게)
BIN_OF = {"tape": "office", "bottle": "trash", "pen": "pen", "eraser": "pen", "paper": "trash",
          "stepS": "office", "stepM": "trash", "stepL": "pen"}  # 부품 A·B·C는 실물 수거함 3개 자리를 나눠 씀
PLAN = {o: o for o in BIN_OF}  # carry_and_drop(robot, PLAN[물체])는 bin_<물체>_... 자세를 씀
for _o, _b in BIN_OF.items():
    for _k in ("above", "drop"):
        POSES.setdefault(f"bin_{_o}_{_k}", POSES[f"bin_{_b}_{_k}"])
PART_POLICY = {"stepS": "step", "stepM": "step", "stepL": "step"}  # 계단 부품 3종은 정책 하나 (act_pick_step_<--part_ver>)  # YOLO 클래스 → 수거함 (정책은 act_pick_<클래스>)
# 물체 묶음별 실행 기본값 (명령에서 --n_action_steps/--start_grip/--max_dps를 주면 고른 물체 전부에 그 값). 11/20 부품 실물에서 정함
#  steps: 예측별 실행 동작 수, grip: 시작 전 그리퍼(None=그대로, 시연은 약 1에서 시작), dps: 관절 최대 속도(None=제한 없음)
#  bg: 책상 너머 배경 덮기 (BG_RECTS). 사무용품은 11/6 기준 화면으로
#  pf: 백그라운드 예측 (Prefetcher, 묶음 전환 섞기 포함)
RUN_OPTS = {"office": {"steps": (60, 20), "grip": 1.0, "dps": 180.0, "bg": True, "pf": True},  # 11/20 펜·물병 비교 (전엔 60 30 20, 나머지 끔). 시연 속도가 부품보다 조금 빨라 상한 180
            "part": {"steps": (100, 20), "grip": 1.0, "dps": 150.0, "bg": True, "pf": True}}  # 11/20 P2: 백그라운드 예측이면 0.67초마다 다시 봐도 안 멈춤. 없이 100 50은 멈춘 뒤 따라잡으며 너무 뻗음
CLASS_RUN_OPTS = {"tape": {"steps": (100, 20)}}  # 물체별 덮어쓰기. 테이프: 60이면 시작 대기를 예측해 출발 못 함, 100이면 출발 (11/20 오후)
# 물체별 접근 모드 (coarse-to-fine) 기본값: 물체 → 접근 뒤 관절 이동량 제한 {관절: (아래, 위)} (접근 자세 기준 도, None = 제한 없음), None = 접근만.
# 여기 없는 물체는 전체 ACT. 11/20 같은 자리 3곳: 종이 전체 ACT 1/3, 접근 1/3(양옆 바깥으로 빗나감), 접근 + 좌우 ±3 2/3 / 지우개 전체 ACT 1/3, 접근 2/3, 묶기 더하면 이상
# 테이프: 오후에 출발을 못 하고 시작 자세로 돌아감 → 접근 모드(너무 앞으로 뻗음), + shoulder_lift +20 제한도 잘 안 돼서 전체 ACT로 되돌림 (11/20)
# 11/27 같은 9칸: 펜 전체 ACT 3/9 → 접근 6/9, 테이프 전체 ACT 1/9 → 접근 + 좌우 ±3 3/9 (강화학습 A+B는 1/9) → 둘 다 접근으로
CLASS_APPROACH = {"paper": {"shoulder_pan": (-3.0, 3.0)}, "tape": {"shoulder_pan": (-3.0, 3.0)}, "eraser": None, "pen": None}
EMPTY_GRIP = 2.5  # 그리퍼가 이보다 닫혀 있으면 빈손 (펜을 쥐어도 3.9). 그리퍼 다시 캘리브레이션하면 다시 볼 것
EMPTY_GRIP_BY = {"stepS": 1.4, "stepM": 1.4, "stepL": 1.4, "paper": 1.4}  # 종이: 시연에서 쥔 뒤 그리퍼 ≤2.5가 18% (v4 107개, 눌려서 납작) → 2.5면 쥐고도 빈손 판정 (11/20 뒷줄 x 328). 1.4 이하는 3%
LIFT_EXTRA = {"stepS": 15, "stepM": 15, "stepL": 15}  # 쥔 뒤 어깨를 이만큼(도) 더 들어 올림. 부품 시연은 쥔 뒤 5도만 들어서(펜 15.5, 지우개 12) 정책도 거의 안 듦 (11/13)  # 얇은 부품은 쥐어도 1.7 (시연 45개 모두), 빈손 끝까지 닫으면 약 1
# 쥔 뒤 그리퍼 목표를 이만큼 더 닫음 (재학습 없이 쥐는 힘 키우기, 11/27). 위치 제어라 목표와 실제 차이만큼 힘이 나는데
# 얇은 부품은 시연에서 쥔 값(약 1.7)과 실제가 거의 같아 힘이 거의 없었음 → 목표를 0(끝까지)으로. 토크 상한(lerobot 50%)은 그대로라 모터 과열 걱정은 같음
GRIP_SQUEEZE = {"stepS": 10.0, "stepM": 10.0, "stepL": 10.0}
# 쥐고 있는 동안만 그리퍼 모터를 세게: (P 계수, 토크 상한 0~1000). lerobot 기본은 P 16(떨림 방지), 토크 500(50%, 과열 방지).
# 조이기만으로는 쥔 값(약 1.7)과 목표(0)의 차이가 작아 힘이 적음 → 같은 차이에서 힘을 키움. 놓을 때 기본값으로 되돌림 (11/27 긴 부품이 옮기다 떨어짐)
GRIP_BOOST = {"stepL": (32, 700)}
GRIP_DEFAULT = (16, 500)
LIFT_ACTIONS = 30  # 쥔 뒤 정책을 더 돌리는 스텝 수 (= 시연 1초 분량. 시연에서 쥔 직후 들어올리는 동작)
SEND_HZ = 60  # 모터에 보내는 빈도 (텔레옵과 같게). 정책 스텝 사이는 시간 기준 직선 보간
FPS, CONF, IMGSZ = 30, 0.3, 640  # head 첫 프레임 기준 물병 탐지: 960/0.5 → 18/31, 640/0.3 → 30/31 (새 카메라 구도 0/19 → 11/19)
CLASS_CONF = {"eraser": 0.6}  # 책상의 위치 표시 테이프를 지우개로 잡음 (11/13). 실제 지우개는 기록 21회 모두 0.86 이상. 펜은 0.47까지 있어 전체는 0.3 유지
PAN_OFFSET = {"stepS": -2.0, "stepM": -2.0, "stepL": -2.0}  # 클래스별 shoulder_pan 보정 (실물로 맞춤, - = 로봇 왼쪽). 11/27 부품이 가운데에서도 로봇 오른쪽으로 스침 → -2에서 맞음 (섞기 끄기는 효과 없음). 예전 tape 2.0은 v1 30k 기준이라 뺌. 체크포인트 바꾸면 다시 맞출 것
# ---------- 위치별 보정 (영점 조절) ----------
# 정책은 물체가 양 끝·가까운 곳에 있을 때 일정하게 빗나감 → 물체 위치(YOLO 박스 중심 x)마다 보정값을 더함.
#  pan: shoulder_pan에 더할 도. pan은 화면 x가 클수록(로봇 왼쪽) 작아짐 → +는 로봇 오른쪽으로
#  reach: "물체가 r px(화면 y) 더 가까이 있는 것처럼" 어깨·팔꿈치를 바꿈. +는 덜 뻗음
# 보정표 configs/robot/calib.json {"물체|스텝": {"pan": [[x, 도], ...], "reach": [[x, px], ...]}}: 표 사이는 직선, 표 밖은 끝값.
# --calib로 돌리면 시도마다 "좌1 앞2"처럼 빗나간 쪽을 입력 → 그 위치 값이 고쳐져 저장됨. 정책이 보정을 약 3배로 키우니 작게.
# 표가 없으면 pan은 PAN_FIT(녹화 화면으로 잰 오차 직선 ≈ a·x + c, 10/30 물병·지우개, 물병 2만은 실물로 다시 맞춤), reach는 0
CALIB_FILE = Path("configs/robot/calib.json")
CALIB = json.loads(CALIB_FILE.read_text(encoding="utf-8")) if CALIB_FILE.exists() else {}
PAN_FIT = {("bottle", "010000"): (-0.0244, 7.14), ("bottle", "020000"): (-0.0237, 7.04),
           ("eraser", "020000"): (-0.0135, 4.02)}  # 지우개: 물병 조정을 빌린 값(+6도@520)은 실물에서 지나치게 오른쪽 → 절반에서 시작, --calib로 맞춤
PAN_FIT_X = (170, 580)  # 시연이 있는 범위 (밖은 끝값)
CALIB_STEP = {"pan": 0.5, "reach": 2.0}  # 입력 1칸 = pan 0.5도 / reach 2px
CALIB_MERGE_PX = 40  # 이 거리 안의 기존 칸은 새 값으로 바꿈
# 시연에서 물체가 y로 1px 멀어질 때 쥘 때 (어깨 들기, 팔꿈치) 변화(도/px), v2 49~50개 직선 맞춤 (10/30)
REACH_SLOPE = {"eraser": (0.389, -0.521), "bottle": (0.316, -0.206), "paper": (0.242, -0.357),
               "pen": (0.395, -0.597), "tape": (0.387, -0.535)}
# 시연에서 물체를 쥔 순간의 pan ≈ a·x + b·y + c (x = 박스 중심, y = 박스 아래쪽). 실제 시도의 pan 오차를 재는 기준 (시연끼리도 ±3도 흩어짐)
DEMO_PAN = {"bottle": (-0.2181, -0.0265, 86.36), "eraser": (-0.2668, -0.0811, 117.0)}
PAN_LOG = Path("outputs/pan_debug.csv")
JOINT_LOG = Path("outputs/joint_debug.csv")
GRASP_POSE = {}  # run_policy가 쥠을 감지한 순간의 관절값 (기록용)
CLOSE_POSE = {}  # 마지막으로 그리퍼를 닫기 시작한 순간(최대 열림에서 5 이상 닫힘)의 관절값. 강화학습 자동 보정용 (11/20)


def _cx(box):
    return (box[0] + box[2]) / 2


def _table(name, step, kind):
    return CALIB.get(f"{name}|{step}", {}).get(kind)


def pan_fix(name, step, box):
    t = _table(name, step, "pan")
    if t:
        return float(np.interp(_cx(box), *zip(*t)))
    a, c = PAN_FIT.get((name, step), (0.0, 0.0))
    return -(a * min(max(_cx(box), PAN_FIT_X[0]), PAN_FIT_X[1]) + c)


def reach_px(name, step, box):
    t = _table(name, step, "reach")
    return float(np.interp(_cx(box), *zip(*t))) if t else 0.0


def reach_fix(name, px):
    a, b = REACH_SLOPE.get(name, (0.0, 0.0))
    return {"shoulder_lift.pos": -a * px, "elbow_flex.pos": -b * px}


def calib_add(name, step, box, kind, delta):
    """이 위치(x)의 보정값을 지금 값 + delta로 바꿔 저장. pan 표를 처음 만들 땐 PAN_FIT 직선을 4칸으로 깔고 시작"""
    x, cur = round(_cx(box)), (pan_fix if kind == "pan" else reach_px)(name, step, box)
    entry = CALIB.setdefault(f"{name}|{step}", {})
    t = entry.get(kind) or ([[px, round(pan_fix(name, step, (px, 0, px, 0)), 2)] for px in (170, 310, 450, 580)]
                            if kind == "pan" else [])
    t = [p for p in t if abs(p[0] - x) > CALIB_MERGE_PX] + [[x, round(cur + delta, 2)]]
    entry[kind] = sorted(t)
    CALIB_FILE.write_text(json.dumps(CALIB, ensure_ascii=False, indent=1), encoding="utf-8")
    return cur + delta


def calib_input(name, step, box):
    """빗나간 방향 입력 → 보정표 수정. 좌/우 = 그리퍼가 물체보다 로봇 기준 어느 쪽, 앞 = 너무 뻗음(로봇에서 멀리), 뒤 = 덜 뻗음"""
    import re
    s = input("보정 입력 (그리퍼가 간 쪽, 로봇 기준. 예: 좌1  우2  앞1  뒤2  좌1 앞1 / 엔터=그대로): ").strip()
    for d, n in re.findall(r"(좌|우|앞|뒤)\s*(\d*\.?\d*)", s):
        n = float(n or 1)
        kind = "pan" if d in "좌우" else "reach"
        sign = {"좌": +1, "우": -1, "앞": +1, "뒤": -1}[d]  # 너무 왼쪽 → pan +(오른쪽으로), 너무 뻗음 → reach +(덜 뻗기)
        v = calib_add(name, step, box, kind, sign * n * CALIB_STEP[kind])
        print(f"  {name} x={_cx(box):.0f}: {kind} → {v:+.1f}{'도' if kind == 'pan' else 'px'} (저장: {CALIB_FILE})")


ESTOP = threading.Event()  # 웹 UI(app/real_cleaner.py)의 비상정지: 정책 루프와 move_to가 즉시 멈춤. 터미널 실행에서는 안 씀
BIN_X = 100  # head 640x480에서 수거함 구역 테이프 선의 x(약 88~115, 살짝 기울어짐). 박스 중심이 이보다 왼쪽이면 이미 정리된 물건 → 무시. 카메라 옮기면 다시 잴 것


def load_policy(path, device, n_action_steps):
    cfg = PreTrainedConfig.from_pretrained(path)
    cfg.device = device  # 학습은 cuda, 노트북 실행은 cpu일 수 있음
    cfg.n_action_steps = n_action_steps  # 예측한 100개 중 몇 개만 실행하고 다시 볼지 (작을수록 자주 다시 봄, 대신 CPU 추론 0.2초 멈춤이 잦아짐)
    policy = ACTPolicy.from_pretrained(path, config=cfg)
    pre, post = make_pre_post_processors(cfg, pretrained_path=path,
                                         preprocessor_overrides={"device_processor": {"device": device}})
    return policy, pre, post


def detect_all(model, head_rgb, names):
    """head 한 장 → 정책이 있는 클래스의 [(이름, 신뢰도, (x1, y1, x2, y2))]. 수거함 구역(박스 중심 x < BIN_X)은 제외"""
    img = cv2.cvtColor(head_rgb, cv2.COLOR_RGB2BGR)  # lerobot은 RGB, YOLO는 BGR
    boxes = model.predict(img, imgsz=IMGSZ, conf=CONF, verbose=False)[0].boxes  # imgsz 생략하면 학습값 960이 쓰임
    return [(model.names[int(c)], float(p), tuple(int(v) for v in xyxy))
            for c, p, xyxy in zip(boxes.cls, boxes.conf, boxes.xyxy)
            if model.names[int(c)] in names and (xyxy[0] + xyxy[2]) / 2 >= BIN_X and p >= CLASS_CONF.get(model.names[int(c)], CONF)]


def key():
    return msvcrt.getwch() if msvcrt.kbhit() else None


def grasped(g, fps, preopened=False, empty=EMPTY_GRIP):
    """그리퍼 관측값 기록 g로 '물체를 쥐었다' 판단: 가장 닫힌 값보다 5 이상 열었다가 → 그 뒤 최대에서 5 이상 닫힌 채 0.5초 멈춤.
    (home 그리퍼가 13.9로 반쯤 열려 있어 시작하자마자 닫히는 건 '여는 동작'이 없으니 무시)
    녹화 데이터 기준: 최대 열림 17~32 → 쥔 값 테이프 6, 물병 15.5, 펜 3.9, 빈손으로 끝까지 닫으면 약 1"""
    n = max(3, round(fps * 0.5))
    if len(g) <= n:
        return False
    if preopened:  # 접근 모드: 이미 연 채로 시작해 '여는 동작'이 기록에 없음 (11/13, 쥐고도 감지 못해 계속 들어 올림)
        return (max(g[:-n]) - g[-1] > 5 and max(g[-n:]) - min(g[-n:]) < 0.5 and g[-1] > empty)
    lo = g[0]
    for j, x in enumerate(g[:-n]):
        lo = min(lo, x)
        if x - lo > 5:  # 여는 동작 시작
            return (max(g[j:-n]) - g[-1] > 5 and max(g[-n:]) - min(g[-n:]) < 0.5
                    and g[-1] > empty)  # 끝까지 닫혔으면 빈손
    return False


def missed(g, fps, preopened=False, empty=EMPTY_GRIP):
    """'한 번 집으려다 놓침' 판단: 5 이상 열었다가 → 빈손 기준(empty) 이하로 닫힌 채 0.5초. grasped와 같은 '여는 동작' 기준.
    강화학습에서 한 시도 = 집기 한 번으로 끊으려고 씀 (11/20: 놓친 뒤 20초 동안 다시 잡으려다 물체를 쳐 냄)"""
    n = max(3, round(fps * 0.5))
    if len(g) <= n or max(g[-n:]) > empty:
        return False
    if preopened:
        return max(g[:-n]) - g[-1] > 5
    lo = g[0]
    for x in g[:-n]:
        lo = min(lo, x)
        if x - lo > 5:
            return True
    return False


RL_SECONDS = 14  # 강화학습 한 시도 최대 시간(초): 테이프에 못 다가가고 집을락말락 반복하면 끊음 (11/20). 기록의 성공 시도는 복귀 포함 중앙 15.7초
RL_LIFT_DEG = 15  # 강화학습 판정용 고정 들기(도). 부품 LIFT_EXTRA와 같음
FOLLOW_DEG, FOLLOW_PX = 10, 12  # 판정: 10도 더 들었을 때 물체가 화면에서 12px 넘게 위로 따라오면 쥔 것 (11/20: 밀려서 원래 자리를 벗어난 테이프를 성공으로 오판)

MASK_PAD = 10  # 가릴 때 박스 바깥 여유(px). 그림자·박스 오차까지 덮게


# 작업 구역 밖 배경 덮기 (11/20): 책상 너머(바닥 슬리퍼, 오른쪽 위 사람 자리)에 사람·케이블이 보이면 부품 정책이 진동하며 출발 못 함
# → 정책 입력 head 화면의 책상 위쪽 띠를 시연 때 화면으로 바꿈 (단색은 시연에 없던 화면이라 안 됨). 로봇 기둥(x 200~420)과 책상은 그대로
# ponytail: 고정 직사각형. 카메라 구도가 바뀌거나 팔이 이 영역까지 올라오면 BG_RECTS를 다시 맞출 것. 책상·책상 오른쪽 끝(노트북)은 안 덮음 → 직접 치울 것
BG_RECTS = [(0, 0, 200, 120), (420, 0, 640, 125)]  # (x0, y0, x1, y1), 640x480. 책상 앞 가장자리 y 약 120(왼쪽)~130(오른쪽)
BG_REF = {"part": "configs/robot/head_bg_step.png", "office": "configs/robot/head_ref_1106.png"}  # 부품 시연(11/13) 첫 화면, 사무용품 v4·v5 구도(11/6)


def bg_filler(group):
    ref = cv2.cvtColor(cv2.imread(BG_REF[group]), cv2.COLOR_BGR2RGB)
    m = np.zeros(ref.shape[:2], bool)
    for x0, y0, x1, y1 in BG_RECTS:
        m[y0:y1, x0:x1] = True
    return lambda img: np.where(m[..., None], ref, img) if img.shape == ref.shape else img


PART_CENTER = (310, 332)  # 부품 투입 구역 한가운데 (head 화면). 11/20 부품 18/18 시도 위치의 평균 (x 250~365, y 325~340)


def pick_key(d, order):
    """여러 물체 중 다음에 집을 것을 고르는 정렬 키 (작을수록 먼저). 사무용품: 설정 순서 → 신뢰도.
    부품: 종류와 상관없이 투입 구역 한가운데에서 가까운 것부터 (11/27: 시연이 가운데뿐이라 잘 잡히는 것부터 치워 나머지가 가운데 쪽에 남게)"""
    name, conf, (x1, y1, x2, y2) = d
    if name in PART_POLICY:
        ranks = [order.index(p) for p in PART_POLICY if p in order]
        return (min(ranks) if ranks else len(order), ((x1 + x2) / 2 - PART_CENTER[0]) ** 2 + ((y1 + y2) / 2 - PART_CENTER[1]) ** 2)
    return (order.index(name) if name in order else len(order), -conf)


def mask_others(img, boxes, keep=None):
    """head 화면에서 다른 물체 박스 자리를 주변 책상으로 메움 (OpenCV 인페인팅, 640x480에서 약 12ms).
    시연은 책상에 물체 하나만 두고 녹화해서, 다른 물체가 보이면 정책이 그쪽으로 끌리거나 흔들림 (11/13, 5종 동시 정리).
    단색으로 덮으면 사각형 자국이 남아 그것도 방해물처럼 보임 → 인페인팅.
    ponytail: 팔이 가린 자리를 지나가면 그 부분 팔도 지워짐 → 문제 되면 쥐기 직전엔 가리기를 끄는 식으로"""
    m = np.zeros(img.shape[:2], np.uint8)
    for x1, y1, x2, y2 in boxes:
        m[max(0, y1 - MASK_PAD):y2 + MASK_PAD, max(0, x1 - MASK_PAD):x2 + MASK_PAD] = 255
    if keep:  # 집을 물체는 지우지 않음: 가까이 붙은 다른 물체를 가리다 집을 물체까지 지워지던 문제 (11/27 부품 여러 개)
        x1, y1, x2, y2 = keep
        m[max(0, y1 - MASK_PAD):y2 + MASK_PAD, max(0, x1 - MASK_PAD):x2 + MASK_PAD] = 0
    return cv2.inpaint(img, m, 5, cv2.INPAINT_NS)


def observe(robot, lock):
    """robot.get_observation()과 같은 내용. 시리얼 버스 읽기만 잠가서 전송 스레드가 오래 기다리지 않게"""
    with lock:
        obs = {f"{m}.pos": v for m, v in robot.bus.sync_read("Present_Position").items()}
    obs.update({k: cam.read_latest() for k, cam in robot.cameras.items()})  # 카메라는 자체 스레드가 받은 최신 프레임
    if HEAD_SHIFT:
        obs["head"] = shift_image(obs["head"], *HEAD_SHIFT)
    return obs


def shift_image(img, dx, dy):
    """화면을 (dx, dy)px 옮김. 바깥은 가장자리 색으로. ponytail: 이동만 보정, 회전(약 0.5도)은 못 고침 → 근본 해결은 카메라를 다시 맞추기"""
    return cv2.warpAffine(img, np.float32([[1, 0, dx], [0, 1, dy]]), img.shape[1::-1], borderMode=cv2.BORDER_REPLICATE)


SOFT_MIN = 0.33  # 부드러운 출발 시작 비율 (평활 0.3 × 0.33 ≈ 0.1에서 시작해 soft초 동안 0.3까지)
SOFT_DPS = 60.0  # 부드러운 출발 중 관절별 최대 속도(도/초). 처음엔 20%(12도/초)에서 soft초 동안 60까지. 그래도 빠르면 낮출 것
IDLE_DEG = 5.0  # 시작 대기 판정: 첫 동작과 팔 5관절 차이 합이 이 안이면 '제자리'


def plan_chunks(policy, post, steps, idle_skip=True):
    """예측마다 실행할 동작 수를 steps 순서대로 (마지막 값 반복). 예) (100, 40): 첫 예측은 100개 끝까지, 이후 40개씩 다시 봄.
    첫 예측을 길게 하면 출발 직후 다시 볼 때 시작 동작을 처음부터 다시 하는 왕복(움찔거림)이 사라짐 (11/13 물병 v5t 1만, 100이면 사라짐).
    시작 대기 건너뛰기도 여기서: 실행할 동작이 전부 제자리인 예측이면 앞쪽 대기를 버리고 움직이는 곳부터.
    11/6 시연은 시작 전에 약 1초 가만히 있던 것이 많아(물병 v2 8/50 → 11/6 33/60) v5가 '처음엔 기다리기'를 배움.
    v2·v4는 그런 예측이 없어 영향 없음 (11/13 오프라인, 물병 10개 시작 화면). 한 번 정상 예측이 나오면 대기 검사는 끝"""
    orig, st = type(policy).predict_action_chunk.__get__(policy), {"i": 0, "idle": idle_skip}

    def wrapped(batch):
        n_exec = steps[min(st["i"], len(steps) - 1)]
        st["i"] += 1
        policy.config.n_action_steps = n_exec  # select_action이 이 호출 뒤에 이 값으로 자름
        chunk, n = orig(batch), 0
        if st["idle"]:
            deg = post(chunk[0].clone())  # (100, 6) 도 단위
            moved = (deg - deg[0]).abs()[:, :5].sum(1) > IDLE_DEG
            n = int(moved.float().argmax()) if moved.any() else 0
            n = n if n >= n_exec else 0  # v2도 0.5초쯤 기다리게 배워서 그보다 짧은 대기는 그대로 둠
            if n:
                print(f"시작 대기 {n}동작 건너뜀")
            else:
                st["idle"] = False
        return chunk[:, n:]

    policy.predict_action_chunk = wrapped


BLEND_STEPS = 10  # 묶음 전환 때 섞는 동작 수 (30Hz에서 0.33초). 0 = 섞지 않음


class Prefetcher:
    """백그라운드 예측 (11/20): 다음 동작 묶음을 미리 다른 스레드에서 예측해서 CPU 추론 멈춤(약 270ms)을 없앰.
    지금 묶음의 n_exec개를 다 쓰기 lead스텝 전에 그 순간 화면으로 예측을 시작 → 예측 중에도 지금 묶음의 남은 동작(최대 100개)을 계속 실행
    → 끝나면 예측을 시작한 뒤 지나간 스텝 수만큼 새 묶음 앞을 건너뛰고 이어서 실행 (lerobot async inference와 같은 생각, 노트북 안에서)
    n_exec·시작 대기 건너뛰기는 plan_chunks가 감싼 predict_action_chunk가 그대로 정함"""

    def __init__(self, policy, pre, post, fps, blend=None):
        self.policy, self.pre, self.post, self.fps, self.blend = policy, pre, post, fps, BLEND_STEPS if blend is None else blend
        self.dev = torch.device(policy.config.device)
        self.chunk, self.i, self.n_exec = None, 0, 0
        self.job, self.launch_i, self.infer_s = None, 0, 0.3  # 진행 중인 예측 (스레드, 결과), 시작한 시점의 i, 최근 예측 시간
        self.waits = 0  # 묶음이 바닥나서 예측을 기다린 횟수 (0이 정상)

    def _predict(self, frame):
        t = time.perf_counter()
        with torch.inference_mode():
            chunk = self.policy.predict_action_chunk(self.pre(prepare_observation_for_inference(dict(frame), self.dev)))
            out = (self.post(chunk[0]), self.policy.config.n_action_steps)  # (N, 6) 도 단위, 이 묶음에서 실행할 개수
        self.infer_s = time.perf_counter() - t
        return out

    def _launch(self, frame):
        res = {}

        def run():
            try:
                res["out"] = self._predict(frame)
            except Exception as e:  # 메인 스레드에서 다시 올림
                res["err"] = e
        th = threading.Thread(target=run, daemon=True)
        th.start()
        self.job, self.launch_i = (th, res), self.i

    def _take(self, block):
        th, res = self.job
        if th.is_alive() and not block:
            return False
        th.join()
        self.job = None
        if "err" in res:
            raise res["err"]
        chunk, n_exec = res["out"]
        skip = min(self.i - self.launch_i, len(chunk) - 1)  # 예측에 쓴 화면 이후 이미 실행한 만큼 건너뜀
        new, old = chunk[skip:].clone(), self.chunk[self.i:]
        m = min(self.blend, len(old), len(new))  # 묶음 전환 섞기 (11/20): 팔이 계획보다 뒤처진 만큼 새 묶음 첫 동작이 어긋나 움찔 → 이전 묶음 남은 동작에서 천천히 넘어감
        if m:
            w = torch.arange(1, m + 1, dtype=new.dtype)[:, None] / (m + 1)  # 1/(m+1) → m/(m+1)
            new[:m] = (1 - w) * old[:m] + w * new[:m]
        self.chunk, self.n_exec, self.i = new, n_exec, 0
        return True

    def next(self, frame):
        """이번 스텝에 보낼 동작 (1, 6). frame = build_dataset_frame 결과"""
        if self.chunk is None:  # 첫 묶음은 기다려서 받음
            self.chunk, self.n_exec = self._predict(frame)
        elif self.i >= min(self.n_exec, len(self.chunk)):  # 이번 묶음 몫을 다 씀 → 다음 묶음이 준비됐으면 바꿈
            if self.i >= len(self.chunk):  # ponytail: 묶음을 끝까지 다 쓸 때까지 예측이 안 끝난 경우만 멈춤 (waits로 셈)
                self.waits += self.job is None or self.job[0].is_alive()  # 예측이 이미 끝나 있으면 안 기다림
                if self.job is None:
                    self._launch(frame)
            if self.job:
                self._take(block=self.i >= len(self.chunk))  # 아직 예측 중이면 지금 묶음의 남은 동작 계속
        lead = int(np.ceil(self.infer_s * self.fps)) + 2  # 예측 시간만큼 미리 시작 (30Hz, 270ms → 11스텝 전)
        if self.job is None and self.i >= min(self.n_exec, len(self.chunk)) - lead:
            self._launch(frame)
        a = self.chunk[self.i:self.i + 1]
        self.i += 1
        return a


def run_policy(robot, policy, pre, post, features, seconds, fps, smooth, pan_offset, poll_key=key, extra=None, rec=None, steps=None, idle_skip=True, soft=0.0, mask=None, mask_keep=None, preopened=False, empty=EMPTY_GRIP, max_dps=None, bg=None, prefetch=False, joint_hold=None, one_try=False, squeeze=0.0, boost=None):
    """정책으로 seconds초 구동. 스페이스로 조기 종료. 물체를 쥐면 LIFT_ACTIONS만큼 더 돌려 들어올린 뒤 끝냄.
    반환: (눌린 키 ' '/'q'/None, 쥐었으면 그때 명령하던 그리퍼 값 아니면 None)
    poll_key: 키 입력 대신 쓸 함수 (웹 UI가 ' '/'q'를 넘김). ESTOP이 켜지면 바로 멈춤
    정책은 fps로 다음 목표만 계산하고, 별도 스레드가 SEND_HZ로 시간에 맞춰 보간해서 계속 보냄
    → 관측·추론 시간이 들쭉날쭉해도 모터 명령 간격은 일정 (텔레옵처럼)
    rec: 리스트를 주면 스텝마다 (관측, 보낸 명령)을 쌓고, 교정 키로도 멈춤"""
    stops = (" ", "q") + (INTERVENE if rec is not None else ())
    policy.reset(); pre.reset(); post.reset()
    plan_chunks(policy, post, steps or (policy.config.n_action_steps,), idle_skip)  # steps 없으면 (웹 앱) 불러올 때 값 그대로
    lock, stop = threading.Lock(), threading.Event()  # 같은 시리얼 버스를 두 스레드가 씀 → 한 번에 하나만
    obs = observe(robot, lock)
    now = {m: obs[m] for m in features[ACTION]["names"]}
    seg = [(now, now, time.perf_counter())]  # (출발, 목표, 시작 시각). 튜플 통째로 바꿔서 스레드 간 일관성 유지

    def interp(t):
        fr, to, ts = seg[0]
        a = min(1.0, (t - ts) * fps)  # 정책 한 스텝(1/fps초)에 걸쳐 출발 → 목표
        return {m: fr[m] + (to[m] - fr[m]) * a for m in to}

    def sender():
        nxt = time.perf_counter()
        while not stop.is_set():
            with lock:
                robot.send_action(interp(time.perf_counter()))
            nxt += 1 / SEND_HZ  # 마감 시각 기준: 보내는 데 걸린 시간만큼 밀리지 않게
            time.sleep(max(0.0, nxt - time.perf_counter()))

    pf = Prefetcher(policy, pre, post, fps) if prefetch else None
    th = threading.Thread(target=sender, daemon=True)
    th.start()
    t0, steps, k, calc = time.perf_counter(), 0, None, []
    g, hold, lift = [], None, 0  # 그리퍼 관측 기록, 쥔 순간의 그리퍼 명령값, 쥔 뒤 남은 들어올리기 스텝
    close_st = [-1e9, False, 1e9]  # [닫기 전 최대 열림, 이번 닫기 기록함, 닫은 뒤 최소]
    try:
        while (time.perf_counter() - t0 < seconds and k not in stops and not (hold is not None and lift <= 0)
               and not ESTOP.is_set()):
            t = time.perf_counter()
            obs = observe(robot, lock)
            if bg:  # 작업 구역 밖 배경을 시연 화면으로 (정책 입력만)
                obs["head"] = bg(obs["head"])
                if not g:  # 첫 스텝만: 정책이 본 화면 확인용
                    cv2.imwrite("outputs/bg_head.jpg", cv2.cvtColor(obs["head"], cv2.COLOR_RGB2BGR))
            if mask:  # 다른 물체 가리기 (정책 입력만, 쥠 감지·기록은 그대로)
                obs["head"] = mask_others(obs["head"], mask, mask_keep)
                if not g:  # 첫 스텝만
                    cv2.imwrite("outputs/masked_head.jpg", cv2.cvtColor(obs["head"], cv2.COLOR_RGB2BGR))  # 확인용: 정책이 본 첫 화면
            g.append(obs["gripper.pos"])
            if close_st[1] and g[-1] > close_st[2] + 5:  # 닫은 뒤 다시 5 이상 열면 새 닫기를 기다림
                close_st[:] = [g[-1], False, g[-1]]
            if g[-1] > close_st[0] and not close_st[1]:  # 닫기 시작 순간 잡기: 최대 열림 갱신 → 거기서 5 이상 닫히면 그때 자세
                close_st[0] = g[-1]
            elif not close_st[1] and g[-1] < close_st[0] - 5:
                CLOSE_POSE.clear()
                CLOSE_POSE.update({m: obs[m] for m in features[ACTION]["names"]})
                close_st[1:] = [True, g[-1]]
            close_st[2] = min(close_st[2], g[-1])
            frame = build_dataset_frame(features, obs, prefix=OBS_STR)
            act = make_robot_action(pf.next(frame) if pf else predict_action(frame, policy, torch.device(policy.config.device), pre, post,
                                                                             policy.config.use_amp), features)
            act["shoulder_pan.pos"] += pan_offset  # 모델이 좌우로 한쪽에 치우칠 때 보정
            if joint_hold:  # 접근 뒤 관절 이동량 제한: (접근 자세, {관절: (아래, 위)}). 종이 좌우, 테이프 앞으로 뻗기 (11/20)
                pose, spec = joint_hold
                for j, (lo, hi) in spec.items():
                    k, c = f"{j}.pos", pose[f"{j}.pos"]
                    act[k] = min(c + hi, act[k]) if hi is not None else act[k]
                    act[k] = max(c + lo, act[k]) if lo is not None else act[k]
            for m, v in (extra or {}).items():  # 그 밖의 관절 보정 (reach_fix: 덜/더 뻗기)
                act[m] += v
            last = seg[0][1]  # 직전 목표
            sm = smooth if soft <= 0 else smooth * min(1.0, SOFT_MIN + (1 - SOFT_MIN) * (t - t0) / soft)  # 부드러운 출발: 처음 soft초는 평활을 강하게
            act = {m: last[m] + sm * (act[m] - last[m]) for m in act}  # 지수 평활: 덜 학습된 ACT의 들쭉날쭉한 예측을 고르게
            if soft > 0 and t - t0 < soft:  # 부드러운 출발 속도 상한: 평활만으론 첫 시도(모델 예열로 느림) 뒤 시도에서 빠름
                cap = SOFT_DPS * max(0.2, (t - t0) / soft) / fps  # 한 스텝 최대 이동(도), 20% → 100%
                act = {m: last[m] + max(-cap, min(cap, act[m] - last[m])) for m in act}
            if max_dps:  # 전체 속도 상한: 동작 묶음이 바뀔 때 목표가 튀어도 갑자기 빨라지지 않게 (11/20 부품)
                cap = max_dps / fps
                act = {m: last[m] + max(-cap, min(cap, act[m] - last[m])) for m in act}
            tn = time.perf_counter()
            seg[0] = (interp(tn), act, tn)  # 지금 보내던 위치에서 새 목표로 (같은 시각 기준이라 뒤로 튀지 않음)
            if rec is not None:
                rec.append((obs, act))
            calc.append(time.perf_counter() - t)
            if hold is None and grasped(g, fps, preopened, empty):
                hold, lift, grip0 = max(0.0, act["gripper.pos"] - squeeze), LIFT_ACTIONS, g[-1]
                act["gripper.pos"] = hold  # 조이기: 쥔 뒤 그리퍼 목표를 더 닫힌 쪽으로 (seg가 같은 dict를 보내서 바로 반영)
                if boost:
                    with lock:  # 보내는 스레드와 버스를 같이 쓰지 않게
                        grip_boost(robot, boost)
                GRASP_POSE.clear()
                GRASP_POSE.update({m: obs[m] for m in features[ACTION]["names"]})
                print(f"쥠 감지 (그리퍼 {g[-1]:.1f}) → {LIFT_ACTIONS}스텝 더 들어올린 뒤 수거함 자세로")
            elif hold is not None and g[-1] > grip0 + 3:  # 들어올리다 다시 벌림 = 정책이 다시 잡으려는 중 → 취소
                hold = None
                print("그리퍼를 다시 벌림 → 쥠 취소, 정책 계속")
            elif hold is not None:
                hold, lift = min(act["gripper.pos"], hold) if squeeze else act["gripper.pos"], lift - 1  # 들어올리는 동안도 정책이 그리퍼를 더 조일 수 있음 → 마지막 명령값을 유지 (조이기면 더 닫힌 쪽)
                act["gripper.pos"] = hold
            elif one_try and missed(g, fps, preopened, empty):  # 한 번 놓치면 이번 시도 끝 (강화학습)
                print(f"놓침 (그리퍼 {g[-1]:.1f}, 빈손) → 이번 시도 끝, 복귀")
                break
            steps, k = steps + 1, poll_key()
            time.sleep(max(0.0, 1 / fps - (time.perf_counter() - t)))
    finally:
        stop.set()
        th.join()
    # ponytail: 동작 묶음을 새로 예측하는 스텝은 CPU에서 0.2~0.3초 → 그동안은 목표에 멈춰 있음. 없애려면 GPU 서버 추론(async_inference)
    print(f"정책 루프 {steps / (time.perf_counter() - t0):.0f}Hz (목표 {fps}), 스텝 계산 평균 {1000 * sum(calc) / max(1, len(calc)):.0f}ms"
          f" / 최대 {1000 * max(calc, default=0):.0f}ms / 100ms 넘은 스텝 {sum(c > 0.1 for c in calc)}개"
          + (f" / 백그라운드 예측: 묶음 바닥나서 기다림 {pf.waits}번, 예측 {1000 * pf.infer_s:.0f}ms" if pf else ""))
    return k, hold


def load_knn(name, repos=("v2", "demo")):
    """시연 표 [(x, y, 이름, 에피소드, 동작 배열)]. 위치는 demo_map 표(json)에서 읽음 (영상을 여기서 읽으면 av 때문에 카메라가 안 열림)"""
    table = []
    for repo, dx, dy in [r for k, r in (("v2", (f"pick_{name}_v2", *V2_TO_NOW)), ("demo", (f"pick_{name}_demo", 0, 0))) if k in repos]:
        pos_file = Path(f"outputs/demo_map/{repo}.json")
        files = glob.glob(str(DATA_ROOT / repo / "data/chunk-*/file-*.parquet"))
        if not files:
            continue
        if not pos_file.exists():
            raise SystemExit(f"위치 표 없음: python scripts/demo_map.py {repo}")
        pos = dict(json.loads(pos_file.read_text()))
        df = pd.concat(pd.read_parquet(f, columns=["episode_index", "frame_index", "action"]) for f in files)
        if set(df["episode_index"].unique()) - set(pos):
            raise SystemExit(f"위치 표가 오래됨: python scripts/demo_map.py {repo}")
        for ep, g in df.groupby("episode_index"):
            if pos[ep]:
                table.append((pos[ep][0] + dx, pos[ep][1] + dy, repo, int(ep), np.stack(g.sort_values("frame_index")["action"].to_numpy())))
    return table


def nearest_demo(table, box):
    """박스 중심과 시작 위치가 가장 가까운 시연, 거리(px)"""
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    d = min(table, key=lambda t: (t[0] - cx) ** 2 + (t[1] - cy) ** 2)
    return d, float(np.hypot(d[0] - cx, d[1] - cy))


def run_replay(robot, actions, names, fps, poll_key=key):
    """시연 동작 재생 (첫 자세까지 1초, 이후 fps로). run_policy와 같은 반환: (눌린 키, 쥐었으면 마지막 그리퍼 명령 아니면 None). 끝까지 재생해야 들어 올림까지 끝남"""
    move_to(robot, dict(zip(names, actions[0].tolist())), 1.0)
    g, grip, k, next_read, t0, seen = [], names.index("gripper.pos"), None, 0.0, time.perf_counter(), False
    while not ESTOP.is_set() and k not in (" ", "q"):
        t = (time.perf_counter() - t0) * fps
        if t >= len(actions) - 1:
            break
        i, a = int(t), t - int(t)
        robot.send_action(dict(zip(names, (actions[i] + (actions[i + 1] - actions[i]) * a).tolist())))
        if t >= next_read:  # 정책 실행과 같은 간격으로 쥠 판단
            g.append(robot.bus.sync_read("Present_Position")["gripper"])
            seen, next_read, k = seen or grasped(g, fps), t + 1, poll_key()
        time.sleep(1 / SEND_HZ)
    return k, float(actions[-1][grip]) if seen else None


def takeover(robot, teleop, features, poll_key=key):
    """팔은 멈춘 채 리더를 맞추게 한 뒤 넘겨받아 30Hz로 녹화. 반환: ([(관측, 리더 명령)], 마지막 그리퍼 명령), q면 (None, None)"""
    names, lock = features[ACTION]["names"], threading.Lock()
    print("팔 멈춤. 리더를 팔로워 자세에 맞추고 i (q=이번 시도 버리기)")
    while True:
        now, lead = observe(robot, lock), teleop.get_action()
        diff = {m: lead[m] - now[m] for m in names}
        worst = max(abs(v) for v in diff.values())
        print("\r  리더-팔로워: " + " ".join(f"{m.split('.')[0][:5]} {v:+5.1f}" for m, v in diff.items()) + f"  최대 {worst:4.1f} ", end="", flush=True)
        k = poll_key()
        if k == "q" or ESTOP.is_set():
            print()
            return None, None
        if k in INTERVENE:
            if worst <= ALIGN_MAX:
                break
            print(f"\n  차이가 {ALIGN_MAX:.0f}보다 큼 → 더 맞추고 다시 i")
        time.sleep(0.05)
    start = {m: now[m] for m in names}
    for i in range(1, 16):  # 남은 차이를 0.5초에 걸쳐 없앰 (팔이 튀지 않게). 이 구간은 저장 안 함
        lead = teleop.get_action()
        robot.send_action({m: start[m] + (lead[m] - start[m]) * i / 15 for m in names})
        time.sleep(1 / TAKEOVER_FPS)
    print(f"\n녹화 중: 집어서 들어 올린 뒤 i (q=버리기, 최대 {TAKEOVER_MAX_S}초)")
    frames, t0, act = [], time.perf_counter(), lead
    while time.perf_counter() - t0 < TAKEOVER_MAX_S and not ESTOP.is_set():
        t = time.perf_counter()
        obs, act = observe(robot, lock), teleop.get_action()
        robot.send_action(act)
        frames.append((obs, act))
        k = poll_key()
        if k == "q":
            return None, None
        if k in INTERVENE:
            break
        time.sleep(max(0.0, 1 / TAKEOVER_FPS - (time.perf_counter() - t)))
    hz = len(frames) / (time.perf_counter() - t0)
    print(f"{len(frames)}프레임, {hz:.0f}Hz" + (" ← 30Hz보다 많이 느림. 동작 속도가 시연과 달라짐" if hz < 25 else ""))
    return frames, act["gripper.pos"]


class Collector:
    """모은 시도를 물체·종류별 데이터셋에 에피소드로 저장. 기존 데이터셋은 건드리지 않음 → 재학습 때 합침"""

    def __init__(self, features, robot_type, task):
        self.features, self.robot_type, self.task, self.open = features, robot_type, task, {}

    def _get(self, repo):
        if repo not in self.open:
            root = DATA_ROOT / repo
            opts = dict(root=root, vcodec="h264", streaming_encoding=True)  # record_pick.yaml과 같은 인코딩
            self.open[repo] = (LeRobotDataset(f"local/{repo}", **opts) if (root / "meta/info.json").exists() else
                               LeRobotDataset.create(f"local/{repo}", FPS, self.features, robot_type=self.robot_type, **opts))
        return self.open[repo]

    def save(self, kind, name, frames):
        repo = f"pick_{name}_{kind}"
        ds = self._get(repo)
        for obs, act in frames:
            ds.add_frame({**build_dataset_frame(self.features, obs, OBS_STR),
                          **build_dataset_frame(self.features, act, ACTION), "task": self.task})
        ds.save_episode()
        print(f"저장: {repo} {ds.num_episodes}개 ({len(frames)}프레임)")

    def close(self):
        for ds in self.open.values():
            ds.finalize()  # 안 하면 parquet이 깨짐


def move_to(robot, target, seconds, ease=False):
    """현재 관절값에서 target까지 직선 보간으로 이동. ease: 천천히 출발해서 천천히 멈춤 (smoothstep)"""
    start = {k: v for k, v in robot.get_observation().items() if k.endswith(".pos")}
    n = max(1, int(seconds * FPS))
    for i in range(1, n + 1):
        if ESTOP.is_set():
            return
        a = i / n
        a = a * a * (3 - 2 * a) if ease else a
        robot.send_action({k: start[k] + (target[k] - start[k]) * a for k in target})
        time.sleep(1 / FPS)


APPROACH_DEG_S = 40  # 접근 이동 최대 속도 (11/13: 25 → 40, 느리다는 의견) (관절 하나가 초당 이 각도 넘게 돌지 않게). 처음 시험 때 2.5초 고정은 너무 과감했음 (11/13)


def approach_move(robot, target):
    """접근 자세로 두 단계 이동: ① 지금 높이 그대로 좌우 회전·손목 회전·그리퍼만 → ② 팔을 내림. 둘 다 천천히 출발·정지
    home에서 바로 직선으로 가면 팔이 낮게 휘둘러져 위협적이고 물체를 칠 수 있음"""
    now = {k: v for k, v in robot.get_observation().items() if k.endswith(".pos")}
    first = {**now, **{k: target[k] for k in ("shoulder_pan.pos", "wrist_roll.pos", "gripper.pos") if k in target}}
    for goal in (first, {**now, **target}):
        cur = {k: v for k, v in robot.get_observation().items() if k.endswith(".pos")}
        big = max(abs(goal[k] - cur[k]) for k in goal if k != "gripper.pos")
        move_to(robot, goal, max(0.7, big / APPROACH_DEG_S), ease=True)


# 강화학습 자동 리셋 (11/20): 성공하면 그 자리에 놓지 않고 9칸(check_head.MARKS, 측정 칸) 중 다른 칸으로 옮겨 놓음 → 사람 없이 여러 위치를 계속 시도
RESET_CELLS = [(x, y) for y in (345, 395) for x in (460, 383, 305, 238, 172)]  # 로봇 가까운 줄(y 240)은 사각지대라 뺌 (11/20), 대신 가운데·앞줄을 5칸씩
RESET_MIN_PX, RESET_JITTER = 80, 15  # 지금 자리에서 이만큼 먼 칸만, 칸 안에서 ±이만큼 흔듦
PLACE_LEAD = 30  # 놓는 자세 = 접근 식(lead 30, 쥐기 1초 전 자세): 물체 바로 위 낮은 곳


def place_at(robot, fits, name, xy, hold):
    """쥔 물체를 화면 좌표 xy 위치로 옮김 (놓기는 release_and_home). 지금 높이로 좌우 회전 → 내림 (approach_move)"""
    from approach_map import predict
    pose = {f"{j}.pos": v for j, v in predict(fits.get(name) or fits["all"], xy).items()}
    approach_move(robot, {**pose, "gripper.pos": hold})


GRASP_CHECK = False  # 11/20: 11/06 v2 성공은 차이 ±7px 안이지만 오늘 v4 정상 성공도 -15px 근처 → 경계를 v4 기준으로 다시 정할 때까지 기록만
GRASP_TOL = (5.0, 15.0)  # 성공해도 시연 쥐는 자세와 이보다 다르면 '다른 곳을 잡음' → 실패 (pan 도, 뻗기 px ≈ 자세 식 오차의 2배). 11/20: 시연은 테이프 아랫부분, 강화학습은 윗부분을 잡아도 들려서 성공 → 학습 혼란
AUTO_FIX_LIMIT = (3.0, 15.0)  # 자동 보정 한 번에 고치는 최대 (pan 도, reach px). 쥐는 순간 자세 식 오차(테이프 pan 2.6도, 어깨·팔꿈치 4도대)보다 크게 튀지 않게


def auto_fix(name, xy, pose, used, fits0):
    """실패한 시도의 '닫기 시작한 순간 관절값'을 시연에서 같은 위치를 쥐던 자세(접근 식 lead 0)와 비교해 보정 목표를 계산 (11/20).
    pan: 실제 - 시연 = e → 새 Δpan = 쓴 Δpan - e. reach: 어깨·팔꿈치 차이를 REACH_SLOPE로 px 환산 (reach_fix(px) = -(a, b)·px 이므로
    차이 e를 지우는 px = (a·e_lift + b·e_elbow) / (a² + b²)) → 새 Δreach = 쓴 Δreach + px. 반환 (목표 [Δpan, Δreach], 오차 설명) 또는 (None, 이유)"""
    if not pose or name not in fits0:
        return None, "닫은 순간 없음", None
    from approach_map import predict
    demo = predict(fits0[name], xy)
    e_pan = pose["shoulder_pan.pos"] - demo["shoulder_pan"]
    e_l, e_e = pose["shoulder_lift.pos"] - demo["shoulder_lift"], pose["elbow_flex.pos"] - demo["elbow_flex"]
    a, b = REACH_SLOPE.get(name, (0.0, 0.0))
    px = (a * e_l + b * e_e) / (a * a + b * b) if a or b else 0.0
    fix = np.array([-np.clip(e_pan, -AUTO_FIX_LIMIT[0], AUTO_FIX_LIMIT[0]), np.clip(px, -AUTO_FIX_LIMIT[1], AUTO_FIX_LIMIT[1])])
    return (np.asarray(used, float) + fix, f"pan 차이 {e_pan:+.1f}도, 어깨 {e_l:+.1f} 팔꿈치 {e_e:+.1f} → 뻗기 {px:+.0f}px",
            (e_pan, px))


def pick_reset_cell(box, rng=np.random):
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    far = [c for c in RESET_CELLS if np.hypot(c[0] - cx, c[1] - cy) > RESET_MIN_PX]
    x, y = far[rng.randint(len(far))]
    return x + rng.uniform(-RESET_JITTER, RESET_JITTER), y + rng.uniform(-RESET_JITTER, RESET_JITTER)


def grip_boost(robot, gains=None):
    """그리퍼 P 계수·토크 상한 바꾸기 (RAM 레지스터라 전원을 끄면 기본으로 돌아감). None = 기본값으로"""
    p, t = gains or GRIP_DEFAULT
    robot.bus.write("P_Coefficient", "gripper", p)
    robot.bus.write("Torque_Limit", "gripper", t)


def release_and_home(robot, bin_name):
    now = {k: v for k, v in robot.get_observation().items() if k.endswith(".pos")}
    move_to(robot, {**now, "gripper.pos": POSES[f"bin_{bin_name}_drop"]["gripper.pos"]}, 0.5)  # 자세 그대로 그리퍼만 열기
    grip_boost(robot)
    time.sleep(0.5)
    move_to(robot, POSES["home"], 3.0)


def carry_and_drop(robot, bin_name, hold):
    """쥔 채로 (정책이 들어올린 자세에서 바로) 수거함 위 → 놓는 자세로 내려서 그리퍼 열기 → home"""
    keep = lambda pose: {**POSES[pose], "gripper.pos": hold}  # 이동 중엔 쥔 그리퍼 값 유지
    move_to(robot, keep(f"bin_{bin_name}_above"), 3.0)
    move_to(robot, keep(f"bin_{bin_name}_drop"), 1.0)
    move_to(robot, POSES[f"bin_{bin_name}_drop"], 0.5)  # 그리퍼 열기
    grip_boost(robot)
    time.sleep(0.5)
    # 수거함 안에서 바로 home으로 가면 벽에 걸림 (11/27 물체별로 낮게 놓으면서) → 그리퍼를 연 채 위쪽 자세로 올라간 뒤 home
    move_to(robot, {**POSES[f"bin_{bin_name}_above"], "gripper.pos": POSES[f"bin_{bin_name}_drop"]["gripper.pos"]}, 1.0)
    move_to(robot, POSES["home"], 3.0)


def rates(rows):
    """[(class, 'y'/'n'), ...] → {class: (성공, 시도)}"""
    out = {}
    for c, ok in rows:
        y, n = out.get(c, (0, 0))
        out[c] = (y + (ok == "y"), n + 1)
    return out


def fmt(r):
    return ", ".join(f"{c} {y}/{n} ({100 * y / n:.0f}%)" for c, (y, n) in sorted(r.items())) or "기록 없음"


def tag(r):
    """기록 한 줄 → 'bottle 보정O' 처럼 물체 + 보정 여부 (예전 기록엔 fix 칸이 없어 물체만)"""
    step = f" {r['step']}" if r.get("step") else ""  # 체크포인트끼리 비교할 때 성공률이 섞이지 않게
    opts = f" a{r['n_action_steps']} f{r['fps']}" if r.get("n_action_steps") else ""  # 옵션이 다른 시도도 섞이지 않게
    return r["class"] + step + opts + {"on": " 보정O", "off": " 보정X"}.get(r.get("fix") or "", "")


def zone(r):
    """head 화면 x → 위치 구간 (로봇 기준. 로봇 왼쪽 = 화면 오른쪽). 경계는 약했던 양 끝 기준"""
    x = int(r.get("x") or -1)
    return "?" if x < 0 else "로봇오른쪽" if x < 250 else "로봇왼쪽" if x > 420 else "가운데"


def file_rates():
    if not LOG.exists():
        return {}
    with LOG.open(encoding="utf-8-sig") as f:
        return rates((tag(r), r["success"]) for r in csv.DictReader(f))


def rotate_old_log(log=None):
    """칸이 다른 예전 기록은 run_log_MMDD.csv로 옮겨 보관 (같은 파일에 칸이 어긋나게 섞이지 않게)"""
    log = log or LOG
    if not log.exists():
        return
    with log.open(encoding="utf-8-sig") as f:
        if next(csv.reader(f), None) == LOG_COLS:
            return
    log.rename(log.with_name(f"{log.stem}_{datetime.fromtimestamp(log.stat().st_mtime):%m%d}{log.suffix}"))


def run_opts(args, name):
    """이 물체에 쓸 (steps, grip, dps, bg). 명령에서 준 값이 묶음 기본값보다 우선. grip 음수·dps 0 = 끔"""
    d = {**RUN_OPTS["part" if name in PART_POLICY else "office"], **CLASS_RUN_OPTS.get(name, {})}
    steps = tuple(args.n_action_steps) if args.n_action_steps else d["steps"]
    grip = d["grip"] if args.start_grip is None else (None if args.start_grip < 0 else args.start_grip)
    dps = d["dps"] if args.max_dps is None else (args.max_dps or None)
    bg = d["bg"] if args.bg is None else args.bg == "on"
    pf = d["pf"] if args.prefetch is None else args.prefetch == "on"
    return steps, grip, dps, bg, pf


def opts_label(steps, grip, dps, bg=False, pf=False):
    """기록의 n_action_steps 칸: '100>30>20 g1 d150 bg pf' (예전 기록은 '60>30>20'만) → --stats가 옵션별로 나눠 셈"""
    return (">".join(map(str, steps)) + (f" g{grip:g}" if grip is not None else "") + (f" d{dps:g}" if dps else "")
            + (" bg" if bg else "") + (" pf" if pf else ""))


def run_meta(args, name):
    """시도마다 남기는 버전·옵션. 보고서에서 어떤 조건의 결과인지 이 칸들로 구분"""
    on, hold = approach_opts(args, name)
    ap = (f" ap{args.approach_lead}" if on else "") + "".join(  # 접근 모드, 접근 뒤 이동량 제한 (예: ph3 = 좌우 ±3, lh20 = 어깨 +20까지)
        f" {j[9]}h{hi:g}" for j, (lo, hi) in (hold or {}).items() if hi is not None)
    return [ckpt_path(name, args.step, args.ver), args.fps, opts_label(*run_opts(args, name)) + ap, args.smooth, args.seconds, args.yolo, COMMIT]


def approach_opts(args, name):
    """이 물체에 접근 모드를 쓸지, 접근 뒤 관절 이동량 제한 {관절: (아래, 위)} (None = 제한 없음). --pan_hold·--lift_hold가 기본값보다 우선"""
    if args.approach == "off" or (args.approach == "auto" and name not in CLASS_APPROACH):
        return False, None
    hold = dict(CLASS_APPROACH.get(name) or {})
    if args.pan_hold is not None:
        hold["shoulder_pan"] = (-args.pan_hold, args.pan_hold)
    if args.lift_hold is not None:
        hold["shoulder_lift"] = (None, args.lift_hold)
    return True, hold or None


# 명령 옵션을 하나도 안 준 것과 같은 값 (웹 앱처럼 argparse 없이 run_opts·approach_opts·prepare_pick을 쓸 때)
RUN_DEFAULTS = argparse.Namespace(n_action_steps=None, start_grip=None, max_dps=None, bg=None, prefetch=None,
                                  approach="auto", pan_hold=None, lift_hold=None, approach_lead=45)


def load_approach_fits(lead=45):
    return json.loads(Path(f"configs/robot/approach_fit_lead{lead}.json").read_text(encoding="utf-8"))


def bg_fillers():
    """부품 여부 → 배경 덮기 함수"""
    return {True: bg_filler("part"), False: bg_filler("office")}


def prepare_pick(robot, name, box, args, fits, pan_shift=0.0):
    """정책 실행 전 준비 (run_auto·웹 앱 공용). 물체별 접근 모드면 접근 자세로, 아니면 그리퍼를 시연 시작처럼 닫음.
    pan_shift: 접근 자세 좌우에 더할 값 (강화학습 보정). 반환: (접근했는지, 접근 자세 {관절.pos: 값} 또는 None)"""
    on, _ = approach_opts(args, name)
    if on and name in fits and any(box):
        from approach_map import predict as approach_pose
        target = {f"{j}.pos": v for j, v in approach_pose(fits[name], ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)).items()}
        target["shoulder_pan.pos"] += pan_shift
        target["gripper.pos"] = fits[name]["grip"]
        print("[접근] " + " ".join(f"{k.split('.')[0][:5]} {v:+.0f}" for k, v in target.items()) + " 으로 이동 후 ACT")
        approach_move(robot, target)
        return True, target
    grip = run_opts(args, name)[1]
    if grip is not None:  # 시연은 거의 모두 그리퍼 닫힘(약 1)에서 시작, home은 13.9 → 정책이 먼저 시작 자세로 돌아가며 꿈틀 (11/20)
        cur = {k: v for k, v in robot.get_observation().items() if k.endswith(".pos")}
        move_to(robot, {**cur, "gripper.pos": grip}, 0.5)
    return False, None


def pick_kwargs(args, name, pre, ap_pose, fillers):
    """run_policy에 넘길 물체별 실행 옵션 (run_auto·웹 앱 공용)"""
    steps, _, dps, bg_on, pf = run_opts(args, name)
    hold = approach_opts(args, name)[1]
    return dict(steps=steps, max_dps=dps, bg=fillers[name in PART_POLICY] if bg_on else None, prefetch=pf, preopened=pre,
                empty=EMPTY_GRIP_BY.get(name, EMPTY_GRIP), joint_hold=(ap_pose, hold) if pre and hold else None,
                squeeze=GRIP_SQUEEZE.get(name, 0.0), boost=GRIP_BOOST.get(name))


def choose_classes(only):
    """시작할 때 집을 물체 고르기. --only가 있으면 그대로, 없으면 번호로 입력 (Enter = 전부)"""
    names = list(PLAN)
    if only:
        bad = [n for n in only if n not in PLAN]
        if bad:
            raise SystemExit(f"없는 물체: {bad}. 고를 수 있는 것: {names}")
        return only
    print("집을 물체 (사무용품: " + " ".join(f"{i}.{n}" for i, n in enumerate(names, 1) if n not in PART_POLICY) +
          " / 부품: " + " ".join(f"{i}.{n}" for i, n in enumerate(names, 1) if n in PART_POLICY) + ")")
    r = input("번호를 띄어 쓰기로 (예: 6 7 8 = 부품만, Enter = 전부, o = 사무용품만, p = 부품만): ").strip().lower()
    if not r:
        return names
    if r in ("o", "p"):
        return [n for n in names if (n in PART_POLICY) == (r == "p")]
    return [names[int(i) - 1] for i in r.split()]


def connect_robot(robot, tries=5):
    """robot.connect()에서 카메라만 가끔 안 열림 (11/27: 단독으로는 열리는 번호가 run_auto 안에서 DSHOW 'can't be used to capture by index').
    모터 연결은 된 상태라 못 연 카메라만 1초 간격으로 다시 열고 나머지 설정(configure)을 마저 함. 모터 오류는 그대로 냄"""
    try:
        return robot.connect()
    except ConnectionError as e:
        if not robot.bus.is_connected:
            raise
        print(f"카메라 연결 실패 → 다시 시도: {e}")
    for name, cam in robot.cameras.items():
        for i in range(tries):
            if cam.is_connected:
                break
            time.sleep(1)
            try:
                cam.connect()
            except ConnectionError:
                print(f"  {name} 카메라 다시 시도 {i + 1}/{tries} 실패")
                if i == tries - 1:
                    raise
    robot.configure()


def main():
    global LOG, HEAD_SHIFT, PART_VER, PART_STEP
    ap = argparse.ArgumentParser()
    ap.add_argument("--yolo", default="models/best.pt")
    ap.add_argument("--step", default="100000", help="사무용품 체크포인트 스텝 폴더 (010000 ~ 100000, v5는 200000·260000도). 기본 v4 10만 = 웹 앱과 같음 (11/20 기본값 변경, 전엔 v2 1만)")
    ap.add_argument("--only", nargs="+", help="집을 물체 (예: --only stepS stepM stepL). 없으면 시작할 때 번호로 고름")
    ap.add_argument("--ver", default="v4", help="데이터 버전 (VERS 외에 품목 추가 도구가 만든 이름도 됨, 예: d1127t = act_pick_<물체>_d1127t). v3는 지우개·종이만(나머지 v2), v4의 지우개는 v4a, v4b는 지우개만 B")
    ap.add_argument("--v3", dest="ver", action="store_const", const="v3", help="= --ver v3 (예전 명령 호환)")
    ap.add_argument("--stats", action="store_true", help="로봇 없이 run_log.csv 성공률만 출력")
    ap.add_argument("--seconds", type=float, default=20, help="정책 최대 실행 시간 (녹화 episode_time_s와 비슷하게)")
    ap.add_argument("--device", default="cpu")
    ap.add_argument("--no_idle_skip", action="store_true", help="시작 대기 건너뛰기 끄기 (비교 영상용: v5 10만이 출발 못 하던 상태 재현)")
    ap.add_argument("--n_action_steps", type=int, nargs="+", default=None, help="ACT 동작 묶음 중 실행할 개수(1~100). 30~50이면 가까이 가서 다시 보고 보정. "
                    "여러 개면 예측 순서대로 (마지막 값 반복). 생략하면 RUN_OPTS: 사무용품 60 20, 부품 100 20 (11/20)")
    ap.add_argument("--pan_offset", type=float, default=None, help="정책 shoulder_pan 출력에 더할 값. 생략하면 클래스별 PAN_OFFSET (늘 한쪽으로 빗나갈 때)")
    ap.add_argument("--mask_others", action="store_true", help="여러 물체를 둘 때, 정책 입력 head 화면에서 지금 집는 물체 외의 물체를 책상 색으로 가림. 첫 화면은 outputs/masked_head.jpg")
    ap.add_argument("--soft_start", type=float, default=1.0, help="부드러운 출발: 처음 이 초 동안 평활을 강하게(0.1→0.3) 해서 천천히 출발. 0 = 끔 (11/13 버전 비교 측정은 0). 웹 앱도 1초")
    ap.add_argument("--max_dps", type=float, default=None, help="관절별 최대 속도(도/초), 전체 구간. 0 = 끔. 생략하면 RUN_OPTS (부품 150, 사무용품 180). 부품 시연 상위 0.1%%: wrist_flex 260, 나머지 55~130")
    ap.add_argument("--start_grip", type=float, default=None, help="정책 시작 전 그리퍼를 이 값으로. -1 = 끔. 생략하면 RUN_OPTS (둘 다 1). 시연 시작은 거의 모두 약 1, home은 13.9")
    ap.add_argument("--bg", choices=["on", "off"], default=None, help="책상 너머 위쪽 띠(바닥 슬리퍼·오른쪽 위 사람 자리) 정책 입력을 시연 화면으로 덮기. 생략하면 RUN_OPTS (둘 다 on). 첫 화면 outputs/bg_head.jpg")
    ap.add_argument("--blend", type=int, default=None, help="동작 묶음 전환 때 섞는 동작 수 (기본 BLEND_STEPS 10). 0 = 섞지 않음 (11/20 부품 18/18은 섞기 추가 전)")
    ap.add_argument("--prefetch", choices=["on", "off"], default=None, help="백그라운드 예측: 다음 동작 묶음을 미리 예측해 CPU 추론 멈춤(약 270ms) 없앰. 생략하면 RUN_OPTS (둘 다 on)")
    ap.add_argument("--smooth", type=float, default=0.3, help="동작 평활 (1=끔, 작을수록 부드럽지만 늦게 따라감). 10k 체크포인트 기준 0.3이면 시연 데이터 수준")
    ap.add_argument("--no_pan_fit", action="store_true", help="위치별 좌우 회전 보정(PAN_FIT) 끄기 (비교 시험용)")
    ap.add_argument("--calib", action="store_true", help="보정 모드: 시도마다 빗나간 쪽(좌/우/앞/뒤)을 입력하면 configs/robot/calib.json 보정표가 고쳐짐")
    ap.add_argument("--reach_px", type=float, default=None, help="뻗는 거리 보정: 물체가 이만큼(px) 가까이 있는 것처럼 (+ = 덜 뻗음). 생략하면 보정표(calib.json)")
    ap.add_argument("--pan_scale", type=float, default=1.0, help="PAN_FIT 보정 배율. 실제 로봇 오차가 녹화로 잰 것보다 크면 키움 (outputs/pan_debug.csv 차이가 0에 가깝게)")
    ap.add_argument("--fps", type=float, default=FPS, help="정책 루프 속도. 낮추면 느리게 (시간도 그만큼 늘릴 것: --seconds)")
    ap.add_argument("--bin", action="store_true", help="쥐면 수거함까지 옮김. 없으면(측정) 쥐고 들어 올린 뒤 그 자리에서 놓고 home (수거함 이동은 웹 앱에서 확인 완료)")
    ap.add_argument("--collect", action="store_true", help="교정(i)·성공 시도 저장 모드. 맨 위 설명 참고")
    ap.add_argument("--auto", action="store_true", help="--rl과 함께: 묻지 않고 계속 돌림 (쥠 감지로 자동 판정, 성공 시도 자동 저장, 끝나면 home → 바로 다음 시도). "
                    "시도 중 스페이스/q = 그 시도만 중단, 시도 사이에 q = 끝. 물체가 3번(6초) 안 보이면 끝")
    ap.add_argument("--reset", action="store_true", help="--rl과 함께: 성공하면 9칸 중 다른 칸으로 옮겨 놓음 (자동 리셋, --auto와 같이 쓰면 사람 없이 여러 위치 학습)")
    ap.add_argument("--episodes", type=int, default=0, help="--auto에서 이만큼 시도하면 끝 (0 = q 누를 때까지)")
    ap.add_argument("--rl", choices=["train", "eval"], help="강화학습 A (rl_bandit.py): 위치별 Δpan·Δreach를 y/n 보상으로 학습(train) 또는 학습한 평균으로 측정(eval). "
                    "상태 outputs/rl/<물체>.json, 기록 run_log_rl.csv. 성공 시도는 pick_<물체>_rl로 저장 (B 재학습용)")
    ap.add_argument("--knn", action="store_true", help="정책 대신 가장 가까운 시연 재생 (비교 기준). 맨 위 설명 참고")
    ap.add_argument("--knn_from", nargs="+", default=["v2", "demo"], choices=["v2", "demo"], help="--knn에 쓸 시연: v2(10/30), demo(11/6). 날짜별 차이 확인용")
    ap.add_argument("--approach", nargs="?", const="all", default="auto", choices=["auto", "all", "off"],
                    help="coarse-to-fine: YOLO 위치로 접근 자세(configs/robot/approach_fit_lead<N>.json, approach_map.py)까지 먼저 옮긴 뒤 ACT가 이어서 집음. "
                         "생략(auto) = CLASS_APPROACH 물체(종이·지우개)만, --approach = 전부 (기록 run_log_approach.csv), --approach off = 안 씀")
    ap.add_argument("--approach_lead", type=int, default=45, choices=[30, 45, 60, 90], help="--approach에서 접근 자세 = 시연에서 쥐기 시작 몇 프레임 전 자세 (30Hz). 클수록 물체에서 멀리 멈춤. 90은 시연마다 높이 차이가 커서(지우개 lift 오차 약 30도) 시험용 (11/27 지우개가 너무 낮게 접근해 열어 둠)")
    ap.add_argument("--pan_hold", type=float, default=None, help="접근 모드에서 접근 뒤 ACT의 좌우 회전(shoulder_pan)을 접근 자세 ± 이 도 안으로 묶음. 생략하면 CLASS_APPROACH (종이 3)")
    ap.add_argument("--lift_hold", type=float, default=None, help="접근 모드에서 접근 뒤 shoulder_lift가 접근 자세 + 이 도보다 앞으로 못 뻗게. 생략하면 CLASS_APPROACH (기본 물체 없음, 11/20 테이프에 +20 시도)")
    ap.add_argument("--part_ver", default=PART_VER, help="부품(stepS·M·L) 공용 정책 버전: k5/k10/k15 = 길이별 시연 5/10/15개로 학습")
    ap.add_argument("--part_step", default=PART_STEP, help="부품 정책 스텝 (010000, 020000)")
    ap.add_argument("--use_policy", choices=list(PLAN), help="교차 시험: 탐지된 물체와 상관없이 이 물체의 정책으로 집음 (새 물체·다른 물체 일반화 확인). 기록은 run_log_cross.csv")
    ap.add_argument("--obj", help="--use_policy와 함께: 실제로 놓은 물체 이름 (기록의 class 칸). 예: tape2, screw")
    ap.add_argument("--head_shift", type=float, nargs=2, metavar=("DX", "DY"), help="head 화면을 옮겨 학습 때 구도에 맞춤 (check_head의 dx, dy 부호 반대로). 기록은 run_log_shift_<dx>_<dy>.csv")
    args = ap.parse_args()
    if args.blend is not None:
        global BLEND_STEPS
        BLEND_STEPS = args.blend
    if args.auto and not args.rl:
        raise SystemExit("--auto는 --rl train|eval과 같이 써야 함 (자동 판정은 강화학습 모드에서만)")
    if args.reset and not args.rl:
        raise SystemExit("--reset은 --rl train|eval과 같이 써야 함")
    place_fits = load_approach_fits(PLACE_LEAD) if args.reset else {}
    fits0 = load_approach_fits(0) if args.rl else {}  # 쥐는 순간 자세 식 (자동 보정)
    PART_VER, PART_STEP = args.part_ver, args.part_step
    if args.head_shift:
        HEAD_SHIFT = args.head_shift
        LOG = LOG.with_name(f"run_log_shift_{args.head_shift[0]:g}_{args.head_shift[1]:g}.csv")  # 기준 측정과 섞이지 않게
    if args.rl:
        LOG = LOG.with_name("run_log_rl.csv")  # 강화학습 시도는 측정 기록과 섞지 않음 (자세한 건 outputs/rl/<물체>_episodes.csv)
    if args.collect:
        LOG = COLLECT_LOG
    if args.knn:
        if args.collect:
            raise SystemExit("--knn과 --collect는 함께 못 씀")
        LOG = LOG.with_name("run_log_knn.csv")
    if args.use_policy:
        LOG = LOG.with_name("run_log_cross.csv")  # 측정 기록과 섞이지 않게
    approach = {}
    if args.approach != "off":  # auto(기본)도 종이·지우개에 씀
        approach = load_approach_fits(args.approach_lead)
    if args.approach == "all":
        LOG = LOG.with_name("run_log_approach.csv")
    if args.stats:
        print(f"{LOG}: {fmt(file_rates())}")
        if LOG.exists():
            with LOG.open(encoding="utf-8-sig") as f:
                fails = Counter((tag(r), r.get("reason") or "?") for r in csv.DictReader(f) if r["success"] == "n")
            for (c, why), n in sorted(fails.items()):
                print(f"  실패 {c} - {why}: {n}")
            with LOG.open(encoding="utf-8-sig") as f:
                by_zone = rates((f"{tag(r)} {zone(r)}", r["success"]) for r in csv.DictReader(f))
            print("위치별:\n  " + fmt(by_zone).replace(", ", "\n  "))
        return

    policies = {}
    chosen = [args.use_policy] if args.use_policy else choose_classes(args.only)
    logging.disable(logging.WARNING)  # 체크포인트마다 "cuda 없음 → cpu" 경고 2줄씩 (무해)
    print(f"정책 불러오는 중: {', '.join(chosen)}")
    for name in chosen:
        print(f"  {name}: {ckpt_path(name, args.step, args.ver)} / 실행 {opts_label(*run_opts(args, name))}")
        path = ckpt_path(name, args.step, args.ver)
        if args.knn:
            policies[name] = load_knn(name, args.knn_from)
        elif Path(path).exists():
            same = next((policies[o] for o in policies if ckpt_path(o, args.step, args.ver) == path), None)  # 부품 3종은 같은 정책
            policies[name] = same or load_policy(path, args.device, run_opts(args, name)[0][0])
        else:
            print(f"[건너뜀] {name}: 체크포인트 없음 ({path})")
    logging.disable(logging.NOTSET)
    if not policies:
        raise SystemExit("실행할 정책이 없음. lerobot-train 결과를 outputs/train/ 아래에 두기")

    cfg = yaml.safe_load(CFG.read_text(encoding="utf-8"))
    robot = make_robot_from_config(draccus.decode(RobotConfig, cfg["robot"]))
    features = {**hw_to_dataset_features(robot.observation_features, OBS_STR),
                **hw_to_dataset_features(robot.action_features, ACTION)}
    bg_fill = bg_fillers()
    model = YOLO(args.yolo)
    LOG.parent.mkdir(exist_ok=True)
    rotate_old_log()
    new_log = not LOG.exists()
    teleop, collector = None, None
    if args.collect:
        from lerobot.teleoperators import TeleoperatorConfig, make_teleoperator_from_config, so_leader  # noqa: F401
        teleop = make_teleoperator_from_config(draccus.decode(TeleoperatorConfig, cfg["teleop"]))
    if args.collect or args.rl:  # 강화학습 중 성공 시도도 B(다시 학습)용으로 저장
        collector = Collector(features, robot.name, cfg["dataset"]["single_task"])
    rl = {}  # 물체 → BanditPolicy (강화학습 A)

    connect_robot(robot)
    if teleop:
        teleop.connect()
    try:
        move_to(robot, POSES["home"], 3.0)
        with LOG.open("a", newline="", encoding="utf-8-sig") as f:
            log = csv.writer(f)
            if new_log:
                log.writerow(LOG_COLS)
            session = []  # 이번 실행 기록 (class, y/n)
            auto_miss = 0  # --auto: 물체가 안 보인 횟수
            while True:
                found = detect_all(model, robot.get_observation()["head"], set(model.names.values()) if args.use_policy else policies)
                det = min(found, key=lambda d: pick_key(d, [])) if found else None  # 사무용품은 신뢰도 순, 부품은 투입 구역 가운데에서 가까운 것부터
                if det is None and args.use_policy:  # 새 물체는 YOLO가 모를 수 있음 → 위치 없이 정책만 실행
                    if input("탐지된 물체 없음. 물체를 놓고 Enter = 그래도 정책 실행 (위치 기록 없음), q = 종료: ").strip().lower() == "q":
                        break
                    det = ("none", 0.0, (0, 0, 0, 0))
                if det is None and args.auto and auto_miss < 3:  # 자동 모드: 물체가 굴러가 잠깐 안 보일 수 있음 → 2초씩 3번 더 봄
                    auto_miss += 1
                    print(f"탐지된 물체 없음 → 2초 뒤 다시 봄 ({auto_miss}/3). 물체를 작업대에 놓아 주세요")
                    time.sleep(2)
                    continue
                auto_miss = 0
                if det is None:
                    cv2.imwrite("outputs/last_head.jpg", cv2.cvtColor(robot.get_observation()["head"], cv2.COLOR_RGB2BGR))
                    print("탐지된 물체 없음. head 화면: outputs/last_head.jpg (책상이 안 보이면 카메라 번호 확인)")
                    if args.auto or input("물체를 놓고 Enter = 다시 보기, q = 종료: ").strip().lower() == "q":
                        break  # 11/27: 로봇 바로 앞 칸은 팔에 가려 신뢰도가 0.3 근처라 한 장 놓치면 측정이 끝나 버렸음
                    continue
                name, conf, box = det
                seen = name  # YOLO가 본 종류 (교차 시험이면 정책과 다를 수 있음)
                if args.use_policy:
                    name = args.use_policy
                    print(f"[교차] 놓은 물체 {args.obj or '?'}, YOLO {seen} ({conf:.2f}) → {name} 정책으로 집기")
                step = step_label(name, args.step, args.ver)
                pan = PAN_OFFSET.get(name, 0.0) + (0.0 if args.no_pan_fit else args.pan_scale * pan_fix(name, step, box))
                if args.pan_offset is not None:
                    pan = args.pan_offset
                reach = reach_px(name, step, box) if args.reach_px is None else args.reach_px
                if args.knn:  # 재생에는 보정을 안 더함 (기록에 보정값이 남지 않게)
                    pan, reach = 0.0, 0.0
                print(f"\n{name} ({conf:.2f}, x={(box[0] + box[2]) // 2}, y={(box[1] + box[3]) // 2}) → act_pick_{name} {step} 실행, "
                      f"pan 보정 {pan:+.1f}도, 거리 보정 {reach:+.0f}px. 스페이스=지금 놓기, q=이번 시도 중단")
                rl_a = None
                if args.rl and any(box):  # 강화학습 A: 위치 x에 따른 보정값 (학습이면 뽑기, 평가면 평균)
                    from rl_bandit import BanditPolicy
                    rl_pol = rl.setdefault(name, BanditPolicy(name))
                    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
                    rl_a, rl_mu = rl_pol.sample(cx, cy) if args.rl == "train" else (rl_pol.mean(cx, cy), rl_pol.mean(cx, cy))
                    reach += rl_a[1]
                    if not approach_opts(args, name)[0]:  # 접근 모드면 Δpan은 접근 자세에 더함 (좌우 묶기 중심도 같이 이동)
                        pan += rl_a[0]
                    print(f"[RL {args.rl}] Δpan {rl_a[0]:+.1f}도, Δreach {rl_a[1]:+.0f}px (평균 {rl_mu[0]:+.1f}, {rl_mu[1]:+.0f})")
                pre, ap_pose = prepare_pick(robot, name, box, args, approach, pan_shift=rl_a[0] if rl_a is not None else 0.0)
                t0 = time.perf_counter()
                GRASP_POSE.clear()
                CLOSE_POSE.clear()
                rec = [] if args.collect or args.rl else None
                meta = run_meta(args, name)
                if args.knn:
                    (dx, dy, repo, ep, actions), dist = nearest_demo(policies[name], box)
                    step, meta[0] = "knn", f"{repo}#{ep} d={dist:.0f}px"
                    print(f"가장 가까운 시연: {meta[0]}")
                    k, hold = run_replay(robot, actions, features[ACTION]["names"], args.fps)
                else:
                    k, hold = run_policy(robot, *policies[name], features, min(args.seconds, RL_SECONDS) if args.rl else args.seconds, args.fps, args.smooth, pan,
                                         extra=reach_fix(name, reach), rec=rec, idle_skip=not args.no_idle_skip, soft=args.soft_start,
                                         mask=[b for _, _, b in found if b != box] if args.mask_others else None, mask_keep=box,
                                         one_try=bool(args.rl), **pick_kwargs(args, name, pre, ap_pose, bg_fill))
                if args.collect and k in INTERVENE:
                    frames, grip = takeover(robot, teleop, features)
                    keep = bool(frames) and input("쥐고 들어 올렸나요? 저장하고 수거함으로 y / 버리기 n: ").strip().lower() == "y"
                    if keep:
                        collector.save("dagger", name, frames)
                    release_and_home(robot, PLAN[name])  # 수집 중엔 수거함까지 안 감: 그 자리에서 놓고 home
                    log.writerow([datetime.now().isoformat(timespec="seconds"), name, f"{conf:.2f}", f"{time.perf_counter() - t0:.1f}", "n",
                                  "교정 저장" if keep else "교정 버림", step, "off", f"{pan:.2f}", f"{reach:.1f}",
                                  (box[0] + box[2]) // 2, (box[1] + box[3]) // 2, *run_meta(args, name)])
                    f.flush()
                    if input("다음 물체를 놓고 Enter (q=종료): ").strip().lower() == "q":
                        break
                    continue
                new = not JOINT_LOG.exists()
                with JOINT_LOG.open("a", encoding="utf-8") as jf:  # 쥔 순간 관절 (쥠 감지 못 하면 빈칸) — 거리 보정 맞출 때 참고
                    jf.write(("time,class,step,x,y,pan_fix,reach_px,pan,lift,elbow,wflex,held\n" if new else "") +
                             f"{datetime.now():%H:%M:%S},{name},{step},{(box[0] + box[2]) // 2},{(box[1] + box[3]) // 2},"
                             f"{pan:.2f},{reach:.0f}," + ",".join(f"{GRASP_POSE[m]:.1f}" if m in GRASP_POSE else ""
                             for m in ("shoulder_pan.pos", "shoulder_lift.pos", "elbow_flex.pos", "wrist_flex.pos")) +
                             f",{hold is not None}\n")
                if name in DEMO_PAN:  # 실제 pan 오차 재기: 정책이 끝난 자세(쥐고 들어 올린 직후) vs 시연에서 이 위치 물체를 쥔 pan
                    a, b, c = DEMO_PAN[name]
                    cx, by, end = (box[0] + box[2]) / 2, box[3], robot.get_observation()["shoulder_pan.pos"]
                    want = a * cx + b * by + c
                    print(f"[pan] 끝 {end:.1f}도, 시연 기준 {want:.1f}도 → 차이 {end - want:+.1f}도 (보정 {pan:+.1f} 포함)")
                    new = not PAN_LOG.exists()
                    with PAN_LOG.open("a", encoding="utf-8") as pf:
                        pf.write(("time,class,step,x,y,pan_fix,end_pan,demo_pan,held\n" if new else "") +
                                 f"{datetime.now():%H:%M:%S},{name},{step},{cx:.0f},{by},{pan:.2f},{end:.2f},{want:.2f},{hold is not None}\n")
                lift_deg = LIFT_EXTRA.get(name) or (RL_LIFT_DEG if args.rl else 0)  # 강화학습: 판정용으로 모든 물체를 확실히 들어 올림
                if hold is not None and lift_deg:  # 고정 동작으로 확실히 들어 올림 (들 때 값이 줄어드는 방향)
                    now = {k: v for k, v in robot.get_observation().items() if k.endswith(".pos")}
                    move_to(robot, {**now, "shoulder_lift.pos": now["shoulder_lift.pos"] - lift_deg, "gripper.pos": hold}, 1.0, ease=True)
                lifted = None  # 강화학습 판정: 들어 올린 상태에서 ① 그리퍼가 아직 쥐고 있고 ② 물체가 원래 책상 자리에 없어야 성공
                if args.rl and hold is not None:  # 11/20: 빈 그리퍼를 반쯤 닫고 멈추거나, 걸리기만 하거나, 밀기만 해도 그리퍼 값·원래 자리로는 속음
                    # 따라 올라오나 보기: 지금 화면 → 10도 더 들기 → 다시 화면. 쥐었으면 테이프가 그리퍼와 같이 위로(y 감소), 책상에 있으면 그대로
                    def find(img):
                        d = detect_all(model, img, {name})
                        return min(d, key=lambda t: -t[1])[2] if d else None
                    obs1 = robot.get_observation(); b1 = find(obs1["head"])
                    now = {k: v for k, v in obs1.items() if k.endswith(".pos")}
                    move_to(robot, {**now, "shoulder_lift.pos": now["shoulder_lift.pos"] - FOLLOW_DEG, "gripper.pos": hold}, 0.6, ease=True)  # 그리퍼는 쥔 명령값 유지
                    time.sleep(0.2)
                    obs2 = robot.get_observation(); b2 = find(obs2["head"])
                    still_held = obs2["gripper.pos"] > EMPTY_GRIP_BY.get(name, EMPTY_GRIP)
                    if b1 is not None and b2 is not None:
                        dy = (b1[1] + b1[3]) / 2 - (b2[1] + b2[3]) / 2   # 위로 움직인 px (+ = 따라 올라옴)
                        moved = dy > FOLLOW_PX
                        seen = f"테이프 위로 {dy:+.0f}px"
                    else:  # 그리퍼에 가려 안 보임 = 대개 쥐고 있음. 들기 전엔 보였는데 들고 나서 사라져도 같음
                        moved = b2 is None
                        seen = "들고 나서 안 보임" if b2 is None else "들기 전엔 안 보임"
                    lifted = still_held and moved
                    why = "" if lifted else ("들다가 놓침" if not still_held else f"{name}이(가) 따라 올라오지 않음 (책상에 있음: 걸리거나 밀기만 함)")
                    print(f"들어 올림 확인: 그리퍼 {obs2['gripper.pos']:.1f}, {seen} → {'성공' if lifted else '실패: ' + why}")
                    chk = Path("outputs/rl/checks"); chk.mkdir(parents=True, exist_ok=True)  # 판정 확인용 화면 (왼쪽 = 들기 전, 오른쪽 = 10도 더 든 뒤)
                    cv2.imwrite(str(chk / f"{datetime.now():%m%d_%H%M%S}_{name}_{'ok' if lifted else 'fail'}.jpg"),
                                cv2.cvtColor(np.hstack([obs1["head"], obs2["head"]]), cv2.COLOR_RGB2BGR))
                if args.reset and lifted:  # 자동 리셋: 다른 칸으로 옮겨 놓고 (아래 release_and_home이 놓고 home)
                    xy = pick_reset_cell(box)
                    print(f"[리셋] {name}을(를) 화면 ({xy[0]:.0f}, {xy[1]:.0f}) 칸으로 옮겨 놓음")
                    place_at(robot, place_fits, name, xy, hold)
                    release_and_home(robot, PLAN[name])
                elif hold is not None and args.bin and not args.collect:
                    carry_and_drop(robot, PLAN[name], hold)
                else:  # 못 쥠 / 스페이스 / q / 시간 초과 / 수집 중 / 측정(--bin 없음) → 그 자리에서 그리퍼 열고 home
                    release_and_home(robot, PLAN[name])
                if args.rl:  # 자동 판정: 쥠 감지 + 들어 올렸을 때 원래 자리에 물체가 없음 = 성공. Enter = 그대로, y/n = 고치기
                    auto = "y" if hold is not None and lifted is not False else "n"
                    off_grasp, grasp_err = "", ""
                    if auto == "y":  # 시연처럼 잡았나: 닫기 시작한 순간 자세 vs 시연에서 같은 위치를 쥐던 자세
                        err = auto_fix(name, ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), dict(CLOSE_POSE), [0, 0], fits0)[2]
                        if err is not None:
                            grasp_err = f"쥔 위치 pan {err[0]:+.1f}도 뻗기 {err[1]:+.0f}px"  # 시연 쥐는 자세와의 차이 (기록)
                            print(f"[쥔 위치] 시연 자세와 차이: pan {err[0]:+.1f}도, 뻗기 {err[1]:+.0f}px")
                            if GRASP_CHECK and (abs(err[0]) > GRASP_TOL[0] or abs(err[1]) > GRASP_TOL[1]):
                                off_grasp = f"다른 곳 잡음(pan {err[0]:+.1f}도, 뻗기 {err[1]:+.0f}px)"
                                auto = "n"
                                print(f"들리긴 했지만 시연과 다른 곳을 잡음 → 실패로 처리: {off_grasp}")
                    if args.auto:  # 완전 자동: 묻지 않음. 시도 사이에 q를 누르면 끝냄
                        ok = auto
                        print(f"자동 판정: {'성공' if ok == 'y' else '실패'} ({len(session) + 1}번째 시도)")
                    else:
                        ok = input(f"자동 판정: {'성공' if auto == 'y' else '실패'} (Enter=맞음, y/n=고치기, q=종료): ").strip().lower() or auto
                else:
                    ok = input("성공? (y/n, q=종료): ").strip().lower()
                if ok in ("y", "n"):
                    reason = ""
                    if args.rl and ok == "n" and off_grasp:
                        reason = off_grasp
                    elif args.rl and ok == "y" and grasp_err:
                        reason = grasp_err  # 성공도 쥔 위치를 남김 → 경계(GRASP_TOL) 맞출 때 씀
                    elif ok == "n" and not args.auto:
                        r = input(f"실패 이유 번호 또는 직접 입력 ({REASONS_HELP}) [빗나감 = 그리퍼가 물체보다 로봇 기준 어느 쪽]" +
                                  (" (Enter=건너뜀)" if args.rl else "") + ": ").strip()
                        reason = "+".join(REASONS.get(p.strip(), p.strip()) for p in r.split(","))  # "2, 9"처럼 여러 개 가능
                    fix = "off" if abs(pan) < 1e-6 and abs(reach) < 1e-6 else "on"  # 실제로 더한 보정 기준
                    row = [datetime.now().isoformat(timespec="seconds"), f"{args.obj or '?'}(YOLO:{seen})" if args.use_policy else name, f"{conf:.2f}", f"{time.perf_counter() - t0:.1f}",
                           ok, reason, step, fix, f"{pan:.2f}", f"{reach:.1f}", (box[0] + box[2]) // 2, (box[1] + box[3]) // 2,
                           *meta]
                    log.writerow(row)
                    f.flush()
                    session.append((tag({"class": name, "step": step, "fix": fix, "fps": args.fps, "n_action_steps": opts_label(*run_opts(args, name))}), ok))
                    if rl_a is not None:  # 보상 기록 (+ 학습이면 바로 갱신)
                        if ok == "n":  # 자동 보정: 닫기 시작한 순간 자세 vs 시연에서 같은 위치를 쥐던 자세 → 고칠 방향과 크기
                            target, why, _ = auto_fix(name, (cx, cy), dict(CLOSE_POSE), rl_a, fits0)
                            print(f"[자동 보정] {why}" + (f" → 목표 Δpan {target[0]:+.1f}, Δreach {target[1]:+.0f}" if target is not None else ""))
                            if target is not None:
                                reason = (reason + " " if reason else "") + f"자동보정 dp={target[0]:.2f} dr={target[1]:.1f}"
                        rl_pol.record(cx, cy, rl_a, rl_mu, args.rl, ok == "y", reason)
                        print(rl_pol.summary())
                    if (args.collect or args.rl) and ok == "y":
                        if hold is None:
                            print("쥠 감지가 안 되어 저장 안 함 (시도가 언제 끝났는지 알 수 없음)")
                        elif args.auto or input("깔끔한 성공인가요? 저장 Enter / 안 함 n: ").strip().lower() != "n":
                            collector.save("success" if args.collect else "rl", name, rec)  # RL 성공은 pick_<물체>_rl (B 재학습용)
                    print(f"이번 실행 성공률: {fmt(rates(session))}")  # 파일 전체는 --stats로 (11/20: 기록이 많아 줄이 너무 길어짐)
                    if args.calib:
                        calib_input(name, step, box)
                if ok == "q":  # 정책 중 q는 이번 시도만 끊음 (위에서 이미 home)
                    break
                if args.auto:  # 시도 사이: q = 끝, 정해진 횟수면 끝
                    if (msvcrt.kbhit() and msvcrt.getwch() in ("q", "Q", "ㅂ")) or (args.episodes and len(session) >= args.episodes):
                        print(f"자동 실행 끝: {len(session)}번 시도")
                        break
                    time.sleep(1.0)  # 물체가 멈출 시간
    finally:
        if collector:
            collector.close()
        if teleop:
            teleop.disconnect()
        robot.disconnect()
    print(f"\n최종 성공률  파일 전체({LOG}): {fmt(file_rates())}")


if __name__ == "__main__":
    main()
