#!/bin/bash
# 11/18: 하이퍼파라미터 비교(train_hp.sh)에서 가장 좋았던 lr 3e-6으로 부품 k15(시연 45개 전부) 2만, 5천마다 저장. 실물 시험용
# 사용 (서버): tmux new -d -s k15lr 'bash ~/train_step_k15lr.sh 2>&1 | tee ~/train_k15lr.log; bash'
out=$HOME/train/act_pick_step_k15_lr3e6
[ -e "$out/checkpoints/last" ] && { echo "===== 이미 있음"; exit; }
rm -rf "$out"
echo "===== k15 lr3e-6 시작 ($(date))"
~/lerobot-env/bin/lerobot-train --policy.path="$HOME/train/act_pick_pen_v5/checkpoints/100000/pretrained_model" \
  --dataset.repo_id=local/pick_step_demot --dataset.root="$HOME/datasets/pick_step_demot" --dataset.video_backend=pyav \
  --dataset.episodes="[$(seq -s, 0 44)]" --output_dir="$out" --policy.device=cuda --policy.push_to_hub=false \
  --steps=20000 --save_freq=5000 --batch_size=8 --num_workers=8 --wandb.enable=false \
  --policy.optimizer_lr=3e-6 --policy.optimizer_lr_backbone=3e-6
echo "===== 끝 ($(date))"
