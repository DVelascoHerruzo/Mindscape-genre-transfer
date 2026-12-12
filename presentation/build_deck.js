// Builds presentation/Mindscape_presentation.pptx (16:9) and presentation/SPEAKER_NOTES.md.
//
//   cd presentation && npm install && node build_deck.js
//
// Made for importing into Canva (canva.com → Create a design → Import file):
// - colours are literal hex values, not theme references, so the import cannot remap them;
// - charts are drawn from shapes (dots, bars, lines), which Canva imports as editable elements;
// - Arial throughout: where Canva lacks it, it substitutes a font with identical widths (Arimo).
// Every number comes from docs/REPORT.md, model/README.md or site/demo/metrics.json (read below).

const fs = require('fs');
const path = require('path');
const pptxgen = require('pptxgenjs');
const QRCode = require('qrcode');

const HERE = __dirname;
const ROOT = path.resolve(HERE, '..');
const ASSETS = path.join(HERE, 'assets');
const OUT = path.join(HERE, 'Mindscape_presentation.pptx');
const SITE_URL = 'https://dvelascoherruzo.github.io/Mindscape-genre-transfer/';
const metrics = JSON.parse(fs.readFileSync(path.join(ROOT, 'site/demo/metrics.json'), 'utf8'));

// Palette: the website's tokens (site/css/style.css). Model colours were validated for colour-vision
// deficiency on the site's dark surface; genre colours are the site's genre accents.
const C = {
  bg: '0A0C0B', card: '141816', card2: '1C211E', line: '2C322F',
  text: 'F2F3F2', text2: 'B3B8B5', text3: '8A8F8C',
  accent: '2EE59D',
  vae: '338CED', ace: 'E76624', mg: '00A888', neutral: '8B908D',
  classical: 'F2F2F2', jazz: 'FFC247', metal: 'FF3B3B', pop: 'FF5FAE',
};
const FONT = 'Arial';
const MONO = 'Consolas';
const W = 13.333, H = 7.5, MX = 0.6, CW = W - 2 * MX; // canvas, margin, content width

const pres = new pptxgen();
pres.layout = 'LAYOUT_WIDE';
pres.author = 'Mindscape team';
pres.company = 'IE University';
pres.title = 'Mindscape: changing the genre of a recording while keeping the tune';
pres.subject = 'Advanced AI, Group Project II: Exploring Style Transfer in Music Generation';
pres.theme = { headFontFace: FONT, bodyFontFace: FONT };

// Layouts ------------------------------------------------------------------------------------
const footer = (dark) => ([
  { text: { text: 'Mindscape · Advanced AI Group Project II', options: { x: MX, y: 7.02, w: 6, h: 0.28, fontFace: FONT, fontSize: 10, color: C.text3, margin: 0, valign: 'middle' } } },
]);
pres.defineSlideMaster({
  title: 'MS_CONTENT',
  background: { color: C.bg },
  margin: [0.5, 0.6, 0.6, 0.6],
  objects: [
    { placeholder: { options: { name: 'kicker', type: 'body', x: MX, y: 0.42, w: CW, h: 0.32, fontFace: MONO, fontSize: 12, color: C.text3, charSpacing: 2, margin: 0, valign: 'middle' }, text: '' } },
    { placeholder: { options: { name: 'title', type: 'title', x: MX, y: 0.8, w: CW, h: 0.78, fontFace: FONT, fontSize: 36, bold: true, color: C.text, margin: 0, align: 'left', valign: 'top' }, text: '' } },
    ...footer(),
  ],
  slideNumber: { x: W - MX - 0.6, y: 7.02, w: 0.6, h: 0.28, fontFace: FONT, fontSize: 10, color: C.text3, align: 'right', valign: 'middle', margin: 0 },
});
pres.defineSlideMaster({
  title: 'MS_COVER',
  background: { color: C.bg },
  objects: [
    { placeholder: { options: { name: 'kicker', type: 'body', x: MX, y: 1.55, w: 6.6, h: 0.32, fontFace: MONO, fontSize: 12, color: C.text3, charSpacing: 2, margin: 0, valign: 'middle' }, text: '' } },
    { placeholder: { options: { name: 'title', type: 'title', x: MX, y: 2.0, w: 6.6, h: 1.2, fontFace: FONT, fontSize: 66, bold: true, color: C.text, margin: 0, align: 'left', valign: 'top' }, text: '' } },
    { placeholder: { options: { name: 'subtitle', type: 'body', x: MX, y: 3.3, w: 6.4, h: 1.0, fontFace: FONT, fontSize: 24, color: C.text2, margin: 0, valign: 'top' }, text: '' } },
  ],
});

// Helpers -------------------------------------------------------------------------------------
let N = 0;
const name = (s, kind) => `${s._key}-${kind}-${++N}`;
const notes = []; // [title, notes] for SPEAKER_NOTES.md

const sections = new Set();
function slideOf(key, layout, section, kicker, title, speaker) {
  if (!sections.has(section)) { pres.addSection({ title: section }); sections.add(section); }
  const s = pres.addSlide({ masterName: layout, sectionTitle: section });
  s._key = key;
  if (kicker) s.addText(kicker, { placeholder: 'kicker' });
  if (title) s.addText(title, { placeholder: 'title' });
  s.addNotes(speaker);
  notes.push([title || key, speaker]);
  return s;
}
function T(s, text, o) {
  s.addText(text, Object.assign({
    isTextBox: true, margin: 0, fontFace: FONT, fontSize: 14, color: C.text, valign: 'top', objectName: name(s, 'text'),
  }, o));
}
function card(s, x, y, w, h, fill = C.card, o = {}) {
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, Object.assign({
    x, y, w, h, rectRadius: 0.1, fill: { color: fill }, line: { color: C.line, width: 0.75 }, objectName: name(s, 'card'),
  }, o));
}
function dot(s, cx, cy, d, color, o = {}) {
  s.addShape(pres.shapes.OVAL, Object.assign({
    x: cx - d / 2, y: cy - d / 2, w: d, h: d, fill: { color }, line: { color: C.bg, width: 1 }, objectName: name(s, 'dot'),
  }, o));
}
function ring(s, cx, cy, d, color, width = 2.25) {
  s.addShape(pres.shapes.OVAL, {
    x: cx - d / 2, y: cy - d / 2, w: d, h: d, fill: { color: C.bg, transparency: 100 }, line: { color, width }, objectName: name(s, 'ring'),
  });
}
// A straight line from (x1, y1) to (x2, y2), drawn left to right (or top to bottom) so end arrows point forward.
function seg(s, x1, y1, x2, y2, line) {
  const x = Math.min(x1, x2), y = Math.min(y1, y2), w = Math.abs(x2 - x1), h = Math.abs(y2 - y1);
  const flipV = w > 0 && h > 0 && (y2 < y1);
  s.addShape(pres.shapes.LINE, { x, y, w: w || 0.0001, h: h || 0.0001, flipV, line: Object.assign({ color: C.text3, width: 1.25 }, line), objectName: name(s, 'line') });
}
function arrow(s, x1, y1, x2, y2, color = C.text3) { seg(s, x1, y1, x2, y2, { color, width: 1.5, endArrowType: 'triangle' }); }
function label(s, text, x, y, w, o = {}) { // mono micro-label, the site's motif
  T(s, text, Object.assign({ x, y, w, h: 0.28, fontFace: MONO, fontSize: 11, color: C.text3, charSpacing: 1.5 }, o));
}
function chip(s, x, y, text, color, w) { // pill with a coloured dot, as on the site
  card(s, x, y, w, 0.42, C.card, { rectRadius: 0.21 });
  dot(s, x + 0.24, y + 0.21, 0.14, color, { line: { color, width: 0.5 } });
  T(s, text, { x: x + 0.42, y, w: w - 0.5, h: 0.42, fontSize: 14, valign: 'middle' });
}
const r2 = (v) => v.toFixed(2);

