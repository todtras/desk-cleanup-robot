#!/bin/bash
# 강화학습 B (테이프): v4 시연 + 강화학습 성공 시도(pick_tape_rl, 오판정 제외)
# → v4 10만에서 이어서 STEPS(2만, 약 1.5시간). 결과: ~/train/act_pick_tape_v4rl/checkpoints/0X0000 (= v4 10만 + X만)
# 사용 (서버): 노트북의 outputs/datasets/pick_tape_rl을 ~/datasets로 올린 뒤
#   tmux new -d -s tapeb 'bash ~/train_tape_b.sh 2>&1 | tee ~/train_tape_b.log; bash'
# 실물 (노트북): python scripts/run_auto.py --only tape --ver v4rl --step 020000
STEPS=${STEPS:-20000}
DROP=${DROP:-9}  # 뺄 pick_tape_rl 에피소드 (공백 구분). 9 = 11/20 빈 그리퍼 오판정 (outputs/rl/tape_bad_episodes.txt)
P=~/lerobot-env/bin/python
D=$HOME/datasets
out=$HOME/train/act_pick_tape_v4rl
[ -e "$out/checkpoints/last" ] && { echo "===== 이미 학습됨: $out (다시 하려면 지우고 실행)"; exit 0; }

# 1) 오판정 에피소드 뺀 사본 (원본은 그대로)
[ -e "$D/pick_tape_rl_ok/meta/info.json" ] || $P - <<EOF
from pathlib import Path
from lerobot.datasets.dataset_tools import delete_episodes
from lerobot.datasets.lerobot_dataset import LeRobotDataset
d = Path("$D")
src = LeRobotDataset("local/pick_tape_rl", root=d / "pick_tape_rl", video_backend="pyav")
ok = delete_episodes(src, [int(i) for i in "$DROP".split()], output_dir=d / "pick_tape_rl_ok", repo_id="local/pick_tape_rl_ok")
print(f"pick_tape_rl {src.num_episodes}개 → {ok.num_episodes}개 (뺀 것: $DROP)")
EOF

# 2) 합치기 (DAgger 이어받기는 안 함, 11/27)
[ -e "$D/pick_tape_v4rl/meta/info.json" ] || \
  $P -c "import sys; sys.path.insert(0, '$HOME'); from pathlib import Path; from merge_v4 import merge; merge(Path('$D'), 'pick_tape_v4rl', ['pick_tape_v4', 'pick_tape_rl_ok'])" 2>&1 | grep -v -i warn | tail -2

# 3) v4 10만에서 이어 학습
src=$HOME/train/act_pick_tape_v4/checkpoints/100000/pretrained_model
echo "===== tape_v4rl: $src 에서 $STEPS 스텝 ($(date))"
~/lerobot-env/bin/lerobot-train --policy.path="$src" \
  --dataset.repo_id=local/pick_tape_v4rl --dataset.root="$D/pick_tape_v4rl" --dataset.video_backend=pyav \
  --output_dir="$out" --policy.device=cuda --policy.push_to_hub=false \
  --steps="$STEPS" --save_freq=10000 --batch_size=8 --num_workers=8 --wandb.enable=false
echo "===== tape_v4rl 끝 ($(date))"
