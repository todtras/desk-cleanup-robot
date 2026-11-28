"""품목 추가 도구 (모방학습 도우미): 카메라 확인 → 시연 녹화(칸 지도) → 서버 학습 → 9칸 평가를 한 화면에서.
기존 스크립트(record.py --coverage, check_head, train_item.sh, run_auto.py)를 버튼으로 부르는 얇은 서버. 로봇·카메라를 쓰는 단계는
새 콘솔 창에서 돌아가므로 웹 대시보드(app/server.py)와 동시에 켜지 말 것.
실행 (dev 폴더에서): python -m uvicorn app.teach:app --port 8020   → http://localhost:8020
"""
import base64
import csv
import re
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

import cv2
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

DEV = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(DEV / "scripts"))
import check_head  # noqa: E402  (구도 비교 status, 측정 9칸 MARKS. import 시 작업 폴더를 dev로 바꿈)

CFG = DEV / "configs/robot/record_pick.yaml"
PY = sys.executable
SETTINGS = DEV / "configs/teach_settings.json"  # 사용자 환경 (학습 서버, 서버의 lerobot 환경, 구도 기준 화면). 화면의 '준비'에서 바꿈
DEFAULTS = {"server": "gpu", "env": "~/lerobot-env", "ref": str(check_head.REF)}


def settings():
    import json
    return {**DEFAULTS, **(json.loads(SETTINGS.read_text(encoding="utf-8")) if SETTINGS.exists() else {})}


def save_settings(**kw):
    import json
    SETTINGS.write_text(json.dumps({**settings(), **kw}, ensure_ascii=False, indent=1), encoding="utf-8")
CONSOLE = subprocess.CREATE_NEW_CONSOLE  # 녹화·평가는 키 입력(→ ← Esc, y/n)이 필요해 새 콘솔에서

app = FastAPI(title="품목 추가 도구")
# 웹 대시보드(팀원 화면)의 디자인 파일을 그대로 읽어 씀 (/ui/style.css). 팀원 파일은 고치지 않음
from fastapi.staticfiles import StaticFiles  # noqa: E402
app.mount("/ui", StaticFiles(directory=DEV / "app/static"), name="ui")
procs = {}  # "record" / "eval" → Popen
job = {"state": "idle", "log": [], "name": None, "progress": ""}  # 학습 작업 (한 번에 하나)


def port_of(role):
    """record_pick.yaml의 로봇(팔로워)·텔레옵(리더) 포트"""
    block = CFG.read_text(encoding="utf-8").split("teleop:")
    return re.search(r"port: (\S+)", block[1 if role == "leader" else 0]).group(1)


def cam_index(role):
    return int(re.search(rf"{role}: \{{type: opencv, index_or_path: (\d+)", CFG.read_text(encoding="utf-8")).group(1))


def objects():
    from ultralytics import YOLO
    return sorted(set(YOLO(str(DEV / "models/best.pt")).names.values()))


@app.get("/")
def index():
    return FileResponse(DEV / "app/teach_static/index.html")


@app.get("/api/info")
def info():
    ds = sorted(p.name for p in (DEV / "outputs/datasets").iterdir() if (p / "meta/info.json").exists())
    pol = sorted(f"{p.parent.parent.parent.name}/checkpoints/{p.parent.name}" for p in (DEV / "outputs/train").glob("*/checkpoints/*/pretrained_model"))
    from serial.tools import list_ports
    return {"objects": objects(), "datasets": ds, "policies": pol, "head": cam_index("head"), "wrist": cam_index("wrist"),
            "today": datetime.now().strftime("%m%d"), "ports": [p.device for p in list_ports.comports()],
            "follower": port_of("follower"), "leader": port_of("leader"), "settings": settings()}


class Ports(BaseModel):
    follower: str
    leader: str


@app.put("/api/ports")
def set_ports(p: Ports):
    """로봇 포트 저장. 새 컴퓨터는 USB를 꽂는 순서에 따라 COM 번호가 다름"""
    robot, teleop = CFG.read_text(encoding="utf-8").split("teleop:")
    robot = re.sub(r"port: \S+", f"port: {p.follower}", robot, count=1)
    teleop = re.sub(r"port: \S+", f"port: {p.leader}", teleop, count=1)
    CFG.write_text(robot + "teleop:" + teleop, encoding="utf-8")
    return p


