#!/bin/bash
# 11/16: 부품 공용 ACT를 각각 +5만 이어서 학습 (k15 5만→10만, k5·k10 2만→7만), 끝나면 오프라인 비교
# 1만마다 저장되므로 같은 스텝(2만~7만)끼리도 비교 가능. 비교 결과 ~/eval_step.csv
# 사용 (서버): tmux new -d -s step2 'bash ~/train_step_more2.sh 2>&1 | tee ~/train_step_more2.log; bash'
for kt in 15:100000 5:70000 10:70000; do
  k=${kt%%:*}; out=$HOME/train/act_pick_step_k$k
  echo "===== k$k: $(readlink $out/checkpoints/last) → ${kt#*:} ($(date))"
  ~/lerobot-env/bin/lerobot-train --config_path="$out/checkpoints/last/pretrained_model/train_config.json" --resume=true --steps="${kt#*:}"
done
echo "===== 학습 끝 ($(date))"
~/lerobot-env/bin/python ~/eval_step_offline.py > ~/eval_step.csv
echo "===== 비교 끝 ($(date))"; cat ~/eval_step.csv
