// Generates src/rooms.json: the room layouts shared by the game (collision) and tools/build_mansion.py (visuals).
// Run: node tools/gen_rooms.ts   (game coords: Y-up, floor top at y=0, each room has its own origin)
import { writeFileSync } from 'node:fs';

type V3 = [number, number, number];
type Box = { id: string; c: V3; s: V3; invisible?: boolean };
type Door = Box & { by: string[]; all?: boolean; latch?: boolean; style: 'double' | 'portcullis' | 'shelf' | 'steel' | 'bars'; hinge?: [number, number] };
type Room = {
  id: string; name: string; subtitle: string; event?: string;
  size: [number, number]; spawn: V3; cam: { pos: V3; target: V3 };
  solids: Box[]; plates: Box[]; levers: Box[]; doors: Door[];
  lifts: (Box & { rise: number; speed: number; by: string[] })[];
  exit: Box; deco: Record<string, unknown>[];
};

const H = 5, T = 0.3;
const r2 = (n: number) => Math.round(n * 1000) / 1000;
const box = (id: string, min: V3, max: V3, extra: Partial<Box> = {}): Box => ({
  id, c: [r2((min[0] + max[0]) / 2), r2((min[1] + max[1]) / 2), r2((min[2] + max[2]) / 2)],
  s: [r2(max[0] - min[0]), r2(max[1] - min[1]), r2(max[2] - min[2])], ...extra,
});

type Gap = { wall: 'back' | 'right'; a: number; b: number; y0: number; y1: number; depth: number };

/** Floor + 3 walls (back, left, right) with optional doorway gaps + an exit passage behind the gap. */
function shell(w: number, d: number, gap: Gap) {
  const x0 = -w / 2, x1 = w / 2, z0 = -d / 2, z1 = d / 2;
  const solids: Box[] = [box('Floor', [x0, -0.2, z0], [x1, 0, z1])];
  solids.push(box('Wall_Left', [x0 - T, 0, z0 - T], [x0, H, z1 + T]));
  solids.push(box('Edge_Front', [x0 - T, 0, z1], [x1 + T, H, z1 + T], { invisible: true }));
  const wallSegs = (axis: 'x' | 'z', fixed: [number, number], lo: number, hi: number, name: string) => {
    const mk = (id: string, a: number, b: number, y0: number, y1: number) =>
      axis === 'x' ? box(id, [a, y0, fixed[0]], [b, y1, fixed[1]]) : box(id, [fixed[0], y0, a], [fixed[1], y1, b]);
    if (gap.wall !== name) return [mk(`Wall_${name}`, lo, hi, 0, H)];
    const segs = [mk(`Wall_${name}_A`, lo, gap.a, 0, H), mk(`Wall_${name}_B`, gap.b, hi, 0, H), mk(`Wall_${name}_Top`, gap.a, gap.b, gap.y1, H)];
    if (gap.y0 > 0) segs.push(mk(`Wall_${name}_Below`, gap.a, gap.b, 0, gap.y0));
    return segs;
  };
  solids.push(...wallSegs('x', [z0 - T, z0], x0 - T, x1 + T, 'back'));
  solids.push(...wallSegs('z', [x1, x1 + T], z0 - T, z1 + T, 'right'));

  // passage behind the doorway, ending in the exit zone
  const L = gap.depth, y0 = gap.y0;
  let exit: Box;
  if (gap.wall === 'back') {
    const zb = z0 - T, ze = zb - L;
    solids.push(box('Passage_Floor', [gap.a, y0 - 0.3, ze], [gap.b, y0, zb]));
    solids.push(box('Passage_L', [gap.a - T, y0, ze - T], [gap.a, H, zb]), box('Passage_R', [gap.b, y0, ze - T], [gap.b + T, H, zb]));
    solids.push(box('Passage_End', [gap.a - T, y0, ze - T], [gap.b + T, H, ze]));
    exit = box('Exit', [gap.a, y0, ze], [gap.b, y0 + 2, ze + 0.6]);
  } else {
    const xb = x1 + T, xe = xb + L;
    solids.push(box('Passage_Floor', [xb, y0 - 0.3, gap.a], [xe, y0, gap.b]));
    solids.push(box('Passage_L', [xb, y0, gap.a - T], [xe + T, H, gap.a]), box('Passage_R', [xb, y0, gap.b], [xe + T, H, gap.b + T]));
    solids.push(box('Passage_End', [xe, y0, gap.a - T], [xe + T, H, gap.b + T]));
    exit = box('Exit', [xe - 0.6, y0, gap.a], [xe, y0 + 2, gap.b]);
  }
  const door = gap.wall === 'back'
    ? box('Door_Exit', [gap.a, gap.y0, z0 - T], [gap.b, gap.y1, z0])
    : box('Door_Exit', [x1, gap.y0, gap.a], [x1 + T, gap.y1, gap.b]);
  return { solids, exit, door };
}