@app.post("/api/ref")
def save_ref():
    """지금 head 화면을 구도 기준으로 저장 (새 환경: 카메라를 고정한 뒤 책상을 비우고 한 번). 이후 '구도 어긋남'은 이 화면과 비교"""
    if any(p.poll() is None for p in procs.values()):
        raise HTTPException(409, "녹화나 평가가 카메라를 쓰는 중이에요")
    frame = None
    for _ in range(2):  # 첫 열기는 USB 절전에서 깨느라 실패할 수 있음
        cap = cv2.VideoCapture(cam_index("head"), cv2.CAP_DSHOW)
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
        frames = [f for ok, f in (cap.read() for _ in range(15)) if ok]
        cap.release()
        if frames:
            frame = frames[-1]
            break
    if frame is None:
        raise HTTPException(500, "head 카메라를 열지 못했어요")
    out = "configs/robot/head_ref_user.png"
    cv2.imwrite(str(DEV / out), frame)
    save_settings(ref=out)
    return {"ref": out}


class Server(BaseModel):
    server: str
    env: str


@app.put("/api/server")
def set_server(sv: Server):
    save_settings(server=sv.server.strip(), env=sv.env.strip())
    return settings()


@app.post("/api/server/check")
def check_server():
    """학습 서버 확인: ssh 접속, lerobot 설치, GPU"""
    st = settings()
    try:
        out = subprocess.run(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", st["server"],
                              f"test -x {st['env']}/bin/lerobot-train && echo LEROBOT_OK; nvidia-smi --query-gpu=name --format=csv,noheader 2>/dev/null || echo NO_GPU"],
                             capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return {"ok": False, "msg": "서버가 응답하지 않아요 (주소와 네트워크를 확인하세요)"}
    if out.returncode == 255:
        return {"ok": False, "msg": "ssh 접속 실패: " + ((out.stderr.strip().splitlines() or [""])[-1])[:160]}
    lines = out.stdout.strip().splitlines()
    if "LEROBOT_OK" not in lines:
        return {"ok": False, "msg": f"서버에 lerobot이 없어요: {st['env']}/bin/lerobot-train"}
    gpu = [l for l in lines if l != "LEROBOT_OK"]
    if gpu == ["NO_GPU"]:
        return {"ok": False, "msg": "GPU를 찾지 못했어요 (학습이 매우 느림)"}
    return {"ok": True, "msg": "준비됨 · GPU " + gpu[0]}


@app.get("/api/cams")
def cams():
    """0~3번 카메라를 차례로 열어 화면과 head 구도 어긋남을 돌려줌. 첫 열기는 USB 절전에서 깨느라 실패할 수 있어 한 번 더 시도"""
    if any(p.poll() is None for p in procs.values()):
        raise HTTPException(409, "녹화나 평가가 카메라를 쓰는 중이에요")
    ref, out = cv2.imread(str(DEV / settings()["ref"])), []
    for i in range(4):
        frame = None
        for _ in range(2):
            cap = cv2.VideoCapture(i, cv2.CAP_DSHOW)
            if cap.isOpened():
                cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
                cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
                frames = [f for ok, f in (cap.read() for _ in range(8)) if ok]
                frame = frames[-1] if frames else None
            cap.release()
            if frame is not None:
                break
        if frame is None:
            out.append({"index": i, "ok": False})
            continue
        align = check_head.status(ref, frame)[0] if ref is not None and frame.shape == ref.shape else ""
        jpg = cv2.imencode(".jpg", cv2.resize(frame, (320, 240)))[1].tobytes()
        out.append({"index": i, "ok": True, "align": align, "jpg": base64.b64encode(jpg).decode()})
    return out


class Cams(BaseModel):
    head: int
    wrist: int


@app.put("/api/cams")
def set_cams(c: Cams):
    t = CFG.read_text(encoding="utf-8")
    for role, i in (("head", c.head), ("wrist", c.wrist)):
        t = re.sub(rf"({role}: \{{type: opencv, index_or_path: )\d+", rf"\g<1>{i}", t)
    CFG.write_text(t, encoding="utf-8")
    return {"head": c.head, "wrist": c.wrist}


