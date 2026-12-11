# 30초 전의 나

2–4인 협동 퍼즐. 같은 30초를 한 명씩 차례로 플레이하고, 앞사람의 입력은 유령으로 반복된다.
저택의 방(현관홀 → 긴 복도 → 서재 → 지하실 → 비밀 실험실)을 문을 열고 차례로 빠져나간다.

```bash
npm install
npm run dev      # http://localhost:5173  (?room=0..4 로 특정 방부터 시작)
npm test         # 방마다 '혼자선 불가, 2바퀴면 통과, 재생은 결정적' 검사
npm run build
```

## 구조
- `tools/gen_rooms.ts` → `src/rooms.json`: 방 충돌 상자·발판·레버·문·리프트·출구 정의 (`node --experimental-strip-types tools/gen_rooms.ts`)
- `tools/textures.py`, `tools/build_mansion.py`: Blender에서 실행. 텍스처와 `public/assets/rooms/<id>.gltf` 생성
- `src/sim.ts`: 60Hz 고정 틱 결정적 시뮬레이션 (입력 비트마스크만 녹화)
- `src/room.ts`: glTF 로드, `L_*` 마커 → 조명, `__hingeL/R`·`__lift`·`__swing`·`__slide`·`__pivot` 이름으로 장치 애니메이션
- `src/render.ts`: 렌더러와 후처리(GTAO, 블룸, 그레이딩)
- `src/characters.ts`: 임시 캐릭터 (나중에 실제 아트로 교체)
- `src/main.ts`: 진행 흐름, 차례 넘기기(Enter), 방 전환, 특별 이벤트(지하실 정전, 실험실 방전)

## 질감
`public/assets/tex/`의 바닥·벽·나무·벽돌 질감은 BlenderKit 무료 재질(1K)에서 뽑았다 (`tools/import_blenderkit.py`).
라이선스: Fine Grained Wood, Medieval Blocks 03, Concrete Wall 001은 CC0. 나머지(Old painted parquet, Classic damask wallpaper, Old Bricks, White Bathroom tiles)는 BlenderKit Royalty Free.
Royalty Free 4종(wood_floor, paper_*, stone_brick, lab_tile)은 재배포를 피하려고 저장소에 올리지 않는다. 클론한 뒤 Blender에서 `tools/textures.py`(절차 생성) 또는 BlenderKit 로그인 후 `tools/import_blenderkit.py`로 만든다.