const cam = (w: number, d: number): Room['cam'] => ({ pos: [w * 0.08, 7 + d * 0.45, d * 0.5 + 8.5 + w * 0.25], target: [0, 1.2, -d * 0.08] });

const rooms: Room[] = [];

// 1. Foyer — tutorial: hold the far floorboard so someone else can walk out
{
  const w = 14, d = 10;
  const s = shell(w, d, { wall: 'back', a: -1.2, b: 1.2, y0: 0, y1: 3.4, depth: 1.4 });
  rooms.push({
    id: 'foyer', name: '현관홀', subtitle: '누군가는 남아서 문을 붙잡아야 한다',
    size: [w, d], spawn: [4.5, 0, 3], cam: cam(w, d),
    solids: [...s.solids,
      box('Clock', [-6.9, 0, -4.9], [-6.0, 2.4, -4.2]),
      box('Console', [3, 0, -5], [5.4, 0.9, -4.4]),
      box('Covered_Sofa', [-6.9, 0, 1.2], [-5.6, 1.0, 3.6])],
    plates: [box('Plate_A', [-5.4, 0, -2.4], [-4.2, 0.04, -1.2])],
    levers: [], lifts: [],
    doors: [{ ...s.door, by: ['Plate_A'], style: 'double' }],
    exit: s.exit,
    deco: [{ kind: 'chandelier', at: [0, 4.6, 0.5] }, { kind: 'rug', at: [0, 0, 0.5], size: [6, 4] }],
  });
}

// 2. Corridor — inverse gate: the second portcullis only opens when the plate is released
{
  const w = 20, d = 5;
  const s = shell(w, d, { wall: 'right', a: -1.1, b: 1.1, y0: 0, y1: 3.3, depth: 1.4 });
  rooms.push({
    id: 'corridor', name: '긴 복도', subtitle: '놓아야 열리는 문도 있다',
    size: [w, d], spawn: [-8.5, 0, 1], cam: { pos: [0.5, 8.5, 13.5], target: [0.5, 1, -0.6] },
    solids: [...s.solids,
      box('Bench', [-6, 0, -2.5], [-4, 0.6, -1.9]),
      box('Armor_A', [1, 0, -2.5], [1.8, 2.2, -1.8]),
      box('Armor_B', [7, 0, -2.5], [7.8, 2.2, -1.8]),
      box('Side_Table', [-3.2, 0, -2.5], [-2.2, 0.9, -2.0])],
    plates: [box('Plate_A', [-9.6, 0, -2.2], [-8.4, 0.04, -1.0])],
    levers: [], lifts: [],
    doors: [
      { ...box('Gate_A', [-0.6, 0, -2.5], [-0.4, 3.3, 2.5]), by: ['Plate_A'], style: 'portcullis' },
      { ...box('Gate_B', [4.4, 0, -2.5], [4.6, 3.3, 2.5]), by: ['!Plate_A'], style: 'portcullis' },
      { ...s.door, by: [], style: 'double' }, // always open: the gates are the puzzle
    ],
    exit: s.exit,
    deco: [{ kind: 'runner', at: [0, 0, 0], size: [18, 1.6] }],
  });
}

