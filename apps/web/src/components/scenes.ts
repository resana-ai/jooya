import type { Mark, Scene, Solid, Vec3 } from "@resana/ui/iso/engine";
import { bars, block, bubble, keys, papers, person, phone, scene, screen, shield, tiles } from "@resana/ui/iso/kit";

/** Jooya's isometric scenes. Every section shows what is done there. */

/** A magnifier standing on its handle, looking to the lower left. */
const lens = ([x, y, z]: Vec3, size: number): Solid[] => [
  block([x + size * 0.41, y + 1, z], [size * 0.18, 7, size * 0.5], { cut: "front", r: 3, tone: "accent", key: true }),
  block([x, y, z + size * 0.5], [size, 9, size], {
    cut: "front",
    round: true,
    tone: "paper",
    key: true,
    marks: [
      { circle: [size / 2, size / 2, size * 0.36], fill: "tint" },
      { line: [[size * 0.32, size * 0.56], [size * 0.44, size * 0.68]], bold: true },
    ],
  }),
];

/** An envelope standing up, its flap drawn on the front. */
const envelope = ([x, y, z]: Vec3, w: number, h: number, on = false): Solid => ({
  at: [x, y, z], size: [w, 7, h], cut: "front", r: 4, key: true, on,
  marks: [{ line: [[2, h - 3], [w / 2, h * 0.42], [w - 2, h - 3]], bold: true }, { circle: [w / 2, h * 0.42, 4], fill: "accent", when: "on" }],
});

/** A paper plane lying in the air. */
const plane = (at: Vec3, w: number, d: number): Solid[] => [
  { at, size: [w, d, 4], poly: [[0, 0.1], [1, 0.5], [0, 0.9], [0.22, 0.5]], key: true, marks: [{ line: [[w * 0.22, d * 0.5], [w, d * 0.5]], bold: true }] },
];

/** A round button on a plinth: the stop that is always at hand. */
const stopButton = ([x, y, z]: Vec3, size: number, on = false): Solid[] => [
  block([x, y, z], [size, size, 14], { r: 10, tone: "tint" }),
  block([x + size * 0.14, y + size * 0.14, z + 14], [size * 0.72, size * 0.72, 12], {
    round: true,
    tone: "accent",
    key: true,
    on,
    marks: [{ rect: [size * 0.23, size * 0.23, size * 0.26, size * 0.26, 3], fill: "paper" }],
  }),
];

/** A dial with hands: time that is left. */
const clock = ([x, y, z]: Vec3, size: number): Solid[] => [
  block([x + size * 0.3, y, z], [size * 0.4, 14, 8], { r: 3, tone: "accent" }),
  block([x, y + 2, z + 8], [size, 10, size], {
    cut: "front",
    round: true,
    key: true,
    marks: [
      ...Array.from({ length: 12 }, (_, i): Mark => {
        const a = (i / 12) * Math.PI * 2;
        const at = (r: number) => [size / 2 + Math.cos(a) * size * r, size / 2 + Math.sin(a) * size * r] as const;
        return { line: [at(0.4), at(0.45)], bold: i % 3 === 0 };
      }),
      { line: [[size / 2, size / 2], [size / 2, size * 0.8]], bold: true },
      { line: [[size / 2, size / 2], [size * 0.7, size * 0.4]], bold: true },
      { circle: [size / 2, size / 2, 2.5], fill: "accent" },
    ],
  }),
];

/** A slider on the floor: a limit the person sets. */
const slider = ([x, y, z]: Vec3, w: number, at: number, on = false): Solid[] => [
  block([x, y + 5, z], [w, 6, 4], { r: 3, tone: "depth" }),
  block([x + w * at - 8, y, z], [16, 16, 14], { round: true, tone: "tint", key: true, on }),
];

/** A tray with a front lip: letters wait in it. */
const tray = ([x, y, z]: Vec3, w: number, d: number): Solid[] => [
  block([x, y, z], [w, d, 5], { r: 6, tone: "depth" }),
  block([x, y, z + 5], [w, 5, 22], { cut: "front", r: 3, tone: "tint" }),
  block([x, y + 5, z + 5], [5, d - 5, 22], { cut: "side", r: 3, tone: "tint" }),
];

