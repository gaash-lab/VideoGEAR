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
  authors: [
    { name: 'Malik Tafheem Ul Islam', marks: '1*' },
    { name: 'Iram Naseer', marks: '1*' },
    { name: 'Tajamul Ashraf', marks: '1,2' },
    { name: 'Janibul Bashir', marks: '1' },
  ],
  notes: [{ mark: '*', label: 'Equal contribution' }],
  affiliations: [
    { mark: '1', label: 'Gaash Research Lab, National Institute of Technology Srinagar, India' },
    { mark: '2', label: 'Johns Hopkins University, USA' },
  ],
  teaserCaption:
    'One item for each of the six task families, each under a different law. Each card shows the inputs (film border: ' +
    'source video; plain frame: reference image), the prompt and the expected result. Commutativity and ' +
    'Non-commutativity items run as two independent calls, Path A and Path B, that differ only in the order of the ' +
    'operations; the other four laws use a single call with the whole request. Quotes are verbatim.',
};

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
  { value: '1,080', label: 'human-curated items' },
  { value: '36', label: 'task–law cells of 30 items' },
  { value: '1,440', label: 'calls for a model that covers every task' },
  { value: '1,374', label: 'media files: 540 source videos, 834 reference images' },
];

export const curation = [
  { stage: 'Collect', text: 'For each asset slot, the curators search four open providers (Pexels, Pixabay, ' +
      'Openverse, Wikimedia Commons) and pick one of six candidates on a board, or reject the board.' },
  { stage: 'Construct', text: 'A curator writes the prompt of each path, the expected success and the asset roles: ' +
      'about 12 curator hours for each batch of 36 items.' },
  { stage: 'Verify', text: 'Both curators check each item against its media for six defects, then a second pass ' +
      'under eight rules; each curator confirms every final item, bound to the SHA-256 hashes of prompt and media.' },
  { stage: 'Validate', text: 'Curation code checks the whole set: 36 cells × 30 items, no asset used twice, every ' +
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
  { value: '10.8%', text: 'of a weighted sample passes by human raters; no law beyond Identity exceeds 6.4%.' },
  { value: 'Visual quality is high (0.713)', text: 'while operation accuracy is low (0.252).' },
  { value: '~94%', text: 'of rated two-step paths fail first at the start or the first step, before the law is tested.' },
  { value: '44%', text: 'of a 72-item subset passes for the closed Gemini Omni 1.2 Flash by the judge (95% CI: 33–56%).' },
];

export const figures = {
  statistics: {
    src: 'figures/statistics.webp',
    alt: 'Statistics of VideoGEAR: structure, operation kinds and batch themes',
    caption: '(a) Structure: each task family is crossed with all six laws, giving 36 task–law pairs of 30 items. ' +
      '(b) Share of each kind of requested operation among the 300 operations of a task family (Identity items ' +
      'request none), for generation (top) and editing (bottom). (c) The 30 batch themes in five groups; each theme ' +
      'gives one item per task–law cell.',
  },
  chain: {
    src: 'figures/chain_breaks.webp',
    alt: 'Where the chain breaks: two-step paths by the first question that fails',
    caption: 'Where the chain breaks, by the judge: each task’s two-step paths by the first question that ' +
      'fails (Passes: none fails), in percent; the right column counts the paths.',
  },
  examples: {
    src: 'figures/examples.webp',
    alt: 'One item per task, run by two models, with the judge’s verdict',
    caption: 'One item per task, run by two models, with the judge’s verdict: the first, middle and last frame ' +
      'of each model’s video and the checks behind the verdict. All videos are the models’ actual outputs ' +
      'and all verdicts come from the judge’s actual answers; we chose the items and models by hand, so they are ' +
      'examples, not a random sample.',
  },
};
