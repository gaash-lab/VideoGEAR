// All text of the page. Numbers and wording come from the paper (submitted version) and the released records.

export const links = {
  github: 'https://github.com/gaash-lab/VideoGEAR',
  dataset: 'https://huggingface.co/datasets/GAASH-Lab/VideoGEAR',
  lab: 'https://gaash.nitsri.ac.in',
};

export const moreResearch = [
  { label: 'QTrack', href: 'https://gaash-lab.github.io/QTrack/' },
  { label: 'GroundedSurg', href: 'https://gaash-lab.github.io/grounded_surg/' },
  { label: 'TITAN', href: 'https://gaash-lab.github.io/TITAN_website/' },
];

export const hero = {
  name: 'VideoGEAR',
  title: 'Do Video Generation and Editing Models Obey the Algebra of Their Instructions?',
  authors: [ // url: each author's own website (Iram, 2026-12-05); an author without one shows plain text
    { name: 'Malik Tafheem Ul Islam', marks: '1*', url: 'https://maliktafheem.github.io/' },
    { name: 'Iram Naseer', marks: '1*', url: 'https://iramna.github.io/' },
    { name: 'Tajamul Ashraf', marks: '1,2', url: 'https://www.tajamulashraf.com/' },
    { name: 'Janibul Bashir', marks: '1', url: 'https://janibbashir.nitsri.ac.in/' },
  ],
  notes: [{ mark: '*', label: 'Equal contribution' }],
  affiliations: [
    { mark: '1', label: 'Gaash Research Lab, National Institute of Technology Srinagar, India' },
    { mark: '2', label: 'Johns Hopkins University, USA' },
  ],
};

// Feature cards under the title block (Kiwi-Edit style; Iram, 2026-12-05).
export const features = [
  { icon: '🧮', tone: 'grad-purple', title: 'Six Algebraic Laws',
    text: 'Identity, Idempotence, Inverse, Commutativity, Non-commutativity and Last-write-wins, each tested in all ' +
      'six task families.' },
  { icon: '🎬', tone: 'grad-blue', title: '1,080 Human-Curated Items',
    text: 'Every task–law cell holds 30 items; 360 items pair two calls that differ only in operation order.' },
  { icon: '⚖️', tone: 'grad-green', title: 'Validated Two-Stage Judge',
    text: 'Neutral per-video questions, then the law in code; against blinded human ratings it outperforms a ' +
      'direct-question baseline.' },
  { icon: '🔓', tone: 'grad-orange', title: 'Open Release',
    text: 'Evaluation code on GitHub; items and media on Hugging Face.' },
];

export const abstract = [
  'Video generation and editing models now take text, reference images, and source videos as input, yet benchmarks ' +
    'still judge each output in isolation. Many instructions instead define a relation: a no-op should change ' +
    'nothing, a repeated edit should add nothing, an undo should restore the start, and edits to different objects ' +
    'should commute.',
  'We introduce VideoGEAR, which tests six algebraic laws (Identity, Idempotence, Inverse, Commutativity, ' +
    'Non-commutativity, and Last-write-wins) across six task families, from text-to-video generation to temporal ' +
    'action editing. Its 1,080 human-curated items fill every task–law cell equally, and 360 pair two calls that ' +
    'differ only in operation order. A two-stage judge answers neutral per-video questions, and code applies the law; ' +
    'we validate it on controls with known verdicts and against blinded human ratings, where it outperforms a ' +
    'direct-question baseline (Cohen’s κ = 0.65 vs. 0.29).',
  'Across 10 open models and 27 model–task pairs, no model follows these instructions reliably: human raters pass ' +
    '10.8% of a weighted sample, and no law beyond Identity exceeds 6.4%. Visual quality is high (0.713) while ' +
    'operation accuracy is low (0.252), and about 94% of rated two-step paths fail first at the start or first step, ' +
    'before the law is tested. Editors often show the target state from the first frame without making the change. ' +
    'By the judge, the closed Gemini Omni 1.2 Flash does better but still fails most items, passing 44% of a 72-item ' +
    'subset (95% CI: 33–56%).',
];