/** Two dots and a curve: a face for the agent. */
const agent = ([x, y, z]: Vec3, size: number): Solid[] => [
  block([x + size * 0.2, y + size * 0.2, z], [size * 0.6, size * 0.6, 8], { round: true, tone: "accent" }),
  block([x, y + 4, z + 8], [size, size - 8, size * 0.8], {
    cut: "front",
    r: 12,
    tone: "paper",
    key: true,
    marks: [
      { circle: [size * 0.32, size * 0.46, 3.4], fill: "accent" },
      { circle: [size * 0.68, size * 0.46, 3.4], fill: "accent" },
      { line: [[size * 0.36, size * 0.24], [size * 0.5, size * 0.2], [size * 0.64, size * 0.24]], bold: true },
    ],
  }),
  block([x + size * 0.46, y + size * 0.42, z + 8 + size * 0.8], [5, 5, 12], { tone: "depth" }),
  { at: [x + size * 0.46 - 4, y + size * 0.42 - 4, z + 20 + size * 0.8], size: [13, 13, 13], ball: true, tone: "accent", key: true },
];

export const scenes = {
  /** The agent looks at postings, prepares a letter, and a person decides whether it leaves. */
  home: scene(
    [
      { id: "find", pin: [60, 34, 112], solids: [...screen([18, 26, 0], 92, 104), ...keys([28, 35, 12], 3, 3, [20, 19], { on: [4], group: "posting" })] },
      { id: "agent", pin: [150, 48, 86], float: 2, solids: agent([130, 28, 0], 52) },
      { id: "approve", pin: [58, 136, 40], solids: [block([22, 104, 0], [76, 68, 7], { r: 8, tone: "tint" }), ...papers([30, 110, 7], 46, 54, 2, 3), block([82, 128, 7], [12, 26, 8], { r: 4, tone: "accent", key: true })] },
      { id: "send", pin: [174, 146, 62], float: 3, solids: [...plane([142, 120, 40], 58, 44)] },
    ],
    [[[110, 60, 0], [130, 60, 0]], [[156, 80, 0], [156, 96, 0], [60, 96, 0], [60, 104, 0]], [[98, 140, 0], [172, 140, 0]]],
  ),
  /** Where the agent stands: its gauge, what waits and the stop button. */
  today: scene(
    [
      { id: "agent", pin: [52, 46, 84], float: 2, solids: agent([26, 28, 0], 52) },
      { id: "waiting", pin: [152, 56, 44], solids: [...tray([112, 24, 0], 84, 66), envelope([124, 40, 5], 58, 36, true), envelope([124, 56, 5], 58, 36), envelope([124, 72, 5], 58, 36)] },
      { id: "stop", pin: [58, 138, 34], solids: stopButton([28, 110, 0], 56) },
      { id: "limits", pin: [156, 138, 18], solids: [block([108, 108, 0], [92, 62, 5], { r: 8, tone: "paper" }), ...slider([118, 114, 5], 72, 0.3, true), ...slider([118, 142, 5], 72, 0.65)] },
    ],
    [[[78, 54, 0], [112, 54, 0]], [[52, 84, 0], [52, 110, 0]]],
  ),
  /** Postings on a belt under a lens; the good ones are lifted out. */
  opportunities: scene(
    [
      { id: "postings", pin: [80, 62, 26], solids: [block([18, 44, 0], [184, 44, 10], { r: 10, tone: "depth" }), ...tiles([28, 50, 10], 5, 1, [28, 32], { gap: 7, on: [2], height: 7 })] },
      { id: "score", pin: [112, 24, 96], float: 2, solids: lens([84, 20, 0], 54) },
      { id: "kept", pin: [62, 140, 22], solids: papers([30, 116, 0], 50, 56, 3, 3) },
      { id: "blocked", pin: [176, 148, 56], solids: shield([152, 142, 0], 42, 46) },
    ],
    [[[202, 66, 0], [210, 66, 0], [210, 104, 0], [56, 104, 0], [56, 116, 0]]],
  ),
  /** One letter under the pen, two buttons beside it. */
  approvals: scene(
    [
      {
        id: "letter", pin: [70, 74, 20],
        solids: [
          block([20, 26, 0], [102, 128, 5], { r: 8, tone: "tint" }),
          { at: [28, 34, 5], size: [86, 112, 4], r: 4, key: true, marks: [
            { circle: [16, 16, 7], fill: "tint" }, { line: [[30, 13], [72, 13]], bold: true }, { line: [[30, 21], [58, 21]] },
            ...Array.from({ length: 7 }, (_, i): Mark => ({ line: [[10, 38 + i * 9], [i % 3 === 2 ? 54 : 76, 38 + i * 9]] })),
          ] },
          { at: [92, 118, 9], size: [30, 7, 7], cut: "side", round: true, tone: "accent", key: true },
        ],
      },
      { id: "decide", pin: [166, 52, 26], solids: [
        block([138, 30, 0], [62, 48, 8], { r: 8, tone: "paper" }),
        block([145, 40, 8], [22, 28, 9], { r: 6, tone: "accent", key: true, on: true, group: "decision", marks: [{ line: [[5, 15], [9, 20], [17, 9]], bold: true, when: "on" }] }),
        block([172, 40, 8], [22, 28, 9], { r: 6, tone: "tint", key: true, group: "decision", marks: [{ line: [[6, 9], [16, 19]], bold: true, when: "on" }, { line: [[16, 9], [6, 19]], bold: true, when: "on" }] }),
      ] },
      { id: "recipient", pin: [168, 138, 62], solids: [block([140, 112, 0], [58, 50, 6], { r: 8, tone: "tint" }), ...person([157, 124, 6], 1.1)] },
    ],
    [[[122, 54, 0], [138, 54, 0]], [[168, 78, 0], [168, 112, 0]]],
  ),
  /** Letters leave one after the other; the clock shows how long one can be called back. */
  applications: scene(
    [
      { id: "waiting", pin: [54, 40, 92], solids: clock([24, 34, 0], 68) },
      { id: "sent", pin: [156, 70, 74], float: 3, solids: [...plane([126, 26, 34], 60, 42)] },
      { id: "answers", pin: [70, 146, 40], solids: [...tray([26, 108, 0], 90, 62), envelope([40, 124, 5], 60, 36, true), envelope([40, 146, 5], 60, 36)] },
      { id: "employer", pin: [178, 140, 66], solids: [block([152, 118, 0], [48, 44, 56], { r: 3, tone: "tint", marks: [0, 1, 2].flatMap((i): Mark[] => [0, 1, 2].map((n) => ({ on: "front", rect: [7 + n * 13, 10 + i * 15, 8, 9, 1], fill: "paper" }))) }), block([168, 162, 0], [16, 4, 20], { cut: "front", r: 2, tone: "accent", key: true })] },
    ],
    [[[92, 60, 0], [124, 60, 0]], [[176, 80, 0], [176, 118, 0]], [[152, 146, 0], [116, 146, 0]]],
  ),
  /** The person writes or speaks; the agent answers. */
  chat: scene(
    [
      { id: "you", pin: [46, 60, 40], solids: person([30, 40, 0], 1.2) },
      { id: "talk", pin: [106, 40, 98], float: 2.5, solids: [...bubble([74, 26, 24], 74, 58, 3), ...bubble([112, 84, 6], 74, 52, 2, "tint")] },
      { id: "agent", pin: [60, 140, 78], solids: agent([32, 114, 0], 50) },
      { id: "voice", pin: [164, 150, 64], solids: [...phone([150, 142, 0], 34, 54), ...bars([152, 162, 0], [8, 14, 10], 6, 4)] },
    ],
    [[[56, 54, 0], [56, 114, 0]], [[82, 146, 0], [150, 146, 0]]],
  ),
  /** What the person allows: limits, facts and employers who must never hear from Jooya. */
  settings: scene(
    [
      { id: "criteria", pin: [70, 56, 20], solids: [block([20, 26, 0], [106, 74, 5], { r: 8, tone: "paper" }), ...slider([32, 32, 5], 82, 0.25, true), ...slider([32, 54, 5], 82, 0.7), ...slider([32, 76, 5], 82, 0.45)] },
      { id: "facts", pin: [60, 142, 24], solids: papers([30, 118, 0], 56, 54, 3, 3) },
      { id: "blocked", pin: [170, 48, 82], solids: shield([142, 42, 0], 58, 72) },
      { id: "limit", pin: [156, 142, 30], solids: [block([116, 116, 0], [84, 54, 5], { r: 8, tone: "tint" }), ...tiles([124, 124, 5], 4, 2, [15, 15], { gap: 4, on: [0, 1, 2], height: 8 })] },
    ],
    [[[74, 100, 0], [74, 118, 0]], [[126, 62, 0], [142, 62, 0]]],
  ),
  /** A week: seen, fitting, sent, answered. */
  reports: scene(
    [
      { id: "week", pin: [70, 60, 92], solids: [...bars([26, 44, 0], [84, 58, 38, 20], 20, 8, [0]), block([22, 68, 0], [116, 6, 4], { r: 2, tone: "accent" })] },
      { id: "applications", pin: [172, 60, 60], solids: [envelope([144, 44, 0], 54, 38, true), envelope([144, 62, 0], 54, 38), envelope([144, 80, 0], 54, 38)] },
      { id: "notes", pin: [90, 138, 18], solids: [block([28, 104, 0], [130, 66, 5], { r: 8, tone: "tint" }), ...papers([38, 110, 5], 48, 52, 2, 3), ...tiles([96, 112, 5], 3, 2, [14, 18], { gap: 4, on: [1, 3] })] },
    ],
    [[[82, 74, 0], [82, 104, 0]]],
  ),
} satisfies Record<string, Scene>;

export type SceneName = keyof typeof scenes;