// 1 · Cover -----------------------------------------------------------------------------------
{
  const s = slideOf('cover', 'MS_COVER', 'Introduction', null, null,
    'Hi, we are the Mindscape team. Our project answers Project II of the brief: exploring style transfer in music generation. ' +
    'Our question: can a model take a piece of music and play it back in another genre, classical, jazz, metal or pop, while you still recognise the tune? ' +
    'We built a website where you upload a clip, pick a genre and a strength on this wheel, and hear the result from three different models. ' +
    'In the next minutes: what the task really asks for, the data, the model we designed ourselves, the two pretrained models, how we measured them, and what we learned.');
  s.addText('ADVANCED AI · GROUP PROJECT II · IE UNIVERSITY', { placeholder: 'kicker' });
  s.addText('Mindscape', { placeholder: 'title' });
  s.addText('Changing the genre of a recording while keeping the tune', { placeholder: 'subtitle' });
  const g = [['Classical', C.classical, 1.55], ['Jazz', C.jazz, 1.1], ['Metal', C.metal, 1.2], ['Pop', C.pop, 1.0]];
  let x = MX;
  for (const [t, c, w] of g) { chip(s, x, 4.55, t, c, w); x += w + 0.16; }
  T(s, 'Three models · four genres · twelve directions', { x: MX, y: 5.25, w: 6.4, h: 0.35, fontSize: 16, color: C.text2 });
  T(s, 'December 2026', { x: MX, y: 6.55, w: 4, h: 0.3, fontFace: MONO, fontSize: 12, color: C.text3 });
  s.addImage({ path: path.join(ASSETS, 'wheel.png'), x: 7.45, y: 0.95, w: 5.45, h: 5.45, altText: 'The style wheel from the Mindscape website: the outer ring picks the target genre, the inner ring the strength (Subtle, Balanced, Bold).', objectName: 'cover-wheel' });
}

// 2 · The task --------------------------------------------------------------------------------
{
  const s = slideOf('task', 'MS_CONTENT', 'Introduction', '01 · THE TASK', 'Change the genre, keep the piece',
    'The brief asks for a system that transfers the style of one piece onto another while keeping its structure and melody. ' +
    'We read style as genre. A genre is three things at once: timbre, meaning the instruments and the sound; composition, meaning harmony, rhythm patterns and form; and performance, like swing or articulation. ' +
    'What has to survive is what makes the piece recognisable: the melody, the harmony over time, the structure. ' +
    'These pull against each other. The harder you push toward the new genre, the less of the original survives. So every model we use has a strength control, and on the site it is one control with three presets: Subtle, Balanced and Bold.');
  const colW = 5.75, y0 = 1.95;
  card(s, MX, y0, colW, 3.15);
  label(s, 'A GENRE IS…', MX + 0.35, y0 + 0.3, 4);
  const parts = [['Timbre', 'instruments, production, sound', C.jazz], ['Composition', 'harmony, rhythm patterns, form', C.pop], ['Performance', 'articulation, swing, dynamics', C.metal]];
  parts.forEach(([a, b, c], i) => {
    const y = y0 + 0.78 + i * 0.72;
    dot(s, MX + 0.47, y + 0.17, 0.18, c, { line: { color: c, width: 0.5 } });
    T(s, a, { x: MX + 0.75, y, w: 2.0, h: 0.34, fontSize: 18, bold: true, valign: 'middle' });
    T(s, b, { x: MX + 2.65, y, w: 2.95, h: 0.34, fontSize: 15, color: C.text2, valign: 'middle' });
  });
  const x2 = MX + colW + 0.6;
  card(s, x2, y0, CW - colW - 0.6, 3.15);
  label(s, 'WHAT MUST STAY', x2 + 0.35, y0 + 0.3, 4);
  ['Melody', 'Harmony over time', 'Structure'].forEach((t, i) => {
    const y = y0 + 0.78 + i * 0.72;
    dot(s, x2 + 0.47, y + 0.17, 0.18, C.accent, { line: { color: C.accent, width: 0.5 } });
    T(s, t, { x: x2 + 0.75, y, w: 4.5, h: 0.34, fontSize: 18, bold: true, valign: 'middle' });
  });
  // Strength track: the trade-off
  const ty = 5.95, tx0 = MX + 1.85, tx1 = W - MX - 1.85;
  label(s, 'ONE STRENGTH CONTROL, THREE PRESETS', MX, 5.3, 6);
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: tx0, y: ty - 0.05, w: tx1 - tx0, h: 0.1, rectRadius: 0.05, fill: { color: C.line }, line: { color: C.line, width: 0 }, objectName: 'task-track' });
  [['Subtle', 0], ['Balanced', 0.5], ['Bold', 1]].forEach(([t, f]) => {
    const cx = tx0 + f * (tx1 - tx0);
    dot(s, cx, ty, 0.3, C.text, { line: { color: C.bg, width: 2 } });
    T(s, t, { x: cx - 0.8, y: ty + 0.22, w: 1.6, h: 0.32, fontSize: 15, bold: true, align: 'center' });
  });
  T(s, 'more of the piece survives', { x: MX, y: ty - 0.31, w: tx0 - 0.4 - MX, h: 0.62, fontSize: 12, color: C.text3, align: 'right', valign: 'middle' });
  T(s, 'sounds more like the target', { x: tx1 + 0.4, y: ty - 0.31, w: W - MX - tx1 - 0.4, h: 0.62, fontSize: 12, color: C.text3, valign: 'middle' });
}

// 3 · What we built ---------------------------------------------------------------------------
{
  const s = slideOf('built', 'MS_CONTENT', 'Introduction', '02 · WHAT WE BUILT', 'One site, three models, four genres',
    'This is the Studio on our website. You drop in a clip or pick a demo clip, choose the target genre and strength on the wheel, choose a method, and press Transform. ' +
    'You can switch between the original and the styled version at the same moment in the song. ' +
    'There are three models: our own VAE, which we designed and trained from scratch and which runs entirely in your browser; ACE-Step 1.5, a large diffusion model the team fine-tuned with genre LoRA adapters; and MusicGen-Melody, which re-plays the melody of your clip in the new genre. ' +
    'A fourth, symbolic MIDI pipeline is our baseline. All four share the same four genres, which gives twelve transfer directions.');
  const iw = 7.45, ih = iw / 1.6, iy = 1.92;
  s.addImage({ path: path.join(ASSETS, 'studio.jpg'), x: MX, y: iy, w: iw, h: ih, altText: 'The Studio page: clip upload and demo clips on the left, the genre wheel in the middle, the four methods on the right.', objectName: 'built-studio' });
  s.addShape(pres.shapes.RECTANGLE, { x: MX, y: iy, w: iw, h: ih, fill: { color: C.bg, transparency: 100 }, line: { color: C.line, width: 0.75 }, objectName: 'built-frame' });
  const x = MX + iw + 0.45, w = CW - iw - 0.45;
  const rows = [
    ['Mindscape VAE', 'Ours, trained from scratch · in the browser', C.vae],
    ['ACE-Step 1.5 + LoRA', 'Diffusion transformer, fine-tuned · GPU', C.ace],
    ['MusicGen-Melody', 'Autoregressive, melody-conditioned · GPU', C.mg],
    ['MIDI baseline', 'Transcribe and re-arrange · in the browser', C.neutral],
  ];
  rows.forEach(([a, b, c], i) => {
    const y = iy + i * 0.98;
    card(s, x, y, w, 0.86);
    dot(s, x + 0.3, y + 0.3, 0.17, c, { line: { color: c, width: 0.5 } });
    T(s, a, { x: x + 0.55, y: y + 0.13, w: w - 0.7, h: 0.32, fontSize: 16, bold: true, valign: 'middle' });
    T(s, b, { x: x + 0.55, y: y + 0.46, w: w - 0.7, h: 0.3, fontSize: 12, color: C.text2, valign: 'middle' });
  });
  T(s, [
    { text: '4', options: { bold: true, color: C.text } }, { text: ' genres  ·  ', options: { color: C.text2 } },
    { text: '12', options: { bold: true, color: C.text } }, { text: ' directions  ·  ', options: { color: C.text2 } },
    { text: '3', options: { bold: true, color: C.text } }, { text: ' strengths', options: { color: C.text2 } },
  ], { x, y: iy + 4.02, w, h: 0.34, fontSize: 16, valign: 'middle' });
  T(s, 'dvelascoherruzo.github.io/Mindscape-genre-transfer', { x, y: iy + 4.38, w, h: 0.28, fontFace: MONO, fontSize: 11, color: C.text3 });
}

