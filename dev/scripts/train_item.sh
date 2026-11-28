#!/bin/bash
# 품목 추가 도구(app/teach.py)가 부르는 서버 학습: 새 시연 NAME의 앞 대기를 자르고 (MERGE가 있으면 기존 데이터와 합쳐)
# BASE 정책에서 이어 학습하거나, BASE가 "-"이면 새 ACT 정책을 처음부터 학습. 결과: ~/train/act_<NAME>t/checkpoints/<STEPS 6자리>/pretrained_model
# 사용 (서버): [LEROBOT_ENV=~/lerobot-env] bash ~/train_item.sh <NAME> <BASE 또는 -> <STEPS> [MERGE 데이터셋 ...]
#   BASE 예: act_pick_pen_v4/checkpoints/100000 (~/train 아래). 같은 폴더(~/)에 trim_idle.py, merge_v4.py가 있어야 함 (도구가 매번 올림)
set -e
NAME=$1; BASE=$2; STEPS=${3:-20000}; shift 3 || true
ENV=${LEROBOT_ENV:-$HOME/lerobot-env}
ENV=${ENV/#\~/$HOME}
P=$ENV/bin/python
D=$HOME/datasets
mkdir -p "$D" "$HOME/train"
[ -e "$D/${NAME}t/meta/info.json" ] || $P ~/trim_idle.py "$NAME" --root "$D" 2>&1 | grep -E "=====|자름" | tail -3
DATA=${NAME}t
if [ $# -gt 0 ]; then  # 기존 시연과 합치기 (새 시연만 쓰면 과적합)
  DATA=${NAME}t_m
  [ -e "$D/$DATA/meta/info.json" ] || $P -c "import sys; sys.path.insert(0, '$HOME'); from pathlib import Path; from merge_v4 import merge; merge(Path('$D'), '$DATA', ['${NAME}t'] + sys.argv[1:])" "$@" 2>&1 | grep -v -i warn | tail -2
fi
if [ "$BASE" = "-" ]; then
  POLICY="--policy.type=act"           # 새 정책: lerobot ACT 기본 설정 (처음부터라 스텝을 넉넉히, 10만 권장)
  FROM="새 ACT 정책"
else
  POLICY="--policy.path=$HOME/train/$BASE/pretrained_model"
  FROM="$BASE"
fi
out=$HOME/train/act_${NAME}t
rm -rf "$out"
echo "===== 학습 시작: $FROM 에서 $DATA, $STEPS 스텝 ($(date))"
$ENV/bin/lerobot-train $POLICY \
  --dataset.repo_id=local/$DATA --dataset.root="$D/$DATA" --dataset.video_backend=pyav \
  --output_dir="$out" --policy.device=cuda --policy.push_to_hub=false \
  --steps="$STEPS" --save_freq="$STEPS" --batch_size=8 --num_workers=8 --wandb.enable=false
echo "===== 학습 끝 ($(date))"