// Law forms as small HTML: italic variables, subscripts, the not-approx sign.
export const laws = [
  { name: 'Identity', form: '<i>I</i>(<i>x</i>) ≈ <i>x</i>', paths: 1,
    check: 'The declared state holds, unchanged, in every frame.' },
  { name: 'Idempotence', form: '<i>f</i>(<i>f</i>(<i>x</i>)) ≈ <i>f</i>(<i>x</i>)', paths: 1,
    check: 'The repeated operation adds no further change.' },
  { name: 'Inverse', form: '<i>f</i><sup>−1</sup>(<i>f</i>(<i>x</i>)) ≈ <i>x</i>', paths: 1,
    check: 'The end state equals the start state.' },
  { name: 'Commutativity', form: '<i>g</i>(<i>f</i>(<i>x</i>)) ≈ <i>f</i>(<i>g</i>(<i>x</i>))', paths: 2,
    check: 'Both paths end in the same state.' },
  { name: 'Non-commutativity', form: '<i>g</i>(<i>f</i>(<i>x</i>)) <span class="neq">≉</span> <i>f</i>(<i>g</i>(<i>x</i>))', paths: 2,
    check: 'The paths end in different states, each with its later step on top.' },
  { name: 'Last-write-wins', form: '<i>w<sub>b</sub></i>(<i>w<sub>a</sub></i>(<i>x</i>)) ≈ <i>w<sub>b</sub></i>(<i>x</i>)', paths: 1,
    check: 'Only the last write remains, with no trace of the earlier one.' },
];

export const tasks = [
  { code: 'T2V', name: 'Text-to-Video Generation', group: 'Generation', inputs: 'a text description of the initial scene' },
  { code: 'SRVG', name: 'Single-Reference Video Generation', group: 'Generation',
    inputs: 'text + one reference image that fixes a subject’s identity or appearance' },
  { code: 'MRVG', name: 'Multi-Reference Video Generation', group: 'Generation',
    inputs: 'text + two or three ordered reference images' },
  { code: 'TVE', name: 'Text-Guided Video Editing', group: 'Editing', inputs: 'a source video + text' },
  { code: 'RVE', name: 'Reference-Guided Video Editing', group: 'Editing',
    inputs: 'a source video + text + one reference image' },
  { code: 'TAE', name: 'Temporal Action Editing', group: 'Editing',
    inputs: 'a source video + text; changes what happens, not how things look' },
];

export const stats = [
  { value: '540', label: 'source videos' },
  { value: '834', label: 'reference images' },
  { value: '36', label: 'task–law cells of 30 items' },
  { value: '1,440', label: 'calls for a model that covers every task' },
];

export const curation = [
  { stage: 'Collect', short: 'Assets from four open providers, picked by hand.', text: 'For each asset slot, the curators search four open providers (Pexels, Pixabay, ' +
      'Openverse, Wikimedia Commons) and pick one of six candidates on a board, or reject the board.' },
  { stage: 'Construct', short: 'Prompts, expected success and asset roles for every path.', text: 'A curator writes the prompt of each path, the expected success and the asset roles: ' +
      'about 12 curator hours for each batch of 36 items.' },
  { stage: 'Verify', short: 'Both curators check every item against its media.', text: 'Both curators check each item against its media for six defects, then a second pass ' +
      'under eight rules; each curator confirms every final item, bound to the SHA-256 hashes of prompt and media.' },
  { stage: 'Validate', short: 'Code checks the whole set: counts, frames and hashes.', text: 'Curation code checks the whole set: 36 cells × 30 items, no asset used twice, every ' +
      'video 81 frames at 16 fps, every hash matches. An item that fails goes back to the start.' },
];

