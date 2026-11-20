#!/bin/bash
# 11/17: 부품 k10 하이퍼파라미터 비교. 기준 = act_pick_step_k10 (v5 펜 10만에서 시작, 증강 없음, lr 1e-5, dropout 0.1, wd 1e-4, batch 8, seed 1000)
# 한 번에 하나만 바꿔서 2만 스텝(5천마다 저장) → 끝나면 전부 오프라인 비교 → ~/eval_hp.csv
# 이미 있는 결과는 건너뜀 (끊겨도 다시 실행하면 이어감). 전체 약 17시간
# 사용 (서버): tmux new -d -s hp 'bash ~/train_hp.sh 2>&1 | tee ~/train_hp.log; bash'
EPS=$(python3 -c "print('[' + ','.join(str(b + i) for b in (0, 15, 30) for i in range(10)) + ']')")
PEN=$HOME/train/act_pick_pen_v5/checkpoints/100000/pretrained_model
# 색 증강만 (기본 6종에서 affine 뺌: 화면 위치를 옮기면 정답 관절값과 어긋남)
COLOR='{"brightness":{"type":"ColorJitter","kwargs":{"brightness":[0.8,1.2]}},"contrast":{"type":"ColorJitter","kwargs":{"contrast":[0.8,1.2]}},"saturation":{"type":"ColorJitter","kwargs":{"saturation":[0.5,1.5]}},"hue":{"type":"ColorJitter","kwargs":{"hue":[-0.05,0.05]}},"sharpness":{"type":"SharpnessJitter","kwargs":{"sharpness":[0.5,1.5]}}}'
AUG=(--dataset.image_transforms.enable=true "--dataset.image_transforms.tfs=$COLOR")

run() {  # run <태그> <스텝> <시작: pen|scratch> [추가 인자...]
  tag=$1 steps=$2 init=$3; shift 3
  out=$HOME/train/act_pick_step_k10_$tag
  [ -e "$out/checkpoints/last" ] && { echo "===== $tag 이미 있음 → 건너뜀"; return; }
  rm -rf "$out"
  if [ "$init" = pen ]; then src=(--policy.path="$PEN"); else src=(--policy.type=act); fi
  echo "===== $tag: $init에서 $steps 스텝, $* ($(date))"
  ~/lerobot-env/bin/lerobot-train "${src[@]}" --dataset.repo_id=local/pick_step_demot --dataset.root="$HOME/datasets/pick_step_demot" \
    --dataset.video_backend=pyav --dataset.episodes="$EPS" --output_dir="$out" --policy.device=cuda --policy.push_to_hub=false \
    --steps="$steps" --save_freq=5000 --batch_size="${BS:-8}" --num_workers=8 --wandb.enable=false "$@"
}

run color   20000 pen "${AUG[@]}"                                                # 색 증강만
run seed2   20000 pen --seed=2                                                   # 기준 그대로, 시드만 → 잡음 크기
run lr3e5   20000 pen --policy.optimizer_lr=3e-5 --policy.optimizer_lr_backbone=3e-5
run lr3e6   20000 pen --policy.optimizer_lr=3e-6 --policy.optimizer_lr_backbone=3e-6
run drop03  20000 pen --policy.dropout=0.3
run wd1e2   20000 pen --policy.optimizer_weight_decay=1e-2
run reg     20000 pen "${AUG[@]}" --policy.dropout=0.3 --policy.optimizer_weight_decay=1e-2  # 규제 3개 같이
BS=32 run bs32 10000 pen                                                      # 1만 = 기준 4만 스텝만큼의 샘플
run scratch 40000 scratch                                                        # 펜 정책 대신 ImageNet 백본에서 새로 (처음부터라 더 길게)
echo "===== 학습 끝 ($(date))"
~/lerobot-env/bin/python ~/eval_step_offline.py --ks 10,10_seed2,10_color,10_lr3e5,10_lr3e6,10_drop03,10_wd1e2,10_reg,10_bs32,10_scratch | grep -v Loading > ~/eval_hp.csv
echo "===== 비교 끝 ($(date))"; cat ~/eval_hp.csv