// 4 · Literature ------------------------------------------------------------------------------
{
  const s = slideOf('lit', 'MS_CONTENT', 'Introduction', '03 · LITERATURE REVIEW', 'What the literature told us',
    'Our literature review covers 84 sources. It sorts genre-transfer techniques into families, and we picked one model from each of the families that fit our task. ' +
    'Per-domain autoencoders re-render the same notes with another sound: that became our own VAE. ' +
    'Partial noising, which open models call cover or audio-to-audio, starts the generator from a noisy copy of the input: that is ACE-Step. ' +
    'Melody-conditioned regeneration composes a new performance around the extracted melody: MusicGen. And the symbolic route works on MIDI: our baseline. ' +
    'Three findings shaped how we evaluated: strength is the central trade-off; no benchmark exists for audio genre transfer, so you must measure both sides with independent judges; and the newest open models are documented mainly by their vendors, so measuring them is a contribution in itself.');
  const lw = 7.2, y0 = 1.95;
  label(s, 'TECHNIQUE FAMILY', MX, y0, 4);
  label(s, 'OUR MODEL', MX + 4.95, y0, 3);
  const map = [
    ['Per-domain autoencoders', 'same notes, another sound', 'Mindscape VAE', C.vae],
    ['Partial noising ("cover")', 'start from a noised copy', 'ACE-Step 1.5', C.ace],
    ['Melody-conditioned generation', 're-compose around the melody', 'MusicGen-Melody', C.mg],
    ['Symbolic re-arrangement', 'transcribe, re-write, re-play', 'MIDI baseline', C.neutral],
  ];
  map.forEach(([a, b, m, c], i) => {
    const y = y0 + 0.42 + i * 1.08;
    card(s, MX, y, 4.35, 0.9);
    T(s, a, { x: MX + 0.25, y: y + 0.12, w: 4.0, h: 0.34, fontSize: 16, bold: true, valign: 'middle' });
    T(s, b, { x: MX + 0.25, y: y + 0.47, w: 4.0, h: 0.3, fontSize: 13, color: C.text2, valign: 'middle' });
    arrow(s, MX + 4.4, y + 0.45, MX + 4.88, y + 0.45);
    chip(s, MX + 4.95, y + 0.24, m, c, 2.25);
  });
  const x = MX + lw + 0.55, w = CW - lw - 0.55;
  T(s, '84', { x, y: y0 - 0.05, w, h: 1.0, fontSize: 60, bold: true, color: C.accent });
  T(s, 'sources reviewed (157 in the extended review)', { x, y: y0 + 0.95, w, h: 0.3, fontSize: 13, color: C.text2 });
  const finds = [
    ['Strength is the central trade-off', 'more change, less of the piece'],
    ['No benchmark exists', 'measure both sides, with independent judges'],
    ['New open models: vendor docs only', 'measuring them is a contribution'],
  ];
  finds.forEach(([a, b], i) => {
    const y = y0 + 1.5 + i * 0.95;
    T(s, a, { x, y, w, h: 0.32, fontSize: 16, bold: true });
    T(s, b, { x, y: y + 0.36, w, h: 0.3, fontSize: 14, color: C.text2 });
  });
}

// 5 · Data ------------------------------------------------------------------------------------
{
  const s = slideOf('data', 'MS_CONTENT', 'Our model', '04 · DATA', 'Data: MIDI to train, recordings to test',
    'For our own model we needed lots of labelled music per genre. We used the MIDI sources suggested in the brief, MusicNet for classical, the Kaggle pop set and the metal MIDI site, and added jazz from the Lakh MIDI dataset. ' +
    'MIDI lets us do something recordings cannot: re-play the same notes on another genre\'s instruments. That gives us training pairs and reference answers. ' +
    'The pipeline removes duplicates, splits by piece so validation and test are truly unseen music, simplifies the MIDI, renders everything with one synthesiser, augments the training split and computes log-mel spectrograms with the vocoder\'s exact settings. ' +
    'In total 569 unique pieces and about 13 hours of training audio. The catch: it is all synthesised. So for the comparison between models we use real recordings from GTZAN: one 29-second clip per genre, plus a real reference clip of each genre.');
  const steps = ['Download & de-duplicate', 'Split by piece', 'Simplify the MIDI', 'Render with one synth', 'Augment & make pairs', 'Log-mel, 128 bands'];
  const bw = (CW - 5 * 0.28) / 6, y0 = 1.95;
  steps.forEach((t, i) => {
    const x = MX + i * (bw + 0.28);
    card(s, x, y0, bw, 1.0);
    T(s, String(i + 1), { x: x + 0.2, y: y0 + 0.13, w: 0.5, h: 0.3, fontFace: MONO, fontSize: 12, color: C.accent });
    T(s, t, { x: x + 0.2, y: y0 + 0.42, w: bw - 0.3, h: 0.5, fontSize: 14, bold: true });
    if (i < 5) arrow(s, x + bw + 0.03, y0 + 0.5, x + bw + 0.25, y0 + 0.5);
  });
  const hdr = (t) => ({ text: t, options: { bold: true, color: C.text3, fontFace: MONO, fontSize: 11, fill: { color: C.card2 } } });
  const cell = (t, o = {}) => ({ text: t, options: Object.assign({ color: C.text, fontSize: 14 }, o) });
  const g = (t, c) => ({ text: [{ text: '● ', options: { color: c } }, { text: t, options: { color: C.text, bold: true } }], options: { fontSize: 14 } });
  const rows = [
    [hdr('GENRE'), hdr('SOURCE'), hdr('PIECES'), hdr('TRAIN / VAL / TEST'), hdr('TRAIN MIN.')],
    [g('Classical', C.classical), cell('MusicNet MIDI'), cell('304'), cell('212 / 46 / 46'), cell('215')],
    [g('Pop', C.pop), cell('Kaggle music_midi_dataset'), cell('49'), cell('35 / 7 / 7'), cell('186')],
    [g('Metal', C.metal), cell('metal-midi.grahamdowney.com'), cell('153'), cell('107 / 23 / 23'), cell('212')],
    [g('Jazz', C.jazz), cell('Lakh MIDI, labelled Jazz twice'), cell('63'), cell('45 / 9 / 9'), cell('174')],
  ];
  const tw = 8.0;
  s.addTable(rows, {
    x: MX, y: 3.3, w: tw, colW: [1.35, 3.05, 0.9, 1.65, 1.05], rowH: 0.5, fontFace: FONT, valign: 'middle',
    fill: { color: C.card }, border: { type: 'solid', pt: 0.75, color: C.line }, margin: [0, 0.1, 0, 0.12], objectName: 'data-table',
  });
  const x = MX + tw + 0.45, w = CW - tw - 0.45;
  card(s, x, 3.3, w, 2.5);
  label(s, 'REAL RECORDINGS (GTZAN)', x + 0.25, 3.5, w - 0.4);
  T(s, [
    { text: 'LoRA training for ACE-Step', options: { bullet: true, breakLine: true } },
    { text: '4 source clips × 3 targets for the model comparison', options: { bullet: true, breakLine: true } },
    { text: '4 real target-genre clips as the ceiling', options: { bullet: true } },
  ], { x: x + 0.25, y: 3.9, w: w - 0.45, h: 1.8, fontSize: 14, color: C.text2, paraSpaceAfter: 6 });
  T(s, [
    { text: '569', options: { bold: true, color: C.text } }, { text: ' unique pieces · ', options: { color: C.text2 } },
    { text: '≈13 h', options: { bold: true, color: C.text } }, { text: ' of training audio · split by piece, so test music is unseen', options: { color: C.text2 } },
  ], { x: MX, y: 6.12, w: CW, h: 0.34, fontSize: 15 });
  T(s, 'All MIDI audio is synthesised; the pop, metal and jazz MIDI are arrangements of copyrighted songs and are never published.', { x: MX, y: 6.5, w: CW, h: 0.28, fontSize: 11, color: C.text3 });
}