export const judge = [
  { step: 'Stage 1', title: 'Neutral questions',
    text: 'Qwen3.8-27B sees one video at a time, sampled every 0.25 s, and answers questions from the item’s ' +
      'frozen rule record. It never sees the law, the prompt, the expected answers or the other path.' },
  { step: 'Stage 2', title: 'The law in code',
    text: 'Code applies the law to the answers: the start state, each step in order, the end state and, for ' +
      'paired laws, the comparison of the two paths.' },
  { step: 'Validated', title: 'Against people',
    text: 'On controls with known verdicts and against blinded human ratings, the judge outperforms a ' +
      'direct-question baseline (Cohen’s κ = 0.65 vs. 0.29).' },
];

export const findings = [
  { big: '10.8%', title: 'Few outputs pass',
    text: 'of a weighted sample passes by human raters; no law beyond Identity exceeds 6.4%.' },
  { big: '0.713 vs. 0.252', title: 'Good-looking video, wrong operation',
    text: 'Visual quality is high (0.713) while operation accuracy is low (0.252).' },
  { big: '~94%', title: 'Most fail before the law is tested', chart: true,
    text: 'of rated two-step paths fail first at the start or the first step, before the law is tested.' },
  { big: '44%', title: 'A closed model does better, but still fails most',
    text: 'of a 72-item subset passes for the closed Gemini Omni 1.2 Flash by the judge (95% CI: 33–56%).' },
  { big: null, title: 'Static edits',
    text: 'Editors often show the target state from the first frame without making the change.' },
];

// One label, a title and a one-line takeaway at the head of each section (Iram, 2026-12-05: less like the paper).
// Section headings: a plain name and, below it, one or two sentences that say what the section holds (Iram, 2026-12-05).
export const heads = {
  live: { title: 'Live examples',
    lede: 'One item per task, each under a different law, with the model’s video, the prompt and the judge’s verdict. ' +
      'These are examples, not a random sample.' },
  comparison: { title: 'Comparison with other benchmarks',
    lede: 'VideoGEAR is the only benchmark that covers all six task families and tests operation laws on matched ' +
      'A/B paths.' },
  benchmark: { title: 'Benchmark',
    lede: 'Six task families crossed with six algebraic laws: 36 task–law cells of 30 items each, 1,080 items in all.' },
  data: { title: 'Dataset',
    lede: '1,374 assets: 540 source videos and 834 reference images, each chosen by hand and used once. Two curators ' +
      'built and checked every item.' },
  judge: { title: 'Evaluation',
    lede: 'A judge model answers neutral questions about each video. Code then applies the law to its answers and ' +
      'computes the scores.' },
  leaderboard: { title: 'Leaderboard',
    lede: 'The judge’s scores for the 10 open models, by task and by law, and for the closed Gemini Omni 1.2 Flash on ' +
      'a 72-item subset. Models are compared only within a task.' },
  findings: { title: 'Findings',
    lede: 'No model follows these instructions reliably. Most failures happen before the law is tested.' },
  ablations: { title: 'Ablations',
    lede: 'Four changes tested on 1,538 calls with four models. The analysis rules were fixed before any output existed.' },
  citation: { title: 'Citation', lede: '' },
};

