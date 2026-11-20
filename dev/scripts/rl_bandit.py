"""실물 강화학습 A: 물체 위치별 보정값을 성공/실패 보상으로 학습 (에피소드 단위 잔차 정책, contextual bandit, 11/20)
ACT는 그대로 두고, 시도마다 물체 위치 x에 따라 ACT 출력에 더할 (Δpan 도, Δreach px)를 가우시안에서 뽑는다.
  평균 μ(x) = W · [1, (x-320)/100]   (보정값 2개 × 직선 2계수)
  갱신: 보상 가중 회귀 (RWR) — 지금까지 시도 중 성공(보상 1)한 (위치, 보정값)에 맞춰 W를 다시 맞춤. 0 쪽으로 당기는 약한 규제 λ
  탐색 폭 σ: 갱신할 때마다 조금씩 줄임 (SIGMA_MIN까지)
run_auto --rl train|eval 이 이 파일을 쓴다. 상태는 outputs/rl/<물체>.json, 시도 기록은 outputs/rl/<물체>_episodes.csv
ponytail: 직선 + RWR. 위치 말고 방향·크기도 넣거나 실패 이유를 보상에 넣으려면 feats와 reward만 늘리면 됨
"""
import csv
import json
from datetime import datetime
from pathlib import Path

import numpy as np

RL_DIR = Path("outputs/rl")
SIGMA0 = np.array([2.0, 8.0])     # 처음 탐색 폭: pan 2도, reach 8px (종이 접근 식 좌우 오차 약 4도, 칸 하나 ≈ 20px)
SIGMA_MIN = np.array([0.8, 3.0])
SIGMA_DECAY = 0.98                 # 갱신마다 σ ×0.98 (60번이면 처음의 0.3). 가짜 환경 5번 평균: 0.95·최소 0.5/2는 60번 뒤 0.64, 이 값은 0.73 (보정 0일 때 0.35)
LIMIT = np.array([6.0, 25.0])      # 보정값 최대 (안전): pan ±6도, reach ±25px
RIDGE = 1.0                        # 0 쪽으로 당기는 세기 (성공이 몇 개 없을 때 직선이 튀지 않게)
COLS = ["time", "x", "y", "d_pan", "d_reach", "mu_pan", "mu_reach", "sigma_pan", "sigma_reach", "mode", "reward", "reason"]


def feats(x):
    return np.array([1.0, (x - 320.0) / 100.0])


class BanditPolicy:
    def __init__(self, name, root=RL_DIR):
        self.name, self.root = name, Path(root)
        self.file, self.log = self.root / f"{name}.json", self.root / f"{name}_episodes.csv"
        st = json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}
        self.W = np.array(st.get("W", np.zeros((2, 2))), float)
        self.sigma = np.array(st.get("sigma", SIGMA0), float)
        self.updates = st.get("updates", 0)

    def mean(self, x):
        return np.clip(self.W @ feats(x), -LIMIT, LIMIT)

    def sample(self, x, rng=np.random):
        """학습용: 평균 주변에서 뽑음. 반환 (보정값 [Δpan, Δreach], 평균)"""
        mu = self.mean(x)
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
            self.update()

    def history(self):
        if not self.log.exists():
            return np.zeros((0, 1)), np.zeros((0, 2)), np.zeros(0)
        with self.log.open(encoding="utf-8-sig") as f:
            rows = [r for r in csv.DictReader(f) if r["mode"] == "train"]
        X = np.array([float(r["x"]) for r in rows])
        A = np.array([[float(r["d_pan"]), float(r["d_reach"])] for r in rows]).reshape(-1, 2)
        R = np.array([float(r["reward"]) for r in rows])
        return X, A, R

    def update(self):
        """RWR: 성공한 시도의 (위치, 보정값)에 가중 최소제곱 + 0 쪽 규제로 W를 다시 맞춤"""
        X, A, R = self.history()
        if R.sum() > 0:
            F = np.stack([feats(x) for x in X])                      # (n, 2)
            Wt = F.T * R                                              # 성공만 가중
            self.W = np.linalg.solve(Wt @ F + RIDGE * np.eye(2), Wt @ A).T  # (2 보정값, 2 계수)
        self.sigma = np.maximum(SIGMA_MIN, self.sigma * SIGMA_DECAY)
        self.updates += 1
        self.root.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps({"W": self.W.round(4).tolist(), "sigma": self.sigma.round(3).tolist(),
                                         "updates": self.updates}, indent=1), encoding="utf-8")

    def summary(self):
        X, A, R = self.history()
        return (f"{self.name}: 학습 시도 {len(R)}번 성공 {int(R.sum())}번, σ {self.sigma.round(2).tolist()}, "
                f"보정 x=220 {self.mean(220).round(1).tolist()} / x=320 {self.mean(320).round(1).tolist()} / x=420 {self.mean(420).round(1).tolist()}")


def demo():
    """로봇 없이 확인: 진짜 최적 보정이 위치에 따라 Δpan = -2 + 3·(x-320)/100 이고, 거기서 멀면 실패하는 가짜 환경에서 학습되는지"""
    import tempfile
    rng = np.random.default_rng(0)
    with tempfile.TemporaryDirectory() as d:
        p = BanditPolicy("demo", root=d)
        def env(x, a):  # 성공 확률: 좌우가 정답에서 1.5도, 뻗기가 6px 안이면 높음
            want = np.array([-2 + 3 * (x - 320) / 100, 5.0])
            err = np.abs((a - want) / np.array([1.5, 6.0]))
            return rng.random() < np.exp(-0.5 * (err ** 2).sum())
        succ = []
        for t in range(80):
            x = rng.uniform(220, 420)
            a, mu = p.sample(x, rng)
            r = env(x, a)
            succ.append(r)
            p.record(x, 330, a, mu, "train", r)
        ev = np.mean([env(x, p.mean(x)) for x in rng.uniform(220, 420, 200)])
        base = np.mean([env(x, np.zeros(2)) for x in rng.uniform(220, 420, 200)])
        print(f"가짜 환경: 학습 전(보정 0) 성공 {base:.2f}, 학습 80번 뒤 평균 보정 {ev:.2f}, 학습 중 처음 20번 {np.mean(succ[:20]):.2f} → 마지막 20번 {np.mean(succ[-20:]):.2f}")
        print(p.summary())
        assert ev > base + 0.2, "학습이 안 됨"
        assert np.all(np.abs(p.mean(320)) <= LIMIT)
    print("ok")


if __name__ == "__main__":
    demo()