// 6 · The VAE ---------------------------------------------------------------------------------
{
  const s = slideOf('vae', 'MS_CONTENT', 'Our model', '05 · OUR MODEL', 'A content/style VAE, trained from scratch',
    'This is the model we designed. It works on log-mel spectrograms and splits a clip into two codes. ' +
    'The content code is what is played: 32 numbers about every 46 milliseconds. The style code is how it sounds: 32 numbers for the whole window. ' +
    'Three choices force that split. The content encoder cannot carry tone colour, because we remove each frequency band\'s average and normalise. The style encoder cannot carry timing, because it pools over the whole window. And the decoder only gets tone colour back through the style code, using FiLM layers. ' +
    'Transfer is then simple: keep the content, move the style toward a real piece of the target genre by the strength s, and decode. 8 million parameters, trained in minutes per run.');
  const y0 = 2.0, bh = 0.78;
  const box = (x, y, w, t, sub, color = C.text) => {
    card(s, x, y, w, bh, C.card2);
    T(s, t, { x: x + 0.12, y: y + 0.1, w: w - 0.24, h: 0.32, fontSize: 15, bold: true, color, align: 'center', valign: 'middle' });
    if (sub) T(s, sub, { x: x + 0.12, y: y + 0.42, w: w - 0.24, h: 0.26, fontFace: MONO, fontSize: 11, color: C.text3, align: 'center', valign: 'middle' });
  };
  const A = [MX, y0 + 0.9, 1.7], B = [2.85, y0, 2.35], Cc = [2.85, y0 + 1.8, 2.35], D = [5.75, y0, 2.0], E = [5.75, y0 + 1.8, 2.0], F = [8.3, y0 + 0.9, 1.95], G = [10.75, y0 + 0.9, W - MX - 10.75];
  box(A[0], A[1], A[2], 'Log-mel', '128 × time');
  box(B[0], B[1], B[2], 'Content encoder', 'band mean removed');
  box(Cc[0], Cc[1], Cc[2], 'Style encoder', 'pooled over time');
  box(D[0], D[1], D[2], 'z_c', '32 × 21.5 per s', C.accent);
  box(E[0], E[1], E[2], 'z_s', '32 per window', C.vae);
  box(F[0], F[1], F[2], 'Decoder', 'FiLM from z_s');
  box(G[0], G[1], G[2], 'Vocoder → audio', 'Griffin-Lim or BigVGAN');
  const mid = (b) => b[1] + bh / 2;
  arrow(s, A[0] + A[2], mid(A), B[0], mid(B)); arrow(s, A[0] + A[2], mid(A), Cc[0], mid(Cc));
  arrow(s, B[0] + B[2], mid(B), D[0], mid(D)); arrow(s, Cc[0] + Cc[2], mid(Cc), E[0], mid(E));
  arrow(s, D[0] + D[2], mid(D), F[0], mid(F)); arrow(s, E[0] + E[2], mid(E), F[0], mid(F));
  arrow(s, F[0] + F[2], mid(F), G[0], mid(G));
  // transfer formula
  card(s, MX, 4.85, CW, 0.62, C.card);
  T(s, [
    { text: 'TRANSFER   ', options: { fontFace: MONO, fontSize: 11, color: C.text3 } },
    { text: 'z_s′ = (1 − s)·z_s + s·target', options: { fontFace: MONO, fontSize: 18, color: C.accent, bold: true } },
    { text: '     target = the style of one real piece of the genre · s = 0.4 / 0.7 / 1.0', options: { fontSize: 13, color: C.text2 } },
  ], { x: MX + 0.25, y: 4.85, w: CW - 0.5, h: 0.62, valign: 'middle' });
  const facts = [
    ['8.05 M', 'parameters'],
    ['L1 + β·KL + γ·genre', 'loss (β = 0.10, γ = 0.10)'],
    ['½ paired', 'same notes, other genre\'s instruments'],
    ['in the browser', 'ONNX + JavaScript, ≈12\u00a0s per 30\u00a0s clip'],
  ];
  const fw = (CW - 3 * 0.3) / 4;
  facts.forEach(([a, b], i) => {
    const x = MX + i * (fw + 0.3);
    T(s, a, { x, y: 5.72, w: fw, h: 0.4, fontSize: 20, bold: true });
    T(s, b, { x, y: 6.14, w: fw, h: 0.5, fontSize: 13, color: C.text2 });
  });
}

// 7 · Experiments -----------------------------------------------------------------------------
{
  const s = slideOf('exp', 'MS_CONTENT', 'Our model', '06 · TRAINING EXPERIMENTS', 'Experiments: training pairs made the difference',
    'We developed the VAE on two genres first, classical and pop, and wrote every decision rule down before scoring, so we could not fool ourselves. ' +
    'The chart shows the hardest direction, pop to classical, measured by an independent genre judge. Plain reconstruction, version 1, barely moved: 0.07. ' +
    'We diagnosed why: classical needs two changes at once, removing the drums and swapping the instruments. Either one alone does almost nothing. ' +
    'So version 2 trains on pairs: the same notes played on the other genre\'s instruments. With the style of one real classical piece as the target, it reaches 0.62, against 0.84 for the reference answers. ' +
    'On the right, the other hyperparameter experiments: the KL weight beta, the pair rate, and the training length, which still helped on the test split.');
  const x0 = MX, lw = 2.75, bx = x0 + lw + 0.15, bwMax = 3.85, y0 = 2.35, bh = 0.5, gap = 0.2;
  label(s, 'POP → CLASSICAL · JUDGE P(CLASSICAL) · VALIDATION', x0, 1.95, 7.2);
  const bars = [
    ['Unchanged input', 0.02, C.neutral, 0],
    ['v1: reconstruction only', 0.07, C.vae, 55],
    ['v2: pairs, genre-average style', 0.26, C.vae, 30],
    ['v2: pairs, one real piece\'s style', 0.62, C.vae, 0],
    ['References (the answer)', 0.84, C.neutral, 0],
  ];
  bars.forEach(([t, v, c, tr], i) => {
    const y = y0 + i * (bh + gap);
    T(s, t, { x: x0, y, w: lw, h: bh, fontSize: 14, color: i === 3 ? C.text : C.text2, bold: i === 3, align: 'right', valign: 'middle' });
    const bw = Math.max(0.04, v * bwMax);
    s.addShape(pres.shapes.RECTANGLE, { x: bx, y: y + 0.06, w: bw, h: bh - 0.12, fill: { color: c, transparency: tr }, line: { color: c, width: 0, transparency: 100 }, objectName: name(s, 'bar') });
    T(s, r2(v), { x: bx + bw + 0.1, y, w: 0.7, h: bh, fontSize: 14, bold: i === 3, valign: 'middle' });
  });
  seg(s, bx, y0, bx, y0 + 5 * (bh + gap) - gap, { color: C.line, width: 1 });
  T(s, 'Diagnosis: classical needs two changes at once. Drums removed only → 0.13; instruments swapped only → 0.17; both → 0.84.', { x: x0, y: y0 + 5 * (bh + gap) + 0.05, w: 7.25, h: 0.55, fontSize: 12, color: C.text3 });
  const x = 8.45, w = W - MX - x;
  const cards = [
    ['KL WEIGHT β', '0.01 / 0.05 / 0.10', '→ 0.361 / 0.394 / 0.411: β = 0.10'],
    ['PAIR RATE', '0.5 vs 0.8', 'tied at 0.538: 0.5 keeps notes better'],
    ['TRAINING LENGTH', '6 000 vs 18 000 steps', '+0.019 [0.005, 0.033] on the test split'],
  ];
  cards.forEach(([k, a, b], i) => {
    const y = 1.95 + i * 1.33;
    card(s, x, y, w, 1.18);
    label(s, k, x + 0.25, y + 0.14, w - 0.4);
    T(s, a, { x: x + 0.25, y: y + 0.43, w: w - 0.4, h: 0.32, fontSize: 17, bold: true });
    T(s, b, { x: x + 0.25, y: y + 0.77, w: w - 0.4, h: 0.3, fontSize: 13, color: C.text2 });
  });
  T(s, 'Rules fixed before scoring · test split scored once · 95% bootstrap intervals', { x, y: 6.0, w, h: 0.5, fontSize: 11, color: C.text3 });
}

