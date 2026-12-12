# 3D 모델 생성 프롬프트

"30초 전의 나"의 캐릭터와 오브젝트를 이미지·3D 생성 AI로 만들 때 쓰는 프롬프트 모음입니다.

## 쓰는 법

1. **공통 스타일**을 매번 프롬프트 뒤에 붙입니다. 그래야 모델끼리 같은 게임처럼 보입니다.
2. 이미지에서 3D로 바꾸는 도구(image-to-3D)를 쓴다면 먼저 **이미지 프롬프트**로 정면, 측면, 후면 그림을 뽑고, 그 이미지를 3D로 바꿉니다. 바로 3D를 만드는 도구(text-to-3D)라면 **3D 프롬프트**를 그대로 넣습니다.
3. 크기는 게임 안 충돌 상자 기준입니다(미터). 크기가 다르면 퍼즐이 안 맞으니, 생성 뒤 Blender에서 이 크기에 맞춰 줄이거나 늘립니다.
4. 영어 프롬프트가 대부분의 생성 AI에서 결과가 더 좋아서 영어로 썼습니다.

## 공통 스타일 (모든 프롬프트 뒤에 붙이기)

```text
stylized dark storybook miniature, hand-sculpted clay-like forms with soft rounded edges,
slightly exaggerated chunky proportions, worn and aged Victorian mansion, muted desaturated palette
(soot black, damp green-grey, faded burgundy, tarnished brass), subtle grime and wear in crevices,
PBR materials, game-ready asset, clean quad-dominant topology, single object, centered,
neutral mid-grey studio background, three-quarter view, soft even lighting, no text, no logo, no ground plane
```

## 기술 조건 (3D 도구 설정이나 프롬프트 끝에 추가)

```text
real-world scale in meters, Y-up, pivot at the bottom center, flat base that sits on the floor,
PBR textures 2K (base color, normal, roughness, metallic), no baked lighting in the base color
```

| 종류 | 삼각형 수 목표 |
|---|---|
| 캐릭터 | 15k–25k |
| 퍼즐 오브젝트 (상자, 문, 발판, 레버, 승강기) | 5k–15k |
| 큰 가구 | 3k–10k |
| 작은 소품, 바깥 풍경 | 1k–3k |

---

## 1. 캐릭터 (플레이어 4명)

같은 몸에 목도리 색, 머리색, 모자만 다른 네 명입니다. 키 1.0m(모자 포함), 머리가 몸의 절반쯤인 작은 아이 체형입니다.

**공통 이미지 프롬프트 (캐릭터 시트)**

```text
character turnaround sheet, front view, side view, back view, A-pose, full body,
a small child-like figure about 1 meter tall with an oversized round head (half of the body height),
tiny body, long dark charcoal wool coat that flares to the knees with three buttons,
thick knitted scarf wrapped around the neck with one tail hanging down the back,
short dark trousers and small heavy boots, simple quiet face with two small dark bead eyes and faint rosy cheeks,
no mouth or a tiny one, slightly lost and curious expression, arms long enough to reach the knees
```

**사람별로 바꿔 넣을 부분**

| 플레이어 | 추가 문장 |
|---|---|
| 1 (코랄) | `coral orange scarf (#FF8A6B), dark brown hair with a heavy fringe, low black bowler hat` |
| 2 (청록) | `teal scarf (#5FD3C4), chestnut brown messy hair, no hat` |
| 3 (겨자) | `mustard yellow scarf (#F2C14E), black bob hair, low black bowler hat` |
| 4 (라벤더) | `lavender scarf (#B79CFF), light brown hair tied back, no hat` |

**3D 프롬프트**

```text
game-ready stylized character, small child-like figure 1.0 m tall, oversized round head,
long dark charcoal flared wool coat, chunky knitted scarf in [COLOR], small heavy boots, A-pose,
separate head, arms and legs suitable for rigging, symmetrical, closed watertight mesh
```

**참고**
- 리깅과 애니메이션(대기, 걷기, 점프, 밀기)을 붙여야 하니 A자세로 받습니다. Mixamo 같은 자동 리깅을 쓰려면 손가락은 단순해도 됩니다.
- 유령은 같은 모델에 게임에서 반투명 효과를 씌우므로 따로 만들 필요가 없습니다.
- 발밑의 색 고리는 게임에서 그리니 모델에는 넣지 마세요.

---