class Record(BaseModel):
    cls: str
    name: str
    episodes: int = 10
    seconds: int = 15


@app.post("/api/record")
def record(r: Record):
    if not re.fullmatch(r"pick_[A-Za-z]+_[A-Za-z0-9]+", r.name):
        raise HTTPException(400, "이름은 pick_<물체>_<태그> (예: pick_pen_d1127)")
    if procs.get("record") and procs["record"].poll() is None:
        raise HTTPException(409, "이미 녹화 중이에요")
    resume = (DEV / "outputs/datasets" / r.name / "meta/info.json").exists()
    cmd = [PY, "scripts/record.py", f"--config_path={CFG.relative_to(DEV).as_posix()}", f"--dataset.repo_id=local/{r.name}",
           f"--dataset.single_task=pick up the {r.cls} and lift it", f"--dataset.num_episodes={r.episodes}",
           f"--dataset.episode_time_s={r.seconds}", "--coverage"] + (["--resume=true"] if resume else [])
    # 콘솔 창 대신 기록 파일로: 녹화가 바로 꺼져도 화면에서 이유를 볼 수 있게 (11/27 창이 닫혀 원인을 못 봄). 키 입력은 전역(pynput)이라 창이 없어도 됨
    log = (DEV / "outputs/teach_record.log").open("w", encoding="utf-8", errors="replace")
    procs["record"] = subprocess.Popen(cmd + ["--display_data=false"], cwd=DEV, stdout=log, stderr=subprocess.STDOUT,
                                       creationflags=subprocess.CREATE_NO_WINDOW, env={**__import__("os").environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"})
    return {"started": True, "resume": resume, "map": "http://localhost:8010"}


@app.get("/api/mapready")
def mapready():
    """녹화 쪽 지도 서버(demo_map, 127.0.0.1:8010)가 떴는지"""
    import socket
    with socket.socket() as so:
        so.settimeout(0.5)
        return {"ready": so.connect_ex(("127.0.0.1", 8010)) == 0}


class Key(BaseModel):
    key: str  # next / redo / stop


@app.post("/api/key")
def key(k: Key):
    """녹화 창의 → ← Esc를 대신 누름 (record.py가 전역 키 입력을 들음)"""
    from pynput.keyboard import Controller, Key as K
    kb, key_ = Controller(), {"next": K.right, "redo": K.left, "stop": K.esc}[k.key]
    kb.press(key_)
    kb.release(key_)
    return {"sent": k.key}


@app.get("/api/status")
def status():
    rl = DEV / "outputs/teach_record.log"
    lines = [l for l in rl.read_text(encoding="utf-8", errors="replace").splitlines() if l.strip() and "WARN" not in l][-8:] if rl.exists() else []
    return {"record": bool(procs.get("record") and procs["record"].poll() is None), "record_log": lines,
            "eval": bool(procs.get("eval") and procs["eval"].poll() is None),
            "train": {k: job[k] for k in ("state", "name", "progress")} | {"log": job["log"][-12:]}}


class Train(BaseModel):
    name: str
    base: str = ""       # 이어 학습할 정책 (서버 ~/train 기준 경로, 예: act_pick_pen_v4/checkpoints/100000). 비우면 새 정책을 처음부터
    steps: int = 20000
    merge: list[str] = []  # 함께 학습할 기존 데이터셋 (서버 ~/datasets에 있어야 함)


def run(cmd, timeout=120, quiet=False):
    if not quiet:
        job["log"].append("$ " + " ".join(cmd)[:160])
    # stdin=DEVNULL: 없으면 Windows ssh가 서버 쪽 명령이 끝나도 입력을 기다리며 멈춤 (11/27 시험에서 진행률이 안 바뀜)
    p = subprocess.run(cmd, cwd=DEV, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                       stdin=subprocess.DEVNULL)
    if p.returncode:
        raise RuntimeError((p.stderr or p.stdout)[-300:])
    return p.stdout


def train_job(t: Train):
    """업로드 → 서버 tmux에서 train_item.sh → 진행률 확인 → 체크포인트 받기"""
    session, step6 = f"item_{t.name}", f"{t.steps:06d}"
    st = settings()
    SERVER = st["server"]
    try:
        # 새 서버도 바로 쓰게: 학습에 필요한 스크립트 3개를 매번 올림 (서버엔 lerobot 환경만 있으면 됨)
        run(["ssh", SERVER, "mkdir -p ~/datasets ~/train"])
        run(["scp", "-q", "scripts/train_item.sh", "scripts/trim_idle.py", "scripts/merge_v4.py", f"{SERVER}:~/"])
        run(["scp", "-rq", f"outputs/datasets/{t.name}", f"{SERVER}:datasets/"], timeout=1800)
        job["log"].append("업로드 끝, 서버 학습 시작" + ("" if t.base else " (새 정책을 처음부터)"))
        args = " ".join([t.name, t.base or "-", str(t.steps)] + t.merge)
        run(["ssh", SERVER, f"sed -i 's/\\r$//' ~/train_item.sh; tmux new -d -s {session} 'LEROBOT_ENV={st['env']} bash ~/train_item.sh {args} 2>&1 | tee ~/{session}.log; sleep 600'"])
        while True:
            time.sleep(30)
            tail = run(["ssh", SERVER, f"tr '\\r' '\\n' < ~/{session}.log | grep -E '=====|Error|step:|[0-9]+/{t.steps} ' | tail -2"], quiet=True)
            job["progress"] = tail.strip()[-240:]
            if "학습 끝" in tail:
                break
            if "Error" in tail:
                raise RuntimeError(tail[-300:])
        dst = DEV / f"outputs/train/act_{t.name}t/checkpoints/{step6}"
        dst.mkdir(parents=True, exist_ok=True)
        run(["scp", "-rq", f"{SERVER}:train/act_{t.name}t/checkpoints/{step6}/pretrained_model", str(dst)], timeout=1800)
        tag = t.name.split("_", 2)[2]
        job["log"].append(f"받기 끝 → 평가: --ver {tag}t --step {step6}")
        job["state"] = "done"
    except Exception as e:  # noqa: BLE001  (화면에 그대로 보여 줌)
        job["log"].append(f"실패: {e}")
        job["state"] = "failed"


@app.post("/api/train")
def train(t: Train):
    if job["state"] == "running":
        raise HTTPException(409, "이미 학습 중이에요")
    if not (DEV / "outputs/datasets" / t.name / "meta/info.json").exists():
        raise HTTPException(400, f"데이터셋 없음: {t.name}")
    job.update(state="running", log=[], name=t.name, progress="")
    threading.Thread(target=train_job, args=(t,), daemon=True).start()
    return {"started": True}


class Eval(BaseModel):
    cls: str
    ver: str = "v4"
    step: str = "100000"


@app.post("/api/eval")
def evaluate(e: Eval):
    if procs.get("eval") and procs["eval"].poll() is None:
        raise HTTPException(409, "이미 평가 중이에요")
    procs["eval"] = subprocess.Popen([PY, "scripts/run_auto.py", "--only", e.cls, "--ver", e.ver, "--step", e.step],
                                     cwd=DEV, creationflags=CONSOLE)
    return {"started": True, "since": datetime.now().isoformat(timespec="seconds")}


ORDER = ["F-L", "F-C", "F-R", "M-L", "M-C", "M-R", "N-L", "N-C", "N-R"]  # 측정 순서: 먼 줄부터, 줄마다 로봇 왼쪽부터 (11/6·11/13·11/27 측정과 같음)


@app.get("/api/eval")
def eval_result(cls: str, since: str):
    """since 이후 시도를 순서대로 9칸(ORDER)에 채움. 위치(박스 중심)로 칸을 고르면 키 큰 물체(물병)는 중심이 위로 올라가
    먼 줄이 가운데 줄로 잡힘 (11/27) → 화면이 '다음 칸'을 안내하고 그 순서대로 놓는 방식으로"""
    rows = []
    for log in ("outputs/run_log.csv", "outputs/run_log_approach.csv"):
        p = DEV / log
        if p.exists():
            rows += [(r["time"], r["success"]) for r in csv.DictReader(p.open(encoding="utf-8-sig"))
                     if r["class"] == cls and r["time"] >= since and r["success"] in ("y", "n")]
    return {cell: ok for cell, (_, ok) in zip(ORDER, sorted(rows))}
