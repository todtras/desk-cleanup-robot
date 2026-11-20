"""부품 공용 ACT(k5·k10·k15) 체크포인트 오프라인 비교: 시연 화면을 넣고 예측한 동작 묶음을 실제 시연 동작과 비교.
평가 에피소드 10~14, 25~29, 40~44 (길이별 뒤 5개) = k5·k10은 학습에 안 쓴 것, k15는 학습에 쓴 것 (참고용, 공정 비교 아님)
지표: 앞 HORIZON 동작(1초)의 관절별 평균 오차(도). pan = shoulder_pan(좌우 쏠림), grip = 그리퍼
사용 (서버): ~/lerobot-env/bin/python ~/eval_step_offline.py [--every 10] > ~/eval_step.csv
"""
import argparse
import sys
from pathlib import Path

import torch
from lerobot.configs.policies import PreTrainedConfig
from lerobot.datasets.lerobot_dataset import LeRobotDataset
from lerobot.policies.act.modeling_act import ACTPolicy
from lerobot.policies.factory import make_pre_post_processors

HELD = [b + i for b in (0, 15, 30) for i in range(10, 15)]
HORIZON = 30  # 30fps 기준 1초. 정책은 보통 앞쪽만 실행하고 다시 보므로 앞부분 정확도가 중요


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--every", type=int, default=10, help="몇 프레임마다 평가할지")
    ap.add_argument("--ks", default="5,10,15")
    ap.add_argument("--data", default=str(Path.home() / "datasets/pick_step_demot"))
    ap.add_argument("--train", default=str(Path.home() / "train"))
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--limit", type=int, help="평가 프레임 앞 N개만 (시험용)")
    a = ap.parse_args()
    root, dev = Path(a.data), a.device
    probe = LeRobotDataset("local/pick_step_demot", root=root, episodes=HELD, video_backend="pyav")
    fps, names = probe.fps, probe.features["action"]["names"]
    ds = LeRobotDataset("local/pick_step_demot", root=root, episodes=HELD, video_backend="pyav",
                        delta_timestamps={"action": [i / fps for i in range(HORIZON)]})
    idx = range(0, len(ds), a.every)
    items = [ds[i] for i in list(idx)[:a.limit]]  # 영상 디코딩이 느려서 한 번만
    print(f"평가 프레임 {len(items)}개 (에피소드 {HELD})", file=sys.stderr)
    print("k,step," + ",".join(names) + ",mean")
    for k in a.ks.split(","):
        ck = Path(a.train) / f"act_pick_step_k{k}/checkpoints"
        for step in sorted(p.name for p in ck.iterdir() if p.name.isdigit()):
            path = ck / step / "pretrained_model"
            cfg = PreTrainedConfig.from_pretrained(path)
            cfg.device = dev
            policy = ACTPolicy.from_pretrained(path, config=cfg).eval()
            pre, post = make_pre_post_processors(cfg, pretrained_path=path,
                                                 preprocessor_overrides={"device_processor": {"device": dev}})
            err, n = torch.zeros(len(names)), torch.zeros(len(names))
            with torch.no_grad():
                for it in items:
                    obs = {key: v for key, v in it.items() if key.startswith("observation.")}
                    obs["task"] = it["task"]
                    pred = post(policy.predict_action_chunk(pre(obs))[0, :HORIZON]).cpu()  # (HORIZON, 6) 도 단위
                    ok = ~it["action_is_pad"][:HORIZON]  # 에피소드 끝 넘어간 부분 제외
                    err += (pred - it["action"])[ok].abs().sum(0)
                    n += ok.sum()
            e = err / n
            print(f"{k},{int(step)}," + ",".join(f"{v:.2f}" for v in e) + f",{e.mean():.2f}", flush=True)


if __name__ == "__main__":
    main()
