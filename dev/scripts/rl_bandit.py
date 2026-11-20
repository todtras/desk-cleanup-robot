"""실물 강화학습 A: 물체 위치별 보정값을 성공/실패 보상으로 학습 (에피소드 단위 잔차 정책, contextual bandit, 11/20)
ACT는 그대로 두고, 시도마다 물체 위치 x에 따라 ACT 출력에 더할 (Δpan 도, Δreach px)를 가우시안에서 뽑는다.
  평균 μ(x, y) = W · [1, (x-320)/100, (y-330)/100]   (보정값 2개 × 평면 3계수). y 추가: 11/20 종이 기준 측정에서 뒷줄(y 약 260)만 실패
  갱신: 보상 가중 회귀 (RWR) — 성공(보상 1)한 (위치, 보정값) + 실패 방향을 고친 값(가중 0.5)에 맞춰 W를 다시 맞춤. 시작점 W0 쪽 규제 λ
    실패 방향 (11/20 테이프 15번 연속 실패로 추가): 사람이 고른 실패 이유로 "이쪽이었으면" 값을 만듦
    덜 뻗음 → 더 뻗기(Δreach -10), 너무 뻗음 → +10, 빗나감-왼쪽(그리퍼가 물체 왼쪽) → 오른쪽 Δpan +2, 빗나감-오른쪽 → -2
    자동 보정 (11/20): run_auto가 실패 순간 관절값과 시연 자세를 비교해 목표 (Δpan, Δreach)를 이유 칸에 "자동보정 dp=.. dr=.."로 적으면 그 값을 씀 (사람 입력보다 우선)
  탐색 폭 σ: 성공하면 줄이고, 방향 없는 실패면 조금 넓힘 (성공 없이 줄어 갇히지 않게)
run_auto --rl train|eval 이 이 파일을 쓴다. 상태는 outputs/rl/<물체>.json, 시도 기록은 outputs/rl/<물체>_episodes.csv
ponytail: 직선 + RWR. 위치 말고 방향·크기도 넣거나 실패 이유를 보상에 넣으려면 feats와 reward만 늘리면 됨
"""
import csv
import json
import re
from datetime import datetime
from pathlib import Path

import numpy as np

RL_DIR = Path("outputs/rl")
SIGMA0 = np.array([1.0, 5.0])     # 처음 탐색 폭: pan 1도, reach 5px. 11/20 테이프: 성공 구간이 Δpan 약 +0.8~+1.6으로 좁아 2도면 대부분 밖으로 나감 (처음엔 2도, 8px)
SIGMA_MIN = np.array([0.4, 2.0])
SIGMA_DECAY = 0.98                 # 갱신마다 σ ×0.98 (60번이면 처음의 0.3). 가짜 환경 5번 평균: 0.95·최소 0.5/2는 60번 뒤 0.64, 이 값은 0.73 (보정 0일 때 0.35)
LIMIT = np.array([6.0, 25.0])      # 보정값 최대 (안전): pan ±6도, reach ±25px
RIDGE = 0.3                        # 시작점 쪽으로 당기는 세기. 가짜 환경(시작점이 반대, 25번): 1.0 → 0.79, 0.3 → 0.84
SIGMA_GROW, SIGMA_MAX = 1.03, SIGMA0 * 1.5   # 방향 없는 실패마다 σ ×1.03 (최대 처음의 1.5배)
CORRECT = {"덜 뻗음": (0.0, -10.0), "너무 뻗음": (0.0, 10.0), "빗나감-왼쪽": (2.0, 0.0), "빗나감-오른쪽": (-2.0, 0.0)}  # 실패 이유 → 고칠 방향
W_CORR = 0.5                       # 방향을 고친 실패 시도의 가중 (성공은 1)
AUTO_RE = re.compile(r"자동보정 dp=(-?[\d.]+) dr=(-?[\d.]+)")  # run_auto가 실패 이유 칸에 적는 자동 보정 목표
GAMMA = 0.95                       # 망각 계수 (11/20: 전체 기록을 같은 비중으로 맞추니 89번째쯤엔 한 시도가 1/89만 움직여 수렴이 멈춤)
COLS = ["time", "x", "y", "d_pan", "d_reach", "mu_pan", "mu_reach", "sigma_pan", "sigma_reach", "mode", "reward", "reason"]