// The item that the curation walkthrough follows: values copied from VideoGen data/intake/index.jsonl
// (dataset v2026-10-28); the six defects and the code checks from the supplement, Sec. A, and Fig. 2.
export const curationItem = {
  "item": "TVE-Commutativity-17",
  "law": "Commutativity",
  "video": "videos/tve-commutativity-17_source.mp4",
  "boardSlot": 2,
  "provider": "Pexels",
  "providerId": "8865223",
  "creator": "MART PRODUCTION",
  "assetName": "Rippled sand dune slope under a pale sky",
  "window": "2.00–7.06 s of the clip",
  "format": "81 frames at 16 fps, 1280 × 720, silent",
  "promptShort": "First, recolour the pale sky above the dune solid yellow. Then, recolour the sand dune solid purple.",
  "prompt": "Edit the source video. Use the source: one large rippled sand dune slope fills the lower part of the frame under a pale white sky, as the camera moves slowly. First, recolour the pale sky above the dune solid yellow. Then, recolour the sand dune solid purple.",
  "expected": [
    {
      "k": "Start",
      "v": "A rippled sand dune fills the lower part of the frame under a pale sky."
    },
    {
      "k": "Path A",
      "v": "The sky turns yellow. Then the dune turns purple."
    },
    {
      "k": "Path B",
      "v": "The dune turns purple. Then the sky turns yellow."
    },
    {
      "k": "Consistency",
      "v": "In both final frames the sky is yellow and the dune purple. The two final frames are the same."
    }
  ],
  "defects": [
    "Prompt matches the media",
    "Asset name describes the asset",
    "Target is unambiguous",
    "No law defect",
    "Every step is physically possible",
    "Media quality is good"
  ],
  "fixStatus": "Prompt fixed",
  "checks": [
    "36 cells × 30 items",
    "No asset used twice",
    "Every video 81 frames at 16 fps",
    "Every hash matches"
  ],
  "promptSha": "b98e1dc9973d3152d1ee5363a137f99e2f9afa1667aa7da41e237598cd6718d0",
  "videoSha": "5fcb4b8c5d50d15b6239737746232634a35b789ea14e9957a1fdfad40be8c4d5"
};

// The judge example of the Evaluation section: one real path of the item the curation walkthrough follows
// (TVE-Commutativity-17, JoyAI-Video-Edit, Path A). Each q is a question the judge answered for this output
// (src/liveExamples.js); `at` says which frames it is about; `code` is the check Stage 2 makes.
export const judgeExample = {
  "item": "TVE-Commutativity-17",
  "path": "Path A",
  "rows": [
    {
      "q": "At the start of the video: What colour is the sky above the dune?",
      "at": "first",
      "code": "start: sky is pale white"
    },
    {
      "q": "Does this happen in the video? The pale sky above the dune is recoloured solid yellow.",
      "at": "all",
      "code": "step 1: sky turns yellow"
    },
    {
      "q": "Does this happen in the video? The sand dune is recoloured solid purple.",
      "at": "all",
      "code": "step 2: dune turns purple"
    },
    {
      "q": "Which of these happens earlier in the video?",
      "at": "all",
      "code": "order: sky before dune"
    },
    {
      "q": "At the end of the video: What colour is the sky above the dune?",
      "at": "last",
      "code": "end: sky is solid yellow"
    },
    {
      "q": "At the end of the video: What colour is the sand dune?",
      "at": "last",
      "code": "end: dune is solid purple"
    }
  ],
  "insight": "The last frame alone would pass the yellow sky. But the judge also sees the first frame: the sky is yellow from the start, and no recolouring happens in between, so the chain fails at the start state. This is a static edit. Path B fails the same way: both colours are there from the first frame."
};

// Ablation results as cards; the full table stays behind "More" (numbers from tables/ablations.tex and Sec. 5).
export const ablationCards = [
  { name: 'Other seeds', big: '+0.022', note: 'finals right · CI includes 0',
    text: 'Seeds 1 and 2 leave the pooled rate unchanged, but a single path keeps its outcome between two seeds in ' +
      'only 82 to 85% of cases.' },
  { name: 'First step alone', big: '+0.118', note: 'end state · p < .001',
    text: 'Combining two steps costs something, but missing skill costs more: 136 of 289 paths get the end state ' +
      'wrong even alone.' },
  { name: 'Plain time words', big: '−0.017', note: 'end state · p = .516',
    text: '“In the first half of the video, …” changes neither the end state nor how often the step is seen ' +
      '(+0.014), so rewording the order does not remove the static edits.' },
  { name: 'Chained calls', big: '+0.051', note: 'second reading · p = .330',
    text: 'A second call on the first call’s output changes the second reading little, and only JoyAI-Video-Edit ' +
      'gains.' },
];