// 3. Library — stand on a ghost's head to reach the balcony; the floorboard swings the bookshelf
{
  const w = 14, d = 10;
  const s = shell(w, d, { wall: 'right', a: -4.3, b: -2.7, y0: 2.2, y1: 4.4, depth: 1.2 });
  rooms.push({
    id: 'library', name: '서재', subtitle: '누군가의 머리를 밟고 올라서라',
    size: [w, d], spawn: [-4.5, 0, 2.5], cam: cam(w, d),
    solids: [...s.solids,
      box('Balcony', [1, 1.9, -5], [7, 2.2, -2]),
      box('Balcony_Rail', [4.5, 2.2, -2.1], [7, 2.7, -2]),
      box('Pillar_L', [1.05, 0, -2.35], [1.35, 1.9, -2.05]),
      box('Pillar_R', [6.65, 0, -2.35], [6.95, 1.9, -2.05]),
      box('Clock', [-6.55, 0, -4.85], [-5.65, 2.4, -4.15]),
      box('Fireplace', [-7, 0, -1.7], [-6.1, 1.6, 0.7]),
      box('Reading_Table', [-2.6, 0, 2.6], [-0.4, 0.8, 3.8]),
      box('Shelves_Under', [1.4, 0, -5], [6.6, 1.85, -4.45]),
      box('Armchair', [-5.8, 0, 1.2], [-4.8, 1.0, 2.2]),
      box('Globe', [3.8, 0, 2.6], [4.6, 1.2, 3.4])],
    plates: [box('Plate_A', [1.95, 0, -1.95], [3.05, 0.04, -0.85])],
    levers: [], lifts: [],
    doors: [
      { ...box('Door_Shelf', [4.35, 2.2, -5.1], [4.65, 4.8, -1.5]), by: ['Plate_A'], style: 'shelf', hinge: [4.5, -5.0] },
      { ...s.door, by: [], style: 'double' },
    ],
    exit: s.exit,
    deco: [{ kind: 'chandelier', at: [-1.5, 4.6, 0.5] }, { kind: 'rug', at: [-1.8, 0, 1.4], size: [5, 3.2] }],
  });
}

// Dining hall — get on the serving lift before your past self steps on the plate: the bars close behind you
{
  const w = 16, d = 10;
  const s = shell(w, d, { wall: 'right', a: -3.6, b: -2.0, y0: 2.4, y1: 4.6, depth: 1.2 });
  rooms.push({
    id: 'dining', name: '만찬장', subtitle: '먼저 올라탄 사람만 위로 간다',
    size: [w, d], spawn: [-6, 0, 3.5], cam: cam(w, d),
    solids: [...s.solids,
      box('Table', [-5, 0, -1.2], [3, 0.8, 1.2]),
      box('Sideboard', [-3, 0, -5], [1, 0.95, -4.4]),
      box('Shaft_A', [6.0, 0, -4.1], [8, 2.6, -3.8]),
      box('Shaft_B', [6.0, 0, -1.8], [8, 2.6, -1.5]),
      box('Cabinet', [-7.9, 0, -4.9], [-6.7, 2.2, -4.2])],
    plates: [box('Plate_A', [-4.6, 0.8, -0.5], [-3.6, 0.84, 0.5])],
    levers: [],
    lifts: [{ ...box('Lift', [6.2, -0.3, -3.8], [8, 0, -1.8]), rise: 2.4, speed: 1.2, by: ['Plate_A'] }],
    doors: [
      { ...box('Gate_Lift', [5.9, 0, -3.8], [6.1, 2.6, -1.8]), by: ['!Plate_A'], style: 'bars' },
      { ...s.door, by: [], style: 'double' },
    ],
    exit: s.exit,
    deco: [],
  });
}

// 4. Basement — SPECIAL: blackout. Pull the lever, hold the plate in the alcove, ride the lift up
{
  const w = 14, d = 9;
  const s = shell(w, d, { wall: 'back', a: 4.6, b: 6.4, y0: 2.8, y1: 4.6, depth: 1.2 });
  rooms.push({
    id: 'basement', name: '지하실', subtitle: '불이 꺼지면 서로의 등불만이 남는다', event: 'blackout',
    size: [w, d], spawn: [0, 0, 3], cam: cam(w, d),
    solids: [...s.solids,
      box('Alcove_Side', [-2.65, 0, -4.5], [-2.35, 3, -1.15]),
      box('Alcove_FrontA', [-7, 0, -1.45], [-5.4, 3, -1.15]),
      box('Alcove_FrontB', [-4.1, 0, -1.45], [-2.35, 3, -1.15]),
      box('Alcove_Top', [-7, 3, -4.5], [-2.35, 3.3, -1.15]),
      box('Barrels', [-6.9, 0, 2.2], [-5.4, 1.2, 4.4]),
      box('Wine_Rack', [0, 0, -4.5], [3.6, 2.4, -3.9]),
      box('Crates', [-3.0, 0, 3.2], [-1.6, 1.4, 4.4])],
    plates: [box('Plate_A', [-5.3, 0, -3.6], [-4.2, 0.04, -2.5])],
    levers: [box('Lever_A', [6.0, 0, 2.6], [7.0, 1.6, 3.6])],
    lifts: [{ ...box('Lift', [4.6, -0.3, -4.5], [6.4, 0, -2.7]), rise: 2.8, speed: 1.2, by: ['Plate_A'] }],
    doors: [
      { ...box('Gate_Alcove', [-5.4, 0, -1.45], [-4.1, 3, -1.15]), by: ['Lever_A'], style: 'bars' },
      { ...s.door, by: [], style: 'double' },
    ],
    exit: s.exit,
    deco: [{ kind: 'beams' }],
  });
}

