# 30초 전의 나

2–4인 협동 퍼즐. 같은 시간을 한 명씩 차례로 플레이하고, 앞사람의 입력은 유령으로 반복된다. 한 차례는 쉬운 방 30초, 어려운 방일수록 길어져 최대 50초.
저택의 방 10개(현관홀 → 긴 복도 → 만찬장 → 서재 → 달빛 온실 → 다락방 → 무도회장 → 시계탑 → 지하실 → 비밀 실험실)를 문을 열고 차례로 빠져나간다. 무도회장·지하실은 3명, 시계탑·실험실은 4명이 있어야 풀린다(인원이 적으면 차례가 한 바퀴 더 돈다). 차례 순서는 방마다 덜 해 본 사람부터 섞어서 정한다.
특별한 방(온실 폭풍, 무도회장 유령 왈츠, 시계탑 종소리, 지하실 정전, 실험실 방전)은 들어갈 때 이벤트가 있다.

조작: 키보드(WASD·Space·Enter), 게임패드(왼쪽 스틱·A 점프·Y 차례 넘기기, 메뉴는 십자키+A), 태블릿·폰(화면 왼쪽을 끌어 이동, 점프 버튼).

```bash
npm install
npm run dev      # http://localhost:5173  (?room=0..9 로 특정 방부터 시작)
npm test         # 방마다 '혼자선 불가, 2바퀴면 통과, 재생은 결정적' 검사
npm run build
npm run server   # 빌드된 게임 + 온라인 방 서버를 http://localhost:8787 에서 (wrangler dev)
npm run deploy   # Cloudflare에 올리기 (처음 한 번 `npx wrangler login` 필요)
```

## 온라인
- 메뉴에서 **방 만들기** → 네 글자 코드(또는 `?code=ABCD` 링크)를 친구에게 보내고, 친구는 **코드로 참가**. 2~4명.
- `server/worker.ts`: Cloudflare Worker + Durable Object(방 코드마다 하나). 자리 배정, 게임 행동 기록(log), 현재 차례 입력 중계만 한다.
- 게임은 모든 기기에서 같은 시뮬레이션을 돌린다. 차례인 사람의 입력이 0.1초 단위로 전달되고, 차례가 끝나면 한 차례 입력 전체(최대 약 3KB)가 기록에 남는다. 다시 접속하면 기록을 받아 그대로 따라잡는다.
- `npm run dev`(5173)로 개발할 때는 `npm run server`를 같이 켜 두면 `/ws`가 8787로 넘어간다.

## 구조
- `tools/gen_rooms.ts` → `src/rooms.json`: 방 충돌 상자·발판·레버·문·리프트·출구, 방별 제한시간(`seconds`) 정의 (`node --experimental-strip-types tools/gen_rooms.ts`)
- `tools/textures.py`, `tools/build_mansion.py`: Blender에서 실행. 텍스처와 `public/assets/rooms/<id>.gltf` 생성
- `src/sim.ts`: 60Hz 고정 틱 결정적 시뮬레이션 (입력 비트마스크만 녹화). 트리거: `Plate_A`(밟는 동안), `!Plate_A`(안 밟는 동안), `@12-18`(12~18초 사이), `~3`(3초마다 켜짐/꺼짐). 밀 수 있는 상자(crates): 걸어 들어가면 밀리고, 위에 올라설 수 있고, 발판을 누른다. heavy는 둘이 같은 방향으로 밀어야, weighted 발판은 상자로만 눌린다
- `src/pad.ts`, `src/touch.ts`: 게임패드와 터치 조작
- `src/room.ts`: glTF 로드, `L_*` 마커 → 조명, `__hingeL/R`·`__lift`·`__swing`·`__slide`·`__pivot` 이름으로 장치 애니메이션
- `src/render.ts`: 렌더러와 후처리(GTAO, 블룸, 그레이딩)
- `src/characters.ts`: 임시 캐릭터 (나중에 실제 아트로 교체)
- `src/main.ts`: 진행 흐름, 차례 넘기기(Enter), 방 전환, 특별 이벤트(지하실 정전, 실험실 방전)

## 질감
`public/assets/tex/`의 바닥·벽·나무·벽돌 질감은 BlenderKit 무료 재질(1K)에서 뽑았다 (`tools/import_blenderkit.py`).
라이선스: Fine Grained Wood, Medieval Blocks 03, Concrete Wall 001은 CC0. 나머지(Old painted parquet, Classic damask wallpaper, Old Bricks, White Bathroom tiles)는 BlenderKit Royalty Free.
Royalty Free 4종(wood_floor, paper_*, stone_brick, lab_tile)은 재배포를 피하려고 저장소에 올리지 않는다. 클론한 뒤 Blender에서 `tools/textures.py`(절차 생성) 또는 BlenderKit 로그인 후 `tools/import_blenderkit.py`로 만든다.