def feats(x, y=330.0):
    return np.array([1.0, (x - 320.0) / 100.0, (y - 330.0) / 100.0])


class BanditPolicy:
    def __init__(self, name, root=RL_DIR):
        self.name, self.root = name, Path(root)
        self.file, self.log = self.root / f"{name}.json", self.root / f"{name}_episodes.csv"
        st = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        self.W = np.array(st.get("W", np.zeros((2, 3))), float)
        self.W0 = np.array(st.get("W0", self.W if not st.get("updates") else np.zeros((2, 3))), float)  # 시작점 (규제가 이쪽으로 당김). 처음 파일의 W
        self.sigma = np.array(st.get("sigma", SIGMA0), float)
        self.updates = st.get("updates", 0)
        self.note = st.get("note", "")

    def mean(self, x, y=330.0):
        return np.clip(self.W @ feats(x, y), -LIMIT, LIMIT)

    def sample(self, x, y=330.0, rng=np.random):
        """학습용: 평균 주변에서 뽑음. 반환 (보정값 [Δpan, Δreach], 평균)"""
        mu = self.mean(x, y)
        return np.clip(mu + self.sigma * rng.standard_normal(2), -LIMIT, LIMIT), mu

    def record(self, x, y, a, mu, mode, reward, reason=""):
        """시도 하나 기록 + 학습 모드면 바로 갱신"""
        self.root.mkdir(parents=True, exist_ok=True)
        new = not self.log.exists()
        with self.log.open("a", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f)
            if new:
                w.writerow(COLS)
            w.writerow([datetime.now().isoformat(timespec="seconds"), int(x), int(y), f"{a[0]:.2f}", f"{a[1]:.1f}",
                        f"{mu[0]:.2f}", f"{mu[1]:.1f}", f"{self.sigma[0]:.2f}", f"{self.sigma[1]:.1f}", mode, int(reward), reason])
        if mode == "train":
            self.update(reward, reason)

    def history(self):
        if not self.log.exists():
            return np.zeros((0, 2)), np.zeros((0, 2)), np.zeros(0)
        with self.log.open(encoding="utf-8-sig") as f:
            rows = [r for r in csv.DictReader(f) if r["mode"] == "train"]
        X = np.array([[float(r["x"]), float(r["y"])] for r in rows]).reshape(-1, 2)
        A = np.array([[float(r["d_pan"]), float(r["d_reach"])] for r in rows]).reshape(-1, 2)
        R = np.array([float(r["reward"]) for r in rows])
        self._reasons = [r.get("reason", "") for r in rows]
        return X, A, R

    def samples(self):
        """학습 표본과 축별 가중 (n, 2): 성공은 두 축 다 1, 방향 있는 실패는 고친 축만 W_CORR (다른 축은 모르니 0).
        11/20: 처음엔 두 축 다 넣어서 "덜 뻗음" 실패의 좌우 값(대부분 0)이 좌우 평균을 0에 붙잡음 → 축별로 나눔"""
        X, A, R = self.history()
        A, Wt = A.copy(), np.repeat(R[:, None], 2, 1)
        age = GAMMA ** np.arange(len(R))[::-1]   # 망각: 오래된 시도일수록 가중 ×0.95씩 (최근 약 20번이 주도)
        for i, (r, why) in enumerate(zip(R, self._reasons)):
            if r == 0:
                m = AUTO_RE.search(why or "")
                if m:  # 자동 보정 (run_auto.auto_fix): 관절값으로 잰 목표, 두 축 다 앎
                    A[i] = np.clip([float(m.group(1)), float(m.group(2))], -LIMIT, LIMIT)
                    Wt[i] = W_CORR
                    continue
                d = sum((np.array(v) for k, v in CORRECT.items() if k in (why or "")), np.zeros(2))
                A[i] = np.clip(A[i] + d, -LIMIT, LIMIT)
                Wt[i] = np.where(d != 0, W_CORR, 0.0)
        return X, A, Wt * age[:, None]

    def update(self, reward=1, reason=""):
        """RWR: 표본(성공 + 방향 고친 실패)에 가중 최소제곱 + 시작점 W0 쪽 규제로 W를 다시 맞춤
        min Σ w‖a - W f‖² + λ‖W - W0‖²  →  W = (Σ w a fᵀ + λ W0)(Σ w f fᵀ + λ I)⁻¹"""
        X, A, Wd = self.samples()
        if len(X):
            F = np.stack([feats(x, y) for x, y in X])                # (n, 3)
            for k in range(2):                                        # 축마다 따로 (그 축을 알려 준 표본만)
                Ft = F.T * Wd[:, k]
                self.W[k] = np.linalg.solve(Ft @ F + RIDGE * np.eye(3), Ft @ A[:, k] + RIDGE * self.W0[k])
        if reward:
            self.sigma = np.maximum(SIGMA_MIN, self.sigma * SIGMA_DECAY)
        elif not any(k in (reason or "") for k in CORRECT) and not AUTO_RE.search(reason or ""):
            self.sigma = np.minimum(SIGMA_MAX, self.sigma * SIGMA_GROW)
        self.updates += 1
        self.root.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps({"W": self.W.round(4).tolist(), "W0": self.W0.round(4).tolist(), "sigma": self.sigma.round(3).tolist(),
                                         "updates": self.updates, "note": self.note}, indent=1, ensure_ascii=False), encoding="utf-8")

    def summary(self):
        X, A, R = self.history()
        return (f"{self.name}: 학습 시도 {len(R)}번 성공 {int(R.sum())}번, σ {self.sigma.round(2).tolist()}, "
                f"보정(가운데 줄) x=220 {self.mean(220).round(1).tolist()} / x=320 {self.mean(320).round(1).tolist()} / x=420 {self.mean(420).round(1).tolist()}, 뒷줄 x=320 {self.mean(320, 260).round(1).tolist()}")