// 5. Secret laboratory — SPECIAL: power surge. Both plates at once unlock the steel door for good
{
  const w = 16, d = 10;
  const s = shell(w, d, { wall: 'back', a: 4.9, b: 6.5, y0: 0, y1: 3.3, depth: 1.4 });
  rooms.push({
    id: 'lab', name: '비밀 실험실', subtitle: '두 개의 스위치, 한 번의 순간', event: 'surge',
    size: [w, d], spawn: [-5.5, 0, 3], cam: cam(w, d),
    solids: [...s.solids,
      box('Platform', [-4.5, 0, -5], [-1.5, 2.2, -2.6]),
      box('Vat_A', [-7.6, 0, -4.6], [-6.2, 2.6, -3.2]),
      box('Vat_B', [-7.6, 0, -2.4], [-6.2, 2.6, -1.0]),
      box('Coil', [1.2, 0, -1.2], [2.4, 2.8, 0]),
      box('Desk', [5.5, 0, 3.6], [7.9, 0.9, 4.9]),
      box('Console_Lab', [-1.0, 0, -5], [2.6, 1.3, -4.3])],
    plates: [
      box('Plate_A', [4.4, 0, 1.9], [5.6, 0.04, 3.1]),
      box('Plate_B', [-3.5, 2.2, -4.3], [-2.5, 2.24, -3.3]),
    ],
    levers: [], lifts: [],
    doors: [{ ...s.door, by: ['Plate_A', 'Plate_B'], all: true, latch: true, style: 'steel' }],
    exit: s.exit,
    deco: [{ kind: 'lab' }],
  });
}

// Conservatory — SPECIAL: storm. Climb your past self to the planter; the plate up there lets the past walk out
{
  const w = 16, d = 10;
  const s = shell(w, d, { wall: 'back', a: 3.2, b: 4.8, y0: 0, y1: 3.2, depth: 1.4 });
  rooms.push({
    id: 'conservatory', name: '달빛 온실', subtitle: '과거의 나를 내보내라', event: 'storm',
    size: [w, d], spawn: [-6, 0, 3], cam: cam(w, d),
    solids: [...s.solids,
      box('Planter', [-3, 0, -5], [-1, 2.1, -3]),
      box('Bed_A', [-7.8, 0, -4.8], [-5.6, 0.45, -1.6]),
      box('Bed_B', [5.6, 0, 0.6], [7.8, 0.45, 4.4]),
      box('Fountain', [0.6, 0, 0.8], [2.6, 0.6, 2.8])],
    plates: [box('Plate_A', [-2.5, 2.1, -4.5], [-1.5, 2.14, -3.5])],
    levers: [], lifts: [],
    doors: [{ ...s.door, by: ['Plate_A'], style: 'double' }],
    exit: s.exit,
    deco: [],
  });
}

