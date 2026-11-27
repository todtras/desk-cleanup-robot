"""카메라 번호 확인: 0~4번을 run_auto와 같은 방식(DSHOW + MJPG 640x480)으로 하나씩 열어 보고, 읽히면 outputs/cam_<번호>.jpg 저장.
--lerobot: record_pick.yaml의 head·wrist를 run_auto와 똑같이 lerobot으로 동시에 열어 outputs/lr_<이름>.jpg 저장 (색이 뒤바뀌는지 확인, 11/27)
사용 (dev 폴더에서, 카메라 쓰는 프로그램 모두 끈 뒤): python scripts/probe_cams.py [--lerobot]
"""
import os
import sys
from pathlib import Path

import cv2

os.chdir(Path(__file__).resolve().parent.parent)


def fourcc_of(cap):
    return int(cap.get(cv2.CAP_PROP_FOURCC)).to_bytes(4, "little").decode(errors="replace")


if "--lerobot" in sys.argv:
    import draccus
    import yaml
    from lerobot.cameras import CameraConfig, make_cameras_from_configs
    from lerobot.cameras.opencv import OpenCVCameraConfig  # noqa: F401 (opencv 종류 등록)

    cfgs = yaml.safe_load(Path("configs/robot/record_pick.yaml").read_text(encoding="utf-8"))["robot"]["cameras"]
    cams = make_cameras_from_configs({k: draccus.decode(CameraConfig, v) for k, v in cfgs.items()})
    for name, cam in cams.items():
        cam.connect()
        rgb = cam.read()
        cv2.imwrite(f"outputs/lr_{name}.jpg", cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR))
        print(f"{name}({cfgs[name]['index_or_path']}): 형식 {fourcc_of(cam.videocapture)} → outputs/lr_{name}.jpg")
    for cam in cams.values():
        cam.disconnect()
    sys.exit()

for i in range(5):
    cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
    if not cap.isOpened():
        print(f"{i}: 안 열림")
        continue
    cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    frames = [f for ok, f in (cap.read() for _ in range(10)) if ok]
    fcc = fourcc_of(cap)
    cap.release()
    if frames:
        cv2.imwrite(f"outputs/cam_{i}.jpg", frames[-1])
    print(f"{i}: 열림, 읽기 {len(frames)}/10, 형식 {fcc}" + (f" → outputs/cam_{i}.jpg" if frames else ""))
