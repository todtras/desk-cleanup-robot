#!/bin/bash
# 11/17: 부품 k10을 이미지 증강(lerobot 기본: 밝기·대비·채도·색조·선명도, 위치 이동) 켜고 다시 학습. 나머지는 train_step.sh와 같음
# 2만까지 학습 → 오프라인 비교 → 증강 2만이 증강 없는 k10 최고(1만 6.39)보다 좋으면 5만까지 이어서 다시 비교
# 결과: ~/train/act_pick_step_k10aug, 비교 ~/eval_step_aug.csv
# 사용 (서버): tmux new -d -s aug 'bash ~/train_step_aug.sh 2>&1 | tee ~/train_step_aug.log; bash'
P=~/lerobot-env/bin/python
out=$HOME/train/act_pick_step_k10aug
BASE=6.39  # 증강 없는 k10 1만 평균 오차 (doc/기록/results/1116_step_offline_eval.csv)
eps=$(python3 -c "print('[' + ','.join(str(b + i) for b in (0, 15, 30) for i in range(10)) + ']')")
if [ ! -e "$out/checkpoints/last" ]; then
  rm -rf "$out"
  echo "===== k10aug: v5 펜 10만에서 2만 ($(date))"
  ~/lerobot-env/bin/lerobot-train --policy.path="$HOME/train/act_pick_pen_v5/checkpoints/100000/pretrained_model" \
    --dataset.repo_id=local/pick_step_demot --dataset.root="$HOME/datasets/pick_step_demot" --dataset.video_backend=pyav \
    --dataset.episodes="$eps" --dataset.image_transforms.enable=true --output_dir="$out" --policy.device=cuda --policy.push_to_hub=false \
    --steps=20000 --save_freq=10000 --batch_size=8 --num_workers=8 --wandb.enable=false
fi
$P ~/eval_step_offline.py --ks 10aug > ~/eval_step_aug.csv
cat ~/eval_step_aug.csv
best=$(grep '^10aug,' ~/eval_step_aug.csv | cut -d, -f9 | sort -n | head -1)
if python3 -c "import sys; sys.exit(0 if $best < $BASE else 1)"; then
  echo "===== 증강 효과 있음 ($best < $BASE) → 5만까지 ($(date))"
  ~/lerobot-env/bin/lerobot-train --config_path="$out/checkpoints/last/pretrained_model/train_config.json" --resume=true --steps=50000
  $P ~/eval_step_offline.py --ks 10aug > ~/eval_step_aug.csv
  cat ~/eval_step_aug.csv
else
  echo "===== 증강 효과 없음 ($best >= $BASE) → 추가 학습 안 함"
fi
echo "===== 끝 ($(date))"