// 8 · Style embeddings ------------------------------------------------------------------------
{
  const s = slideOf('style', 'MS_CONTENT', 'Our model', '07 · STYLE EMBEDDINGS', 'Style embeddings we can see and move',
    'The brief asks for a way to extract style embeddings. Ours is the VAE\'s style code: 32 numbers that describe how a clip sounds. ' +
    'For each genre we store the average style and the styles of eight real training pieces. On the right is what the website shows live: the style space projected to two dimensions. ' +
    'The white ring is your clip, a classical piece here. The blue dot is where the transfer moves it, toward the jazz pieces. ' +
    'To judge results without grading our own homework, we use a second, independent embedding: CLAP, a model trained on audio and text that none of our models has seen. ' +
    'It names the right genre for 7 of our 8 real demo clips. Our VAE\'s own classifier only gets 2 of 8 on real recordings, because it was trained on synthesised audio, so we show it as a look inside the model, not a verdict.');
  const ih = 4.75, iw = ih * 816 / 908, ix = W - MX - iw;
  s.addImage({ path: path.join(ASSETS, 'stylemap.png'), x: ix, y: 1.92, w: iw, h: ih, altText: 'Style space of the VAE: genre clusters for classical, jazz, metal and pop; a classical clip moving toward the jazz pieces after transfer.', objectName: 'style-map' });
  const w = ix - MX - 0.5;
  const blocks = [
    ['THE VAE\'S STYLE CODE  z_s', '32 numbers per window. Per genre: the average and 8 real pieces\' styles. Transfer slides along this space.', C.vae],
    ['SHOWN LIVE IN THE STUDIO', '2-D projection (PCA): your clip, where the transfer moves it, and the target genre\'s pieces.', C.text],
    ['JUDGED BY A SECOND EMBEDDING', 'CLAP, an audio–text model none of our models saw, scores "sounds like the target genre".', C.accent],
  ];
  blocks.forEach(([k, b, c], i) => {
    const y = 1.95 + i * 1.12;
    dot(s, MX + 0.09, y + 0.14, 0.16, c, { line: { color: c, width: 0.5 } });
    label(s, k, MX + 0.35, y, w - 0.35, { color: C.text2 });
    T(s, b, { x: MX + 0.35, y: y + 0.36, w: w - 0.35, h: 0.66, fontSize: 15, color: C.text });
  });
  const sy = 5.45;
  T(s, '7 / 8', { x: MX, y: sy, w: 2.2, h: 0.75, fontSize: 40, bold: true, color: C.accent });
  T(s, 'real clips right: CLAP (independent judge)', { x: MX, y: sy + 0.78, w: 2.9, h: 0.5, fontSize: 12, color: C.text2 });
  T(s, '2 / 8', { x: MX + 3.4, y: sy, w: 2.2, h: 0.75, fontSize: 40, bold: true, color: C.text2 });
  T(s, 'real clips right: the VAE\'s own classifier', { x: MX + 3.4, y: sy + 0.78, w: 2.9, h: 0.5, fontSize: 12, color: C.text2 });
}

// 9 · VAE results -----------------------------------------------------------------------------
{
  const s = slideOf('vaeres', 'MS_CONTENT', 'Our model', '08 · VAE RESULTS', 'The VAE closes most of the gap on unseen music',
    'Here is the four-genre VAE on the test split, scored once at the end. The score is the harmonic mean of "sounds like the target" and "notes kept", averaged over all twelve directions, so a model only scores well if it does both. ' +
    'The unchanged input scores 0.14; a simple equaliser that copies the target\'s tone colour, 0.21. Our VAE reaches 0.35 after 6,000 steps and 0.37 after 18,000. The references, the same notes played on real line-ups of the target genre, score 0.47. ' +
    'So the VAE closes about 70 percent of the gap. Two honest caveats: going toward classical fails under the first judge, because the decoder blurs the sound and the judge hears blur as not classical; a second, blur-robust judge confirms it does reach classical. And all of this is synthesised audio: on real recordings it moves less, as the next comparison shows.');
  const rows = [
    ['Unchanged input', 0.143, C.neutral, 0],
    ['EQ matching (no learning)', 0.209, C.neutral, 45],
    ['VAE, 6 000 steps', 0.352, C.vae, 40],
    ['VAE, 18 000 steps', 0.371, C.vae, 0],
    ['References', 0.471, C.neutral, 0],
  ];
  const x0 = MX, lw = 2.6, bx = x0 + lw + 0.2, scale = 9.0, y0 = 2.35, bh = 0.56, gap = 0.2; // 0.5 → 4.5 in
  label(s, 'TEST SPLIT · 12 DIRECTIONS · HARMONIC MEAN OF JUDGE AND NOTES KEPT', x0, 1.95, 9);
  rows.forEach(([t, v, c, tr], i) => {
    const y = y0 + i * (bh + gap);
    T(s, t, { x: x0, y, w: lw, h: bh, fontSize: 15, color: i === 3 ? C.text : C.text2, bold: i === 3, align: 'right', valign: 'middle' });
    s.addShape(pres.shapes.RECTANGLE, { x: bx, y: y + 0.07, w: v * scale, h: bh - 0.14, fill: { color: c, transparency: tr }, line: { color: c, width: 0, transparency: 100 }, objectName: name(s, 'bar') });
    T(s, v.toFixed(3), { x: bx + v * scale + 0.1, y, w: 0.8, h: bh, fontSize: 15, bold: i === 3, valign: 'middle' });
  });
  seg(s, bx, y0, bx, y0 + 5 * (bh + gap) - gap, { color: C.line, width: 1 });
  const x = 9.15, w = W - MX - x;
  T(s, '≈ 70%', { x, y: 1.95, w, h: 0.85, fontSize: 48, bold: true, color: C.accent });
  T(s, 'of the gap from the unchanged input to the references, closed', { x, y: 2.85, w, h: 0.55, fontSize: 14, color: C.text2 });
  card(s, x, 3.65, w, 1.05);
  T(s, 'Toward classical fails under the first judge (0.03–0.09): decoder blur. A blur-robust judge: 0.43–0.50.', { x: x + 0.2, y: 3.78, w: w - 0.35, h: 0.85, fontSize: 13, color: C.text2 });
  card(s, x, 4.9, w, 0.78);
  T(s, 'Synthesised audio only: expect less on real recordings.', { x: x + 0.2, y: 5.03, w: w - 0.35, h: 0.55, fontSize: 13, color: C.text2 });
}

// 10 · Pretrained models ----------------------------------------------------------------------
{
  const s = slideOf('pre', 'MS_CONTENT', 'Pretrained models', '09 · PRETRAINED MODELS', 'Two pretrained models, two strategies',
    'Next to our own model we used two large pretrained ones, chosen because they keep the melody in different ways. ' +
    'ACE-Step 1.5 is an open diffusion transformer of about 2 billion parameters. Its Cover task encodes your recording into coarse musical tokens and, optionally, starts generation from a partly noised copy of it; a text caption says which genre to aim for. The team fine-tuned it with LoRA adapters: small extra weight matrices trained on genre clips, so "jazz" means our jazz. ' +
    'MusicGen-Melody predicts audio codec tokens one by one. It extracts the chromagram of your clip, roughly which notes sound when, and composes a brand-new performance around it in the genre the text asks for. It does not edit the recording, it re-plays it. Its weights are non-commercial.');
  const cw2 = (CW - 0.4) / 2;
  const cardsData = [
    ['ACE-Step 1.5 + LoRA', C.ace, [
      ['WHAT IT IS', 'Latent diffusion transformer, ≈2\u00a0B parameters, 48\u00a0kHz stereo, 8-step "turbo"'],
      ['KEEPS THE PIECE BY', 'Cover: the source as coarse musical tokens, and a partly noised start'],
      ['CHANGES GENRE BY', 'A genre caption + LoRA adapters fine-tuned by the team'],
      ['STRENGTH', 'audio_cover_strength, cover_noise_strength'],
    ]],
    ['MusicGen-Melody', C.mg, [
      ['WHAT IT IS', 'Autoregressive transformer over EnCodec tokens, 32\u00a0kHz'],
      ['KEEPS THE PIECE BY', 'Conditioning on the clip\'s chromagram (melody and harmony)'],
      ['CHANGES GENRE BY', 'A genre caption; composes a new performance'],
      ['STRENGTH', 'Classifier-free guidance 2.0 / 3.0 / 4.5'],
    ]],
  ];
  cardsData.forEach(([t, c, rows], i) => {
    const x = MX + i * (cw2 + 0.4), y = 1.95;
    card(s, x, y, cw2, 4.75);
    dot(s, x + 0.38, y + 0.42, 0.2, c, { line: { color: c, width: 0.5 } });
    T(s, t, { x: x + 0.65, y: y + 0.22, w: cw2 - 0.9, h: 0.42, fontSize: 22, bold: true, valign: 'middle' });
    rows.forEach(([k, v], j) => {
      const yy = y + 0.95 + j * 0.92;
      label(s, k, x + 0.38, yy, cw2 - 0.7);
      T(s, v, { x: x + 0.38, y: yy + 0.3, w: cw2 - 0.7, h: 0.55, fontSize: 15, color: j === 3 ? C.text2 : C.text, fontFace: j === 3 && i === 0 ? MONO : FONT });
    });
  });
}