// Attic — lend a shoulder: stand on the floor plate so someone can reach the one on the wardrobe
{
  const w = 14, d = 9;
  const s = shell(w, d, { wall: 'right', a: 1.0, b: 2.6, y0: 0, y1: 3.0, depth: 1.2 });
  rooms.push({
    id: 'attic', name: '다락방', subtitle: '어깨를 빌려줘',
    size: [w, d], spawn: [-5, 0, 2.5], cam: cam(w, d),
    solids: [...s.solids,
      box('Wardrobe', [-1, 0, -4.5], [1, 2.1, -3.3]),
      box('Trunk', [-6.8, 0, -4.3], [-5.4, 0.7, -3.4]),
      box('Crates', [3.4, 0, -4.4], [5.6, 1.2, -3.2]),
      box('Rocking_Horse', [-6.6, 0, 0.6], [-5.4, 1.0, 1.4])],
    plates: [
      box('Plate_A', [-0.5, 0, -3.2], [0.5, 0.04, -2.2]),
      box('Plate_B', [-0.5, 2.1, -4.3], [0.5, 2.14, -3.5]),
    ],
    levers: [], lifts: [],
    doors: [{ ...s.door, by: ['Plate_A', 'Plate_B'], all: true, latch: true, style: 'double' }],
    exit: s.exit,
    deco: [],
  });
}

// Ballroom — SPECIAL: waltz. The stage floor rises with the music; someone has to hold the door on the dance floor
{
  const w = 18, d = 10;
  const s = shell(w, d, { wall: 'back', a: -1, b: 1, y0: 2.4, y1: 4.6, depth: 1.4 });
  rooms.push({
    id: 'ballroom', name: '무도회장', subtitle: '음악에 맞춰 오르내리는 무대', event: 'waltz',
    size: [w, d], spawn: [-7, 0, 3], cam: cam(w, d),
    solids: [...s.solids,
      box('Stage_L', [-4, 0, -5], [-1, 2.4, -3]),
      box('Stage_R', [1, 0, -5], [4, 2.4, -3]),
      box('Piano', [-8.6, 0, -4.6], [-6.4, 1.0, -2.8]),
      box('Column_A', [-5.4, 0, -1.4], [-4.8, 5, -0.8]),
      box('Column_B', [4.8, 0, -1.4], [5.4, 5, -0.8])],
    plates: [box('Plate_A', [6.0, 0, 2.0], [7.0, 0.04, 3.0])],
    levers: [],
    lifts: [{ ...box('Lift', [-1, -0.3, -5], [1, 0, -3]), rise: 2.4, speed: 1.6, by: ['~3'] }],
    doors: [{ ...s.door, by: ['Plate_A'], style: 'double' }],
    exit: s.exit,
    deco: [],
  });
}

// Clock tower — SPECIAL: bells. The gate on the landing only opens while the clock strikes (12-18 s)
{
  const w = 14, d = 10;
  const s = shell(w, d, { wall: 'right', a: -4.0, b: -2.4, y0: 2.0, y1: 4.2, depth: 1.2 });
  rooms.push({
    id: 'clocktower', name: '시계탑', subtitle: '종이 울리는 동안만 열린다', event: 'bells',
    size: [w, d], spawn: [-5, 0, 3], cam: cam(w, d),
    solids: [...s.solids,
      box('Step_1', [1, 0, -3.2], [2, 0.5, -1.4]),
      box('Step_2', [2, 0, -3.2], [3, 1.0, -1.4]),
      box('Step_3', [3, 0, -3.2], [4, 1.5, -1.4]),
      box('Landing', [4, 0, -5], [7, 2.0, -1.4]),
      box('Gear_Box', [-6.9, 0, -4.9], [-5.1, 1.4, -3.6])],
    plates: [box('Plate_A', [-4.5, 0, 1.5], [-3.5, 0.04, 2.5])],
    levers: [], lifts: [],
    doors: [
      { ...box('Gate_Clock', [5.8, 2.0, -5], [6.0, 4.4, -1.4]), by: ['@12-18'], style: 'portcullis' },
      { ...s.door, by: ['Plate_A'], style: 'double' },
    ],
    exit: s.exit,
    deco: [],
  });
}

// keep the order the mansion is walked in: the secret lab is under the basement, so they come last
const ORDER = ['foyer', 'corridor', 'dining', 'library', 'conservatory', 'attic', 'ballroom', 'clocktower', 'basement', 'lab'];
rooms.sort((a, b) => ORDER.indexOf(a.id) - ORDER.indexOf(b.id));

writeFileSync(new URL('../src/rooms.json', import.meta.url), JSON.stringify({ loopSeconds: 30, rooms }, null, 1));
console.log(rooms.map(r => `${r.id}: ${r.solids.length} solids`).join('\n'));