## 2. 퍼즐 오브젝트 (먼저 만들 것)

플레이어가 직접 밀고 밟고 여는 물건이라 크기를 꼭 지켜야 합니다.

### 밀 수 있는 상자

| 이름 | 크기 (가로×높이×깊이) | 3D 프롬프트 |
|---|---|---|
| 서재 책 수레 | 1.0×0.9×0.8 | `antique wooden library book trolley on four small iron castor wheels, two shelves stacked with old leather books, brass push handle, dark varnished oak` |
| 온실 화분 상자 | 0.9×0.9×0.9 | `weathered wooden potting crate with slatted sides, damp soil and a wilting fern on top, terracotta pot shards, moss in the corners` |
| 다락 여행 트렁크 | 1.4×0.7×0.9 | `old steamer travel trunk, flat lid, cracked brown leather over wood, riveted brass corners, two leather straps, faded travel stickers without text` |
| 시계탑 무쇠 추 | 1.0×1.0×1.0 | `massive cast-iron clock counterweight block, rough pitted surface, thick ring on top for a chain, rust streaks, looks extremely heavy` |
| 시계탑 부품 상자 | 0.9×0.9×0.9 | `wooden crate full of spare clockwork parts, brass gears and springs spilling over the top, stenciled panels without text` |
| 실험실 카트 | 0.9×0.9×0.9 | `riveted steel laboratory cart on small rubber wheels, two trays with glass flasks and coiled copper wire, chipped green enamel paint` |

### 발판 (방마다 재질만 다름, 1.0×0.04×1.0)

```text
square floor pressure plate 1 m wide and 4 cm tall, slightly sunken into a raised frame,
faint glowing rune groove around the edge, [MATERIAL]
```

| 방 | [MATERIAL] |
|---|---|
| 현관, 무도회장 | `polished cracked marble with a brass rim` |
| 복도, 시계탑 | `cast iron grille with rivets` |
| 만찬장, 서재, 다락 | `worn oak floorboards in a brass frame` |
| 온실, 지하실 | `mossy stone slab` |
| 실험실 | `steel plate with yellow-black hazard stripes` |

### 레버 (지하실)

```text
old wall-mounted iron lever on a riveted backplate, long handle with a worn wooden grip,
heavy pivot bolt, rust and grease stains, about 0.8 m tall
```
레버 손잡이는 회전해야 하니 손잡이와 받침판을 **별도 메시**로 받으세요.

### 문 (모두 열리는 부분은 별도 메시)

| 이름 | 크기 | 3D 프롬프트 |
|---|---|---|
| 출구 양문 | 2.4×2.0 | `tall Victorian double door, dark carved oak panels, tarnished brass handles, keyhole plates, slightly warped and scratched` |
| 서재 책장 비밀문 | 1.6×2.4 | `bookcase that is secretly a door, full of old books, one side hinged, a hidden brass latch` |
| 만찬장 접이식 격자문 | 1.6×2.0 | `folding iron lattice gate, scissor-style diamond pattern, brass top rail` |
| 지하실 판자문 | 1.6×2.0 | `crude cellar door of rough vertical planks, black iron strap hinges, heavy bolt` |
| 실험실 강철문 | 1.6×2.0 | `heavy riveted steel blast door, round porthole window, pressure wheel handle, warning paint worn away` |

### 승강기 발판

| 이름 | 3D 프롬프트 |
|---|---|
| 만찬장 음식 승강기 | `dumbwaiter platform, wooden floor with brass corner posts and a pulley rope at each corner, 1.4 m square` |
| 무도회장 무대 승강기 | `small round stage lift platform, red velvet top, gilded rim, 1.6 m wide` |
| 지하실 화물 승강기 | `freight lift platform, iron mesh floor, chain hooks at the corners, oily and worn, 1.6 m square` |

---

## 3. 방별 가구와 소품

방마다 이 가구들의 바닥 크기가 충돌 상자입니다. 너무 높거나 넓게 나오면 맞춰 줄입니다.