// 11 · ACE-Step sweep -------------------------------------------------------------------------
{
  const s = slideOf('sweep', 'MS_CONTENT', 'Pretrained models', '10 · ACE-STEP ON OUR GPU', 'ACE-Step: one setting decides the trade-off',
    'When we ran ACE-Step on our own GPU, the first outputs sounded fine but had nothing to do with the input: notes kept was 0.05, the level of an unrelated piece, at every audio_cover_strength. ' +
    'Reading the model\'s code showed why: a second parameter, cover_noise_strength, defaults to zero, which means generation starts from pure noise. ' +
    'So we swept it. The green line is notes kept, the white line is how much it sounds like the target genre. As the value goes up, the output keeps more of the piece and sounds less like the new genre: a clean trade-off. ' +
    'We set our three presets along this curve: Bold at 0.2, Balanced at 0.3, Subtle at 0.4. Through the server they now give a monotonic scale. ' +
    'Lesson: a default can silently turn transfer off, and only measuring notes kept caught it.');
  const px0 = 1.35, pw = 6.3, py0 = 2.35, ph = 3.65; // plot box
  const xs = [0.1, 0.2, 0.3, 0.4, 0.5], chroma = [0.07, 0.28, 0.37, 0.61, 0.78], clap = [0.42, 0.40, 0.25, 0.21, 0.20], nDir = [2, 4, 3, 4, 4];
  const X = (v) => px0 + ((v - 0.05) / 0.5) * pw, Y = (v) => py0 + ph - v * ph;
  [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
    seg(s, px0, Y(v), px0 + pw, Y(v), { color: C.line, width: v === 0 ? 1 : 0.5 });
    T(s, r2(v), { x: px0 - 0.6, y: Y(v) - 0.13, w: 0.5, h: 0.26, fontSize: 11, color: C.text3, align: 'right', valign: 'middle' });
  });
  // preset bands
  [['BOLD', 0.2], ['BALANCED', 0.3], ['SUBTLE', 0.4]].forEach(([t, v]) => {
    s.addShape(pres.shapes.RECTANGLE, { x: X(v) - 0.28, y: py0, w: 0.56, h: ph, fill: { color: C.text, transparency: 94 }, line: { color: C.text, width: 0, transparency: 100 }, objectName: name(s, 'band') });
    T(s, t, { x: X(v) - 0.7, y: py0 - 0.36, w: 1.4, h: 0.26, fontFace: MONO, fontSize: 11, color: C.text2, align: 'center', charSpacing: 1 });
  });
  xs.forEach((v, i) => {
    T(s, r2(v), { x: X(v) - 0.4, y: py0 + ph + 0.08, w: 0.8, h: 0.26, fontSize: 12, color: C.text2, align: 'center' });
    T(s, `n=${nDir[i]}`, { x: X(v) - 0.4, y: py0 + ph + 0.32, w: 0.8, h: 0.22, fontSize: 10, color: C.text3, align: 'center' });
  });
  T(s, 'cover_noise_strength (0 = start from noise, 1 = start from the source)', { x: px0, y: py0 + ph + 0.58, w: pw, h: 0.28, fontSize: 12, color: C.text2, align: 'center' });
  const series = [[chroma, C.accent, 'Notes kept'], [clap, C.text, 'Sounds like the target']];
  for (const [vals, col] of series) {
    for (let i = 0; i < vals.length - 1; i++) seg(s, X(xs[i]), Y(vals[i]), X(xs[i + 1]), Y(vals[i + 1]), { color: col, width: 2.25 });
    vals.forEach((v, i) => dot(s, X(xs[i]), Y(v), 0.15, col, { line: { color: C.bg, width: 1.5 } }));
  }
  T(s, 'Notes kept (chroma)', { x: X(0.5) + 0.15, y: Y(0.78) - 0.15, w: 1.8, h: 0.3, fontSize: 13, bold: true, color: C.accent, valign: 'middle' });
  T(s, 'Sounds like the target (CLAP)', { x: X(0.5) + 0.15, y: Y(0.20) - 0.2, w: 1.6, h: 0.45, fontSize: 13, bold: true, color: C.text, valign: 'middle' });
  const x = 9.75, w = W - MX - x;
  card(s, x, 1.95, w, 1.85);
  label(s, 'THE DEFAULT: 0', x + 0.22, 2.1, w - 0.4, { color: C.ace });
  T(s, 'Notes kept 0.05 at every audio_cover_strength: an unrelated piece.', { x: x + 0.22, y: 2.45, w: w - 0.4, h: 1.2, fontSize: 15 });
  card(s, x, 3.95, w, 2.05);
  label(s, 'PRESETS, POP → METAL', x + 0.22, 4.1, w - 0.4);
  T(s, [
    { text: 'Notes kept', options: { bold: true, breakLine: true } },
    { text: '0.62 · 0.48 · 0.22', options: { breakLine: true, color: C.accent } },
    { text: 'Sounds like metal', options: { bold: true, breakLine: true } },
    { text: '0.04 · 0.25 · 0.65', options: { color: C.text } },
  ], { x: x + 0.22, y: 4.45, w: w - 0.4, h: 1.45, fontSize: 15, paraSpaceAfter: 2 });
  T(s, 'RTX 3080 · turbo · no LoRA · one seed per point · mean over n directions', { x, y: 6.15, w, h: 0.5, fontSize: 11, color: C.text3 });
}