def demo():
    """로봇 없이 확인: 진짜 최적 보정이 위치에 따라 Δpan = -2 + 3·(x-320)/100, Δreach = 5 - 10·(y-330)/100 이고, 거기서 멀면 실패하는 가짜 환경에서 학습되는지"""
    import tempfile
    rng = np.random.default_rng(0)
    with tempfile.TemporaryDirectory() as d:
        p = BanditPolicy("demo", root=d)
        def env(x, y, a):  # 성공 확률: 좌우가 정답에서 1.5도, 뻗기가 6px 안이면 높음
            want = np.array([-2 + 3 * (x - 320) / 100, 5 - 10 * (y - 330) / 100])
            err = np.abs((a - want) / np.array([1.5, 6.0]))
            return rng.random() < np.exp(-0.5 * (err ** 2).sum())
        succ = []
        for t in range(80):
            x, y = rng.uniform(220, 420), rng.uniform(260, 400)
            a, mu = p.sample(x, y, rng)
            r = env(x, y, a)
            succ.append(r)
            p.record(x, y, a, mu, "train", r)
        pts = np.stack([rng.uniform(220, 420, 200), rng.uniform(260, 400, 200)], 1)
        ev = np.mean([env(x, y, p.mean(x, y)) for x, y in pts])
        base = np.mean([env(x, y, np.zeros(2)) for x, y in pts])
        print(f"가짜 환경: 학습 전(보정 0) 성공 {base:.2f}, 학습 80번 뒤 평균 보정 {ev:.2f}, 학습 중 처음 20번 {np.mean(succ[:20]):.2f} → 마지막 20번 {np.mean(succ[-20:]):.2f}")
        print(p.summary())
        assert ev > base + 0.2, "학습이 안 됨"
        assert np.all(np.abs(p.mean(320)) <= LIMIT)
    print("ok")


if __name__ == "__main__":
    demo()