| 방 | 물건 | 크기 | 3D 프롬프트 |
|---|---|---|---|
| 현관 | 괘종시계 | 0.9×2.4×0.7 | `tall grandfather clock, dark wood case, cracked glass door, still pendulum, yellowed dial without numbers text` |
| 현관 | 콘솔 테이블 | 2.4×0.9×0.6 | `long marble-topped console table on turned legs, a vase of dead flowers` |
| 현관 | 천 덮인 소파 | 1.3×1.0×2.4 | `sofa covered with a dusty white sheet, folds draping to the floor` |
| 복도 | 갑옷 | 0.8×2.2×0.7 | `suit of armor on a stone plinth holding a halberd, dented, empty visor` |
| 복도 | 벤치 | 2.0×0.6×0.6 | `long upholstered hallway bench, faded burgundy velvet, carved legs` |
| 복도 | 벽등 | 작게 | `wall sconce with a single candle and a brass back plate` |
| 만찬장 | 긴 식탁 | 8.0×0.8×2.4 | `very long banquet table with a stained tablecloth, candelabras, abandoned plates and goblets` |
| 만찬장 | 찬장 | 4.0×0.95×0.6 | `long carved sideboard with silver serving dishes` |
| 만찬장 | 유리 장식장 | 1.2×2.2×0.7 | `tall china cabinet with glass doors and stacked porcelain` |
| 서재 | 책장 | 벽 크기 | `tall overstuffed bookcase, leaning books, a ladder rail` |
| 서재 | 벽난로 | 0.9×1.6×2.4 | `stone fireplace with carved mantel, low embers, iron grate` |
| 서재 | 안락의자 | 1.0×1.0×1.0 | `wingback armchair, worn green velvet, sagging cushion` |
| 서재 | 지구본 | 0.8×1.2×0.8 | `antique globe on a wooden floor stand with a brass meridian` |
| 온실 | 분수 | 2.0×0.6×2.0 | `low stone fountain basin with a dry cracked bowl and moss` |
| 온실 | 화단, 야자 | 2.0×2.1×2.0 | `raised brick planter with overgrown palms and ferns` |
| 다락 | 옷장 | 2.0×2.1×1.2 | `tall wardrobe with one door ajar, peeling paint, mirror on the inside` |
| 다락 | 흔들목마 | 1.2×1.0×0.8 | `old wooden rocking horse, chipped paint, horsehair mane` |
| 무도회장 | 그랜드 피아노 | 2.2×1.0×1.8 | `black grand piano with the lid half open, dust on the keys` |
| 무도회장 | 기둥 | 0.6×5.0×0.6 | `fluted marble column with a gilded capital` |
| 시계탑 | 큰 시계판 | 지름 2.4 | `giant clock face seen from inside the tower, translucent glass, iron hands` |
| 시계탑 | 톱니 상자 | 1.8×1.4×1.3 | `clockwork gearbox, exposed brass gears and shafts, iron frame` |
| 시계탑 | 종 | 지름 0.7 | `bronze bell hanging from a wooden yoke` |
| 지하실 | 술통 | 1.5×1.2×2.2 | `stacked oak barrels on a wooden rack, iron hoops` |
| 지하실 | 와인 선반 | 3.6×2.4×0.6 | `wine rack wall with dusty bottles and cobwebs` |
| 실험실 | 표본 수조 | 1.4×2.6×1.4 | `tall glass specimen tank with brass caps, murky green liquid, bubbling tubes` |
| 실험실 | 테슬라 코일 | 1.2×2.8×1.2 | `tesla coil with copper winding and a metal torus on top, on a wooden base` |
| 실험실 | 제어 콘솔 | 3.6×1.3×0.7 | `old analog control console, dials, switches, glowing green screens` |

---

## 4. 창밖 풍경 (작게, 1k–3k 삼각형)

```text
bare crooked dead tree with twisting branches, 5–6 m tall
cast-iron garden lamp post with a small glass lantern, 2.8 m tall
wrought iron fence section with spear tips, 2 m wide
weathered tombstone with a rounded top, and a stone cross
clipped cone-shaped topiary in a stone planter
stone garden urn on a square plinth
small stone family mausoleum with a slate roof
```

---

## 5. 받은 모델을 게임에 넣을 때

- glb 또는 gltf로 받아 주세요. 이 폴더에 두면 Blender 빌드 스크립트가 지금의 절차적 모델 자리에 끼워 넣도록 바꿔 드릴 수 있습니다.
- 퍼즐 판정은 모델이 아니라 충돌 상자로 하므로, 모델은 위 크기 안에 들어오기만 하면 됩니다.
- 이 저장소는 공개입니다. 생성 AI의 이용약관이 공개 배포와 상업적 이용을 허락하는지 확인한 뒤 커밋하세요.