// 12 · Comparison -----------------------------------------------------------------------------
{
  const s = slideOf('cmp', 'MS_CONTENT', 'Results', '11 · THREE MODELS, REAL RECORDINGS', 'On real recordings, MusicGen leads',
    'This is the comparison on real recordings: four GTZAN clips, each sent to the three other genres by every model, so twelve outputs per model. ' +
    'Horizontal: notes kept. Vertical: how much it sounds like the target genre, judged by CLAP. Top right would be perfect. ' +
    'Grey dots on the left are the real clips of each target genre: they sound right but are different pieces. The rings on the right edge are the unchanged inputs: all notes kept, wrong genre. ' +
    'The big rings are each model\'s average. All three keep about the same share of the notes, around 0.45, but MusicGen moves furthest toward the genre, 0.47, because it re-composes around the melody. Our VAE reaches 0.27 and ACE-Step with the team\'s settings 0.19. ' +
    'One caveat: one clip per direction, so this is illustrative, not a significance test.');
  const px0 = 1.6, pw = 5.75, py0 = 2.45, ph = 3.8;
  label(s, 'DOT = ONE OUTPUT · RING = MEAN OF 12 · COLOURS AS IN THE TABLE', MX, 1.95, 7.0);
  const X = (v) => px0 + v * pw, Y = (v) => py0 + ph - v * ph;
  [0, 0.25, 0.5, 0.75, 1].forEach((v) => {
    seg(s, px0, Y(v), px0 + pw, Y(v), { color: C.line, width: v === 0 ? 1 : 0.5 });
    T(s, r2(v), { x: px0 - 0.6, y: Y(v) - 0.13, w: 0.5, h: 0.26, fontSize: 11, color: C.text3, align: 'right', valign: 'middle' });
    T(s, r2(v), { x: X(v) - 0.35, y: py0 + ph + 0.08, w: 0.7, h: 0.24, fontSize: 11, color: C.text3, align: 'center' });
  });
  T(s, 'Notes kept (chroma similarity with the source) →', { x: px0, y: py0 + ph + 0.36, w: pw, h: 0.28, fontSize: 12, color: C.text2, align: 'center' });
  { const cx = px0 - 0.82, cy = py0 + ph / 2, lw2 = 3.6, lh = 0.28; // rotated about its centre
    T(s, 'Sounds like the target (CLAP) →', { x: cx - lw2 / 2, y: cy - lh / 2, w: lw2, h: lh, fontSize: 12, color: C.text2, rotate: 270, align: 'center', valign: 'middle' }); }
  const rows = metrics.rows;
  rows.filter((r) => r.model === 'reference').forEach((r) => dot(s, X(r.chroma), Y(r.clap_target), 0.11, C.neutral));
  rows.filter((r) => r.model === 'source').forEach((r) => ring(s, X(1), Y(r.clap_target), 0.13, C.neutral, 1));
  const models = [['vae', C.vae, 'VAE'], ['ace-step-lora', C.ace, 'ACE-Step + LoRA'], ['musicgen', C.mg, 'MusicGen']];
  for (const [m, col] of models) rows.filter((r) => r.model === m).forEach((r) => dot(s, X(r.chroma), Y(r.clap_target), 0.11, col));
  const sum = metrics.summary;
  for (const [m, col] of models) ring(s, X(sum[m].chroma), Y(sum[m].clap_target), 0.34, col, 2.5);
  T(s, 'real target-genre clips', { x: X(0.15), y: Y(0.66) - 0.12, w: 1.7, h: 0.24, fontSize: 11, color: C.text3, valign: 'middle' });
  T(s, 'unchanged inputs', { x: X(1) - 1.55, y: Y(0.1) - 0.45, w: 1.45, h: 0.24, fontSize: 11, color: C.text3, align: 'right' });
  // summary table
  const x = 8.05, w = W - MX - x;
  const hdr = (t, a = 'left') => ({ text: t, options: { bold: true, color: C.text3, fontFace: MONO, fontSize: 11, align: a, fill: { color: C.card2 } } });
  const row = (t, c, a, b, bold) => [
    { text: [{ text: '● ', options: { color: c } }, { text: t, options: { color: C.text, bold } }], options: { fontSize: 14 } },
    { text: r2(a), options: { align: 'right', color: C.text, fontSize: 14, bold } },
    { text: r2(b), options: { align: 'right', color: C.text, fontSize: 14, bold } },
  ];
  s.addTable([
    [hdr('MEAN OF 12'), hdr('NOTES', 'right'), hdr('GENRE', 'right')],
    row('Unchanged input', C.neutral, sum.source.chroma, sum.source.clap_target),
    row('Mindscape VAE', C.vae, sum.vae.chroma, sum.vae.clap_target),
    row('ACE-Step + LoRA', C.ace, sum['ace-step-lora'].chroma, sum['ace-step-lora'].clap_target),
    row('MusicGen', C.mg, sum.musicgen.chroma, sum.musicgen.clap_target, true),
    row('Real target clip', C.neutral, sum.reference.chroma, sum.reference.clap_target),
  ], { x, y: 2.0, w, colW: [w - 2.0, 1.0, 1.0], rowH: 0.46, fontFace: FONT, valign: 'middle', fill: { color: C.card }, border: { type: 'solid', pt: 0.75, color: C.line }, margin: [0, 0.12, 0, 0.12], objectName: 'cmp-table' });
  T(s, [
    { text: 'MusicGen re-composes around the melody: furthest toward the genre', options: { bullet: true, breakLine: true } },
    { text: 'Leaving metal is hard for every model', options: { bullet: true } },
  ], { x, y: 5.05, w, h: 1.1, fontSize: 14, color: C.text2, paraSpaceAfter: 6 });
  T(s, 'One 29 s GTZAN clip per direction · CLAP zero-shot judge · illustrative, not a significance test', { x, y: 6.2, w, h: 0.5, fontSize: 11, color: C.text3 });
}

// 13 · System ---------------------------------------------------------------------------------
{
  const s = slideOf('sys', 'MS_CONTENT', 'Product and ethics', '12 · THE PRODUCT', 'Everything runs from one static website',
    'The whole project is one static website on GitHub Pages, with no backend of our own required. ' +
    'Our VAE runs inside your browser: we exported it to ONNX and ported the audio processing to JavaScript, and checked it against PyTorch to a thousandth. Nothing you upload leaves your device for the VAE or the MIDI baseline. ' +
    'The two big models need a GPU, so by default the site calls their free public Hugging Face Spaces; or the team connects its own GPU server, for example a Colab notebook or one of our PCs, which runs the LoRA and every preset. The site always says where your clip goes before sending it. ' +
    'On the right is the Compare page we built for this presentation: the same four inputs, three models, next to a real clip of the target genre.');
  const lw = 6.15, y0 = 1.95;
  card(s, MX, y0, lw, 2.05);
  label(s, 'YOUR BROWSER · GITHUB PAGES', MX + 0.25, y0 + 0.17, lw - 0.4, { color: C.text2 });
  [['Mindscape VAE', 'ONNX Runtime Web + Griffin-Lim', C.vae], ['MIDI baseline', 'Basic Pitch + Magenta', C.neutral], ['Gallery', '4 inputs × 3 targets × 3 models', C.text3]].forEach(([a, b, c], i) => {
    const y = y0 + 0.6 + i * 0.45;
    dot(s, MX + 0.36, y + 0.15, 0.14, c, { line: { color: c, width: 0.5 } });
    T(s, a, { x: MX + 0.6, y, w: 2.1, h: 0.3, fontSize: 15, bold: true, valign: 'middle' });
    T(s, b, { x: MX + 2.65, y, w: lw - 2.85, h: 0.3, fontSize: 13, color: C.text2, valign: 'middle' });
  });
  const by = y0 + 2.6, bw = (lw - 0.3) / 2;
  arrow(s, MX + bw / 2, y0 + 2.05, MX + bw / 2, by);
  arrow(s, MX + bw + 0.3 + bw / 2, y0 + 2.05, MX + bw + 0.3 + bw / 2, by);
  T(s, 'only when you press Transform', { x: MX + bw / 2 + 0.12, y: y0 + 2.17, w: 3.2, h: 0.28, fontSize: 11, color: C.text3 });
  [['HUGGING FACE SPACES', 'Free, daily GPU quota', 'ACE-Step (base), MusicGen'], ['TEAM GPU SERVER', 'Colab or a team PC', 'ACE-Step + LoRA, MusicGen, VAE']].forEach(([k, a, b], i) => {
    const x = MX + i * (bw + 0.3);
    card(s, x, by, bw, 1.55);
    label(s, k, x + 0.22, by + 0.17, bw - 0.35, { color: C.text2 });
    T(s, a, { x: x + 0.22, y: by + 0.5, w: bw - 0.35, h: 0.3, fontSize: 15, bold: true });
    T(s, b, { x: x + 0.22, y: by + 0.86, w: bw - 0.35, h: 0.55, fontSize: 13, color: C.text2 });
  });
  T(s, 'JS vs PyTorch: mel error 7e-4 · 91 unit tests · checks on every pull request', { x: MX, y: 6.3, w: lw, h: 0.3, fontSize: 12, color: C.text3 });
  const ix = MX + lw + 0.45, iw = W - MX - ix, ih = iw / 1.6;
  s.addImage({ path: path.join(ASSETS, 'compare.jpg'), x: ix, y: y0, w: iw, h: ih, altText: 'The Compare page: for each source clip and target genre, the real target clip next to the outputs of the VAE, ACE-Step and MusicGen, with notes-kept and sounds-like scores.', objectName: 'sys-compare' });
  s.addShape(pres.shapes.RECTANGLE, { x: ix, y: y0, w: iw, h: ih, fill: { color: C.bg, transparency: 100 }, line: { color: C.line, width: 0.75 }, objectName: 'sys-frame' });
  T(s, 'Compare page: same inputs, three models, next to a real clip of the target genre', { x: ix, y: y0 + ih + 0.12, w: iw, h: 0.5, fontSize: 12, color: C.text3 });
}

