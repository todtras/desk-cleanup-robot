# Gemini 이미지 프롬프트 (PI 발표 v2)

Gemini 앱에서 아래 프롬프트로 이미지를 만든 뒤, **파일명 그대로** 이 폴더(`_assets_v2`)에 저장하고 빌드를 다시 돌리면 자리표시 상자가 실제 이미지로 바뀜.
비율은 4:3 권장 (가로형). 확장자는 .png 또는 .jpg.

공통 꼬리말 (각 프롬프트 뒤에 붙임):
> Photorealistic documentary photograph, natural soft lighting, shallow depth of field, muted neutral colors, Korean workplace, 4:3, absolutely no text, no letters, no logos, no watermarks.

| 파일명 | 들어가는 장 | 프롬프트 |
|---|---|---|
| `g1_problem` | 3장 문제 | Inside a small logistics warehouse, close view of a worker's hands picking mixed small items (screws, tape rolls, pens, erasers, small parts) out of a cluttered plastic tote and sorting them by hand into rows of small grey bins on a shelf. Repetitive manual work feeling. |
| `g2_rulerobot` | 14장 차별성 | An engineer holding a teach pendant, programming a large orange industrial robot arm inside a fenced robot cell in a factory; laptop with code on a cart nearby. Feeling of complex reprogramming. |
| `g3_teach` | 15장 기대효과 | On a wooden workbench, a person's hand moves a small black 3D-printed desktop leader robot arm, while an identical small follower robot arm next to it mirrors the motion and grips a small metal bracket. Two small USB webcams on clamp stands watch the table. |
| `g4_sort` | 15장 기대효과 | A small black 3D-printed six-axis desktop robot arm on a small factory workbench picks a small aluminum part from a tray and drops it into one of three small colored plastic bins. Shelves with parts boxes blurred in background. |
| `g5_dashboard` | 15장 기대효과 | Over-the-shoulder view of an operator holding a laptop showing a simple monitoring web page with two camera feeds and a large red stop button area (no readable text), a small desktop robot arm sorting items on a table in the blurred background. |
| `g6_scale` | 15장 기대효과 (확산 방향) | A row of five identical small black desktop robot arms at workstations along a long table in a bright small warehouse, each sorting small items into bins, wide shot. |