// 14 · Ethics ---------------------------------------------------------------------------------
{
  const s = slideOf('eth', 'MS_CONTENT', 'Product and ethics', '13 · ETHICS', 'Ethics: what we did, and what remains',
    'Six risks, and for each what we did and what is still open. ' +
    'Copyright: much of the training data are arrangements of copyrighted songs, so they are used for training only and never published; the eight GTZAN excerpts on the site are credited, for teaching and research, with takedown on request. ' +
    'Imitation: we target broad genres, never artists, and there are no voice models, though the free-text prompt could still name an artist. ' +
    'Disclosure: every output file is named after the model and genre that made it; an audio watermark is future work. ' +
    'Privacy: two models run on your device; the other two upload only when you press Transform, and the site tells you where. ' +
    'Bias: four Western genres and a Western-centric judge, so our results say little about other music. And licences: MusicGen\'s weights are non-commercial, so the project stays non-commercial.');
  const items = [
    ['Copyright', 'Copyrighted MIDI for training only, never published; GTZAN excerpts credited', 'Training on copyrighted data stays a grey zone'],
    ['Imitation & consent', 'Targets are genres, not artists; no voice models', 'The free-text prompt can name an artist'],
    ['Disclosure', 'Every output named after its model and genre', 'No audio watermark yet'],
    ['Privacy', 'VAE and MIDI run on-device; others upload only on Transform', 'Third-party Space policies apply'],
    ['Bias', 'Limits stated next to every result', 'Four Western genres; genre stereotypes'],
    ['Licences', 'MusicGen weights CC BY-NC: non-commercial only', 'Commercial use needs other weights'],
  ];
  const gw = (CW - 2 * 0.3) / 3, gh = 2.2;
  items.forEach(([t, did, rem], i) => {
    const x = MX + (i % 3) * (gw + 0.3), y = 1.95 + Math.floor(i / 3) * (gh + 0.3);
    card(s, x, y, gw, gh);
    T(s, String(i + 1).padStart(2, '0'), { x: x + 0.25, y: y + 0.2, w: 0.5, h: 0.3, fontFace: MONO, fontSize: 12, color: C.accent, valign: 'middle' });
    T(s, t, { x: x + 0.75, y: y + 0.18, w: gw - 0.95, h: 0.34, fontSize: 17, bold: true, valign: 'middle' });
    T(s, [{ text: 'Did  ', options: { color: C.accent, bold: true } }, { text: did, options: { color: C.text } }], { x: x + 0.25, y: y + 0.66, w: gw - 0.45, h: 0.8, fontSize: 14 });
    T(s, [{ text: 'Open  ', options: { color: C.jazz, bold: true } }, { text: rem, options: { color: C.text2 } }], { x: x + 0.25, y: y + 1.45, w: gw - 0.45, h: 0.66, fontSize: 14 });
  });
}

// 15 · Learnings ------------------------------------------------------------------------------
{
  const s = slideOf('learn', 'MS_CONTENT', 'Wrap-up', '14 · TAKEAWAYS', 'What we learned',
    'Three lessons. First, genre transfer is a trade-off, and you have to measure both sides: a model that only scores "sounds like jazz" may simply have ignored your song. ' +
    'Second, and this surprised us: two of our three models were silently not doing transfer at some point. ACE-Step\'s default started from pure noise, and a library update made MusicGen ignore the melody and the text. Both produced convincing music. We only caught it because we measured notes kept on every output. ' +
    'Third, building our own model taught us what style means inside a network: we had to force timbre out of the content code and add training pairs before it changed instruments instead of copying. ' +
    'Next: a blind listening test, a proper LoRA versus no-LoRA comparison at equal settings, a sharper decoder trained on real recordings, more clips per direction, and an audio watermark.');
  const lw = 7.3;
  const lessons = [
    ['Measure both sides', 'Genre transfer is a trade-off: "sounds like jazz" alone can mean the song was ignored.'],
    ['Defaults can switch transfer off', 'ACE-Step\'s default started from noise; a library bug made MusicGen ignore the melody. Both still sounded convincing.'],
    ['Style is something you design', 'Pooling, FiLM and training pairs made our VAE change instruments instead of copying.'],
  ];
  lessons.forEach(([a, b], i) => {
    const y = 1.95 + i * 1.55;
    T(s, String(i + 1), { x: MX, y: y - 0.05, w: 0.7, h: 0.8, fontSize: 44, bold: true, color: C.accent });
    T(s, a, { x: MX + 0.85, y, w: lw - 0.85, h: 0.4, fontSize: 20, bold: true });
    T(s, b, { x: MX + 0.85, y: y + 0.45, w: lw - 0.85, h: 0.85, fontSize: 15, color: C.text2 });
  });
  const x = MX + lw + 0.45, w = CW - lw - 0.45;
  card(s, x, 1.95, w, 4.0);
  label(s, 'NEXT STEPS', x + 0.3, 2.2, w - 0.5);
  T(s, [
    { text: 'Blind listening test with real listeners', options: { bullet: true, breakLine: true } },
    { text: 'LoRA vs no LoRA at identical settings', options: { bullet: true, breakLine: true } },
    { text: 'Sharper decoder, trained on real recordings', options: { bullet: true, breakLine: true } },
    { text: 'More clips per direction', options: { bullet: true, breakLine: true } },
    { text: 'Audio watermark on every output', options: { bullet: true } },
  ], { x: x + 0.3, y: 2.6, w: w - 0.55, h: 3.15, fontSize: 16, paraSpaceAfter: 12 });
}

// 16 · Closing --------------------------------------------------------------------------------
async function closing() {
  const s = slideOf('end', 'MS_COVER', 'Wrap-up', null, null,
    'That is Mindscape. The site is live: scan the code, upload your own clip, and hear it in another genre. Everything we showed is documented in the report and the repository. Thank you, and we are happy to take questions.');
  s.addText('THANK YOU', { placeholder: 'kicker' });
  s.addText('Try it yourself', { placeholder: 'title' });
  s.addText('Upload a clip, pick a genre, hear all three models.', { placeholder: 'subtitle' });
  T(s, SITE_URL.replace('https://', ''), { x: MX, y: 4.5, w: 7.0, h: 0.4, fontFace: MONO, fontSize: 16, color: C.accent });
  T(s, 'Questions?', { x: MX, y: 5.45, w: 6, h: 0.6, fontSize: 28, bold: true });
  T(s, 'Report: docs/REPORT.md · Code: github.com/dvelascoherruzo/Mindscape-genre-transfer', { x: MX, y: 6.35, w: 7.2, h: 0.3, fontSize: 12, color: C.text3 });
  const qr = await QRCode.toDataURL(SITE_URL, { margin: 1, width: 800, color: { dark: '0A0C0BFF', light: 'F2F3F2FF' }, errorCorrectionLevel: 'M' });
  card(s, 8.55, 1.5, 4.2, 4.65, C.card);
  s.addImage({ data: qr, x: 8.9, y: 1.85, w: 3.5, h: 3.5, altText: 'QR code linking to the Mindscape website.', objectName: 'end-qr' });
  T(s, 'Scan to open the site', { x: 8.55, y: 5.5, w: 4.2, h: 0.4, fontSize: 14, color: C.text2, align: 'center' });
}

(async () => {
  await closing();
  await pres.writeFile({ fileName: OUT });
  // Optional: write the palette into the deck's theme so PowerPoint's colour pickers offer it.
  // Needs the apply_theme.js helper from the pptx skill (APPLY_THEME=<path>); colours on the slides don't depend on it.
  if (process.env.APPLY_THEME) {
    const { applyTheme } = require(process.env.APPLY_THEME);
    await applyTheme(OUT, {
      name: 'Mindscape', headFontFace: FONT, bodyFontFace: FONT,
      colors: { dk1: C.text, lt1: C.bg, dk2: C.text2, lt2: C.card, accent1: C.accent, accent2: C.vae, accent3: C.ace, accent4: C.mg, accent5: C.jazz, accent6: C.metal, hlink: C.accent, folHlink: C.text2 },
    });
  }
  const md = ['# Mindscape presentation: speaker notes', '',
    'Generated by `build_deck.js` together with `Mindscape_presentation.pptx`. Canva may not import PowerPoint speaker notes, so they are kept here too.', ''];
  notes.forEach(([t, n], i) => { md.push(`## ${i + 1}. ${t === 'cover' ? 'Mindscape (title)' : t === 'end' ? 'Try it yourself (closing)' : t}`, '', n, ''); });
  fs.writeFileSync(path.join(HERE, 'SPEAKER_NOTES.md'), md.join('\n'), 'utf8');
  console.log('wrote', OUT, 'and SPEAKER_NOTES.md,', notes.length, 'slides');
})().catch((e) => { console.error(e); process.exit(1); });
