import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import {
  links, moreResearch, hero, features, abstract, laws, tasks, stats, curation, judge, findings, heads,
  ablationCards, judgeExample, curationItem,
} from './content';
import { leaderboard } from './leaderboard';
import { paperTables } from './paperTables';
import { liveExamples } from './liveExamples';
import { judgeFrames } from './judgeFrames';

const ext = { target: '_blank', rel: 'noopener noreferrer' };

const icons = {
  paper: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" /><path d="M14 2v6h6M8 13h8M8 17h8" /></svg>,
  github: <svg viewBox="0 0 16 16" aria-hidden="true" className="fill"><path d="M8 0C3.58 0 0 3.58 0 8c0 3.54 2.29 6.53 5.47 7.59.4.07.55-.17.55-.38 0-.19-.01-.82-.01-1.49-2.01.37-2.53-.49-2.69-.94-.09-.23-.48-.94-.82-1.13-.28-.15-.68-.52-.01-.53.63-.01 1.08.58 1.23.82.72 1.21 1.87.87 2.33.66.07-.52.28-.87.51-1.07-1.78-.2-3.64-.89-3.64-3.95 0-.87.31-1.59.82-2.15-.08-.2-.36-1.02.08-2.12 0 0 .67-.21 2.2.82.64-.18 1.32-.27 2-.27.68 0 1.36.09 2 .27 1.53-1.04 2.2-.82 2.2-.82.44 1.1.16 1.92.08 2.12.51.56.82 1.27.82 2.15 0 3.07-1.87 3.75-3.65 3.95.29.25.54.73.54 1.48 0 1.07-.01 1.93-.01 2.2 0 .21.15.46.55.38A8.01 8.01 0 0 0 16 8c0-4.42-3.58-8-8-8z" /></svg>,
  data: <svg viewBox="0 0 24 24" aria-hidden="true"><ellipse cx="12" cy="5" rx="8" ry="3" /><path d="M4 5v14c0 1.66 3.58 3 8 3s8-1.34 8-3V5M4 12c0 1.66 3.58 3 8 3s8-1.34 8-3" /></svg>,
  board: <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 3h18v18H3zM3 9h18M3 15h18M9 3v18" /></svg>,
};

function Header() {
  return (
    <header className="topbar">
      <div className="topbar-inner">
        <a className="lab" href={links.lab} {...ext}>
          <img src="icon.png" alt="" width="26" height="26" />
          <span>Gaash Research Lab</span>
        </a>
        <nav aria-label="Sections">
          <a href="#live">Live Examples</a>
          <a href="#benchmark">Benchmark</a>
          <a href="#leaderboard">Leaderboard</a>
          <a href="#findings">Findings</a>
          <details className="more">
            <summary>More Research</summary>
            <div className="more-menu">
              {moreResearch.map(r => <a key={r.label} href={r.href} {...ext}>{r.label}</a>)}
            </div>
          </details>
          <a className="gh" href={links.github} {...ext} aria-label="GitHub">{icons.github}</a>
        </nav>
      </div>
    </header>
  );
}

function Hero() {
  return (
    <>
    <section className="hero-band">
     <div className="hero">
      <h1><span className="gear" aria-hidden="true">⚙️</span><span className="name">{hero.name}</span>: {hero.title}</h1>
      <p className="authors">
        {hero.authors.map((a, k) => (
          <span key={a.name}>{a.name}<sup>{a.marks}</sup>{k < hero.authors.length - 1 ? ', ' : ''}</span>
        ))}
      </p>
      <p className="affil">
        {hero.affiliations.map(a => <span key={a.mark}><sup>{a.mark}</sup>{a.label}</span>)}
      </p>
      <p className="affil note">{hero.notes.map(n => <span key={n.mark}><sup>{n.mark}</sup>{n.label}</span>)}</p>
      <a className="lab-logo" href={links.lab} {...ext}>
        <img src="icon.png" alt="" width="46" height="46" />
        <span><b>Gaash Research Lab</b><small>National Institute of Technology Srinagar</small></span>
      </a>
      <div className="buttons">
        <span className="btn off" title="Added when the paper is public">{icons.paper}Paper (coming soon)</span>
        <a className="btn" href={links.github} {...ext}>{icons.github}Code</a>
        <a className="btn" href={links.dataset} {...ext}>{icons.data}Dataset</a>
        <a className="btn" href="#leaderboard">{icons.board}Leaderboard</a>
      </div>
     </div>
    </section>
    </>
  );
}

function Overview() {
  return (
    <section className="hero-after">
      <div className="feature-cards">
        {features.map(f => (
          <div key={f.title} className={`feature-card ${f.tone}`}>
            <span className="card-icon" aria-hidden="true">{f.icon}</span>
            <h3>{f.title}</h3>
            <p>{f.text}</p>
          </div>
        ))}
      </div>
      <More label="Read the abstract" className="abstract">
        {abstract.map(p => <p key={p.slice(0, 24)}>{p}</p>)}
      </More>
    </section>
  );
}

// Details that the reader opens on demand, so the page does not read like the paper (Iram, 2026-12-05).
function More({ label = 'More', className, children }) {
  return (
    <details className={`reveal${className ? ` ${className}` : ''}`}>
      <summary>{label}<span aria-hidden="true"> ›</span></summary>
      <div className="reveal-body">{children}</div>
    </details>
  );
}

// Section head: a small label and the title on the left, a one-line takeaway on the right.
function Section({ id, head, band, children }) {
  return (
    <section id={id} className={`section${band ? ' band' : ''}`}>
      <div className="container">
        <div className="sec-head">
          <div>
            <p className="kicker">{head.kicker}</p>
            <h2>{head.title}</h2>
          </div>
          {head.lede && <p className="lede">{head.lede}</p>}
        </div>
        {children}
      </div>
    </section>
  );
}

function Num({ c }) {
  return <span className={c.best ? 'best' : undefined}>{c.v}<small> ± {c.ci}</small></span>;
}

function Leaderboard() {
  const [active, setActive] = useState(leaderboard[0].code);
  const task = leaderboard.find(t => t.code === active);
  return (
    <>
      <div className="tabs" role="tablist" aria-label="Task">
        {leaderboard.map(t => (
          <button key={t.code} role="tab" aria-selected={t.code === active}
            className={t.code === active ? 'on' : ''} onClick={() => setActive(t.code)}>{t.code}</button>
        ))}
      </div>
      <p className="table-title">{task.name}</p>
      <div className="table-wrap">
        <table>
          <thead>
            <tr><th>Model</th><th>Rank</th><th>Law</th><th>Operation</th><th>Overall</th><th>Success</th></tr>
          </thead>
          <tbody>
            {task.rows.map(r => (
              <tr key={r.model}>
                <td className="model">{r.model}</td>
                <td className="num">{r.rank}</td>
                <td className="num"><Num c={r.law} /></td>
                <td className="num"><Num c={r.operation} /></td>
                <td className="num"><Num c={r.overall} /></td>
                <td className="num"><Num c={r.success} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <More label="About this table">
      <p className="small">
        The judge&rsquo;s ranking within each task by Overall (180 items per task). ± is half the width of the 95%
        item-bootstrap interval; Rank is the 95% bootstrap interval of the rank; bold marks the best value in a column.
        Models are compared only within a task: a model runs a task only if its official interface accepts the
        task&rsquo;s inputs unchanged. Overall = ¼ [Law + Operation + min(Scene, Operation) + min(Visual, Operation)].
      </p>
      </More>
    </>
  );
}

function Clip({ m }) {
  return m.kind === 'image'
    ? <img src={m.src} alt={m.label} loading="lazy" />
    : <video key={m.src} src={m.src} autoPlay loop muted playsInline preload="auto" aria-label={m.label} />;
}

// One tile: a label strip that says what the viewer is looking at, then the media.
function Tile({ m }) {
  return (
    <figure className={`tile ${m.role}${m.kind === 'video' && m.role === 'in' ? ' film' : ''}`}>
      <figcaption className="tile-label">{m.label}</figcaption>
      <div className="tile-media"><Clip m={m} /></div>
    </figure>
  );
}

// The prompt with its order words in bold and the item's key phrases marked (the text stays verbatim).
function Prompt({ text, keywords, only }) {
  const esc = s => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const order = ['Path A.', 'Path B.', 'First,', 'Then,'];
  const parts = text.split(new RegExp(`(${[...order, ...keywords].map(esc).join('|')})`, 'g'));
  const box = useRef(null);
  const [more, setMore] = useState(false);
  useLayoutEffect(() => {
    const el = box.current;
    const check = () => setMore(el.scrollHeight - el.scrollTop - el.clientHeight > 2);
    check();
    el.addEventListener('scroll', check);
    window.addEventListener('resize', check);
    return () => { el.removeEventListener('scroll', check); window.removeEventListener('resize', check); };
  }, [text]);
  return (
    <div className={`edit-caption${more ? ' more' : ''}`}>
      <p ref={box} tabIndex={0} aria-label="Prompt">
        <span className="prompt-label">{only ? 'Prompt (the only input)' : 'Prompt'}</span>
        {parts.map((p, k) => order.includes(p) ? <b key={k} className="step">{p}</b>
          : keywords.includes(p) ? <mark key={k}>{p}</mark> : p)}
      </p>
      {more && <span className="more-hint" aria-hidden="true">scroll for the full prompt ↓</span>}
    </div>
  );
}

const SCORE_LABEL = { law: 'Law', operation: 'Operation', scene: 'Scene', visual: 'Visual' };
const counts = (n, total) => `${n} of ${total}`;

function Check({ c }) {
  return (
    <li className={c.yes ? 'yes' : 'no'}>
      <span className="mark" aria-label={c.yes ? 'met' : 'not met'}>{c.yes ? '✓' : '✗'}</span>
      <span className="tag">{SCORE_LABEL[c.score]}</span>
      <span>{c.q} <span className="ans">Expected: <i>{c.expected}</i>. Judge saw: <i>{c.answer}</i>.</span></span>
    </li>
  );
}

function LiveCard({ ex, onPrev, onNext, dir }) {
  const kind = ex.editing ? 'Edited video' : 'Generated video';
  const inputs = ex.inputs.map(m => ({ ...m, role: 'in',
    label: m.kind === 'video' ? 'Source video (input)' : `${m.label} (input)` }));
  const outputs = ex.outputs.map(o => ({ kind: 'video', src: o.src, role: 'out',
    label: o.label === 'Output' ? `${kind} (output)` : `${kind}, ${o.label} (output)` }));
  const paired = ex.outputs.length > 1;
  // Column widths: a source video as wide as an output; reference images narrower; a source video with a reference
  // image stacked in one half-width column (RVE), so the outputs stay the largest.
  const hasVideo = inputs.some(m => m.kind === 'video');
  const inFr = hasVideo ? (inputs.length > 1 ? 0.55 : 1) : (inputs.length > 1 ? 0.8 : 0.62);
  const columns = [...(inputs.length ? [`minmax(0, ${inFr}fr)`] : []), ...outputs.map(() => 'minmax(0, 1fr)')].join(' ');
  // Success needs every Law and Operation question met (in both paths of a paired law)
  const core = ex.outputs.flatMap(o => o.checks.filter(c => c.score === 'law' || c.score === 'operation'));
  const met = core.filter(c => c.yes).length;
  const [open, setOpen] = useState(false);
  return (
    <article className="live-card">
      <div className="card-head">
        <span><b>{ex.task}</b> · {ex.taskName}</span>
        <span className="badges">
          <span className="law-badge">Law: {ex.law}</span>
          <span className="model-badge">Model: {ex.model}</span>
        </span>
      </div>
      <div className="media-wrap">
        <button className="nav prev" onClick={onPrev} aria-label="Previous example">‹</button>
        <div key={ex.item}
          className={`media-grid${paired ? ' paired' : ''}${inputs.length ? '' : ' solo'} ${dir > 0 ? 'from-right' : 'from-left'}`}
          style={{ '--cols': columns }}>
          {inputs.length > 0 && <div className={`in-col n${inputs.length}`}>{inputs.map(m => <Tile key={m.src} m={m} />)}</div>}
          {outputs.map(m => <Tile key={m.src} m={m} />)}
        </div>
        <button className="nav next" onClick={onNext} aria-label="Next example">›</button>
      </div>
      <Prompt text={ex.prompt} keywords={ex.keywords} only={!inputs.length} />
      <div className={`verdict-strip ${ex.pass ? 'pass' : 'fail'}`}>
        <p className="verdict">
          <span className={`chip ${ex.pass ? 'pass' : 'fail'}`}>Judge: {ex.pass ? 'Pass ✓' : 'Fail ✗'}</span>
          <span>{counts(met, core.length)} Law and Operation checks met</span>
          {ex.reasons.map(r => <span key={r.check} className="reason"><b>{r.check}:</b> {r.finding}</span>)}
          <button className="checks-toggle" onClick={() => setOpen(!open)} aria-expanded={open}>
            {open ? '▾' : '▸'} All questions the judge answered ({ex.outputs.reduce((n, o) => n + o.checks.length, 0)})
          </button>
        </p>
        {open && (
          <div className="all-checks-body">
            {ex.outputs.map(o => (
              <div key={o.label}>
                {paired && <p className="path-title">{o.label}</p>}
                <ul className="checks">{o.checks.map(c => <Check key={c.q} c={c} />)}</ul>
              </div>
            ))}
          </div>
        )}
      </div>
    </article>
  );
}

function LiveCarousel() {
  const [idx, setIdx] = useState(0);
  const [dir, setDir] = useState(1);
  const [touchX, setTouchX] = useState(null);
  const n = liveExamples.length;
  const step = d => { setDir(d); setIdx((idx + d + n) % n); };
  const go = k => { setDir(k >= idx ? 1 : -1); setIdx(k); };
  return (
    <div className="carousel" role="region" aria-roledescription="carousel" aria-label="Live examples"
      tabIndex={0}
      onKeyDown={e => { if (e.key === 'ArrowRight') step(1); if (e.key === 'ArrowLeft') step(-1); }}
      onTouchStart={e => setTouchX(e.touches[0].clientX)}
      onTouchEnd={e => {
        if (touchX === null) return;
        const dx = e.changedTouches[0].clientX - touchX;
        if (Math.abs(dx) > 50) step(dx < 0 ? 1 : -1);
        setTouchX(null);
      }}>
      <div className="slide-tabs" role="tablist" aria-label="Example">
        {liveExamples.map((x, k) => (
          <button key={x.item} role="tab" aria-selected={k === idx} className={k === idx ? 'on' : ''}
            onClick={() => go(k)}>
            <span className={`dot ${x.pass ? 'pass' : 'fail'}`} aria-hidden="true" />
            {x.task} · {x.law}
          </button>
        ))}
      </div>
      <LiveCard ex={liveExamples[idx]} dir={dir} onPrev={() => step(-1)} onNext={() => step(1)} />
      <div className="slide-dots">
        <button className="nav mini" onClick={() => step(-1)} aria-label="Previous example">‹</button>
        {liveExamples.map((x, k) => (
          <button key={x.item} className={`dot-btn${k === idx ? ' on' : ''}`} onClick={() => go(k)}
            aria-label={`Example ${k + 1}: ${x.task} ${x.law}`} />
        ))}
        <button className="nav mini" onClick={() => step(1)} aria-label="Next example">›</button>
      </div>
    </div>
  );
}

// Content on the left, a small figure panel on the right, both below the subsection heading; the panel drops under
// the content on phones (Iram, 2026-12-05).
function Split({ aside, wide, children }) {
  return (
    <div className={`split${wide ? ' wide' : ''}`}>
      <div className="split-main">{children}</div>
      <aside className="split-aside">{aside}</aside>
    </div>
  );
}

const MARK = { yes: ['✓', 'Supported'], partly: ['◐', 'Partly'], no: ['✗', 'Not supported'] };

function Comparison() {
  const t = paperTables.related;
  return (
    <>
      <div className="table-wrap">
        <table className="compare">
          <thead>
            <tr><th />{t.benchmarks.map((b, k) => <th key={b} className={k === 0 ? 'ours' : undefined}>{b}</th>)}</tr>
          </thead>
          <tbody>
            {t.groups.map(g => [
              <tr key={g.group} className="group"><td colSpan={t.benchmarks.length + 1}>{g.group}</td></tr>,
              ...g.rows.map(r => (
                <tr key={r.feature}>
                  <td className="feature">{r.feature}</td>
                  {r.marks.map((m, k) => (
                    <td key={t.benchmarks[k]} className={`mark ${m}${k === 0 ? ' ours' : ''}`} title={MARK[m][1]}>
                      {MARK[m][0]}
                    </td>
                  ))}
                </tr>
              )),
            ])}
          </tbody>
        </table>
      </div>
      <p className="legend">✓ supported · ◐ partly · ✗ not supported, under our task definitions.</p>
      <More>
        <p className="small">{t.note.replace('◐ partly: ', '◐ marks ')}</p>
      </More>
    </>
  );
}

function ByLaw() {
  const t = paperTables.byLaw;
  const row = (r, cls) => (
    <tr key={r.model} className={cls}>
      <td className="model">{r.model}</td>
      {r.values.map((v, k) => <td key={t.laws[k]} className="num">{v.best ? <b>{v.v}</b> : v.v}</td>)}
    </tr>
  );
  return (
    <>
      <div className="table-wrap">
        <table className="bylaw">
          <thead><tr><th>Model</th>{t.laws.map(l => <th key={l} className="num">{l}</th>)}</tr></thead>
          <tbody>
            {t.rows.map(r => row(r))}
            {t.refs.map((r, k) => row(r, k === 0 ? 'ref first' : 'ref'))}
          </tbody>
        </table>
      </div>
      <More label="About this table">
        <p className="small">
          Law Adherence by model and law, on the [0, 1] scale, from the judge on all items of each model&rsquo;s
          tasks; bold marks the best per law. Human sample: mean of the reference label on the 228 human-check units
          (38 per law), weighted to the sampling frame; Judge, same units: the judge&rsquo;s mean on these units,
          weighted the same way. Nothing happens: the score of a video in which nothing happens, by our scoring rules;
          on Identity this is the right output.
        </p>
      </More>
    </>
  );
}

function Ablations() {
  return (
    <>
      <div className="cards four">
        {ablationCards.map(a => (
          <div key={a.name} className="card">
            <p className="card-label">{a.name}</p>
            <p className="big">{a.big}</p>
            <p className="card-note">{a.note}</p>
            <p className="card-text">{a.text}</p>
          </div>
        ))}
      </div>
      <More label="Show the table">
        <div className="table-wrap">
          <table className="ablations">
            <thead>
              <tr><th>Change</th><th>Outcome</th><th className="num">Paths</th><th className="num">With change</th>
                <th className="num">Base</th><th>Difference (95% CI)</th><th className="num">p<sub>Holm</sub></th></tr>
            </thead>
            <tbody>
              {paperTables.ablations.map((r, k, all) => (
                <tr key={`${r.change}-${r.outcome}`} className={k > 0 && all[k - 1].change !== r.change ? 'first' : undefined}>
                  <td className="model">{k > 0 && all[k - 1].change === r.change ? '' : r.change}</td>
                  <td>{r.outcome}</td><td className="num">{r.paths}</td><td className="num">{r.abl}</td>
                  <td className="num">{r.base}</td><td className="num">{r.diff}</td><td className="num">{r.p}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="small">
          Calls with JoyAI-Video-Edit, SANA-Streaming, LoomVideo and LTX-2.5 on a seeded draw of paths outside
          Identity. Rates on the same paths with the change and with the seed 0 call (Base). Seeds: seeds 1 and 2.
          Step 1: the first step alone. Temporal: plain time words. Chain: a second call on the first call&rsquo;s
          output, against the second reading of one call. Paired, item-clustered bootstrap; Holm correction across
          changes that share an outcome. Judge answers.
        </p>
      </More>
    </>
  );
}

const SUBSET_COLS = [['items', 'Items'], ['success', 'Success'], ['law', 'Law'], ['operation', 'Operation'],
  ['overall', 'Overall'], ['gSuccess', 'Gemini Success'], ['diff', 'Difference'], ['ci', '95% interval']];

function GeminiSubset() {
  const tasks = ['T2V', 'SRVG', 'MRVG', 'TVE', 'RVE', 'TAE'];
  return (
    <>
      <p className="table-title">The 72-item subset of the closed model (two items per task–law cell)</p>
      <div className="table-wrap">
        <table className="subset">
          <thead><tr><th>Model</th>{SUBSET_COLS.map(([k, l]) => <th key={k} className="num">{l}</th>)}</tr></thead>
          <tbody>
            {paperTables.closedModels.map((r, k) => (
              <tr key={r.model} className={k === 0 ? 'closed' : undefined}>
                <td className="model">{r.model}</td>
                {SUBSET_COLS.map(([c]) => <td key={c} className="num">{r[c]}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <More label="About this table">
        <p className="small">
          Every model on the 72-item subset of the closed model. Items: subset items of the tasks the model takes.
          Success, Law, Operation and Overall: the model&rsquo;s judge scores on these items. Gemini&rsquo;s Success
          counts its one item with no video as a failure; *: over the 71 items with a video. Gemini Success:
          Gemini&rsquo;s Success on the same items as the row; Difference: Gemini&rsquo;s Success minus the
          model&rsquo;s, with a 95% item-bootstrap interval (2,000 draws).
        </p>
      </More>
      <h3>Success by task on the subset</h3>
      <div className="table-wrap">
        <table className="subset-tasks">
          <thead><tr><th>Model</th>{tasks.map(t => <th key={t} className="num">{t}</th>)}</tr></thead>
          <tbody>
            {paperTables.closedTasks.map((r, k) => (
              <tr key={r.model} className={k === 0 ? 'closed' : k === 1 ? 'raters' : undefined}>
                <td className="model">{r.model}</td>
                {r.values.map((v, j) => <td key={tasks[j]} className="num">{v}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <More label="About this table">
        <p className="small">
          Number of the 12 subset items of each task that the model passes, by the judge. By the raters: Gemini&rsquo;s
          passes by the raters&rsquo; agreed label. –: the model does not take the task. Gemini&rsquo;s item with no
          video is a TVE item and counts as a failure.
        </p>
      </More>
    </>
  );
}

function Results() {
  const [view, setView] = useState('open');
  return (
    <>
      <div className="switch" role="tablist" aria-label="Which models">
        <button role="tab" aria-selected={view === 'open'} className={view === 'open' ? 'on' : ''}
          onClick={() => setView('open')}>10 open models · all 1,080 items</button>
        <button role="tab" aria-selected={view === 'gemini'} className={view === 'gemini' ? 'on' : ''}
          onClick={() => setView('gemini')}>Gemini Omni 1.2 Flash · 72-item subset</button>
      </div>
      {view === 'open' ? (
        <>
          <h3 className="first">By task</h3>
          <Leaderboard />
          <h3>By law</h3>
          <ByLaw />
        </>
      ) : <GeminiSubset />}
    </>
  );
}

// ---- Illustrations of the page itself (Iram, 2026-12-05): they replace the paper's figure panels ----
const LAW_COLOURS = [['Identity', '#3D434C'], ['Idempotence', '#4A96E2'], ['Inverse', '#17936F'],
  ['Commutativity', '#D19A1C'], ['Non-commutativity', '#C2412F'], ['Last-write-wins', '#5B3FB0']];
const TASK_CODES = ['T2V', 'SRVG', 'MRVG', 'TVE', 'RVE', 'TAE'];

function useInView() {
  const ref = useRef(null);
  const [seen, setSeen] = useState(() => typeof window !== 'undefined' && !('IntersectionObserver' in window));
  useEffect(() => {
    const el = ref.current;
    if (!el || seen) return undefined;
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) { setSeen(true); io.disconnect(); } },
      { threshold: 0.25 });
    io.observe(el);
    return () => io.disconnect();
  }, [seen]);
  return [ref, seen];
}

// Six tasks crossed with six laws: each cell is its 30 items as dots; one cell at a time opens a real item of it
// (its expected success, verbatim). Cycles by itself; hover or tap a cell to read it (Iram, 2026-12-05).
const LAW_SHORT = { Identity: 'Identity', Idempotence: 'Idem.', Inverse: 'Inverse', Commutativity: 'Comm.',
  'Non-commutativity': 'Non-comm.', 'Last-write-wins': 'LWW' };
const SWEEP = TASK_CODES.flatMap((t, r) => LAW_COLOURS.map((_, k) => [r, (r % 2 ? 5 - k : k)]));

function LawGrid() {
  const [ref, seen] = useInView();
  const [pos, setPos] = useState(21); // starts at TVE x Commutativity, the page's running example
  const [hold, setHold] = useState(false);
  useEffect(() => {
    if (!seen || hold) return undefined;
    const t = setTimeout(() => setPos(p => (p + 1) % SWEEP.length), 3200);
    return () => clearTimeout(t);
  }, [seen, hold, pos]);
  const [r, c] = SWEEP[pos];
  const task = TASK_CODES[r];
  const [law, colour] = LAW_COLOURS[c];
  const ex = paperTables.cells[`${task}|${law}`];
  const pick = (rr, cc) => { setPos(SWEEP.findIndex(([a, b]) => a === rr && b === cc)); setHold(true); };
  return (
    <figure className={`illus grid36${seen ? ' go' : ''}`} ref={ref} onMouseLeave={() => setHold(false)}>
      <div className="g36">
        <span className="g36-corner">1,080 items</span>
        {LAW_COLOURS.map(([l, col], k) => (
          <span key={l} className={`g36-law${k === c ? ' on' : ''}`} style={{ '--c': col }}>{LAW_SHORT[l]}</span>
        ))}
        {TASK_CODES.map((t, rr) => [
          <span key={t} className={`g36-task ${rr < 3 ? 'gen' : 'edit'}${rr === r ? ' on' : ''}`}>{t}</span>,
          ...LAW_COLOURS.map(([l, col], cc) => (
            <button key={t + l} type="button" className={`g36-cell${rr === r && cc === c ? ' on' : ''}`}
              style={{ '--c': col, animationDelay: `${0.04 * (rr + cc)}s` }}
              onMouseEnter={() => pick(rr, cc)} onFocus={() => pick(rr, cc)} onClick={() => pick(rr, cc)}
              aria-label={`${t} × ${l}: 30 items`}>
              {Array.from({ length: 30 }, (_, k) => <i key={k} />)}
            </button>
          )),
        ])}
      </div>
      <div className="g36-card" key={`${task}|${law}`} style={{ '--c': colour }}>
        <p className="g36-cardhead">
          <b>{task} × {law}</b>
          <span>{ex.paths === 2 ? 'two calls · Path A, Path B' : 'one call'}</span>
        </p>
        <p className="g36-item">Example item {ex.item} · expected success</p>
        <ol className="g36-steps">
          {ex.steps.map(s => <li key={s.k}><b>{s.k}.</b> {s.v}</li>)}
        </ol>
      </div>
      <figcaption>
        <b>36 cells × 30 items.</b> Each dot is one item. Hover a cell to read one of its items.
      </figcaption>
    </figure>
  );
}

// What each task family takes in and gives back, with the real inputs and output of the page's live examples.
function TaskInputs() {
  const [ref, seen] = useInView();
  const rows = TASK_CODES.map(t => liveExamples.find(e => e.task === t));
  const thumb = (m, key) => (m.kind === 'video'
    ? <span key={key} className="io-th vid" title={m.label}>{seen && <video src={m.src} autoPlay loop muted playsInline />}<em>▶</em></span>
    : <span key={key} className="io-th img" title={m.label}><img src={m.src} alt="" loading="lazy" /></span>);
  return (
    <figure className={`illus io${seen ? ' go' : ''}`} ref={ref}>
      {[['Generation', 0], ['Editing', 3]].map(([g, from]) => (
        <div key={g} className={`io-group ${g === 'Generation' ? 'gen' : 'edit'}`}>
          <p className="io-title">{g}</p>
          {rows.slice(from, from + 3).map((ex, k) => (
            <div key={ex.task} className="io-row" style={{ animationDelay: `${0.15 * (from + k)}s` }}>
              <span className="io-code">{ex.task}</span>
              <span className="io-in">
                {ex.inputs.filter(m => m.kind === 'video').map((m, j) => thumb(m, `v${j}`))}
                <span className="io-th txt" title={ex.outputs[0].prompt}>T</span>
                {ex.inputs.filter(m => m.kind === 'image').map((m, j) => thumb(m, `i${j}`))}
              </span>
              <span className="io-arrow" aria-hidden="true"><i /><i /><i /></span>
              <span className="io-th out" title="Model output">
                {seen && <video src={ex.outputs[0].src} autoPlay loop muted playsInline />}
              </span>
            </div>
          ))}
        </div>
      ))}
      <figcaption>
        Real inputs and outputs of the live examples: <span className="io-key vid">source video</span>
        {' '}<span className="io-key txt">T</span> prompt <span className="io-key img">reference image</span> → the
        model&rsquo;s video. TAE changes what happens, not how things look.
      </figcaption>
    </figure>
  );
}

// The 30 batch themes in their five groups.
function ThemeCloud() {
  const [ref, seen] = useInView();
  const offset = paperTables.themes.map((g, k, all) => all.slice(0, k).reduce((n, x) => n + x.themes.length, 0));
  return (
    <figure className={`illus themes${seen ? ' go' : ''}`} ref={ref}>
      {paperTables.themes.map((g, gi) => (
        <div key={g.group} className="th-group">
          <p className="th-title">{g.group}</p>
          <div className="th-chips">
            {g.themes.map((t, k) => (
              <span key={t} className="th-chip" style={{ animationDelay: `${0.04 * (offset[gi] + k)}s` }}>{t}</span>
            ))}
          </div>
        </div>
      ))}
      <figcaption><b>30 batch themes</b> in five groups; each batch gives one item to every task–law cell.</figcaption>
    </figure>
  );
}

// Where two-step paths first fail, as bars that grow when they come into view.
const CHAIN_STAGES = [['Start state', '#c97b9b'], ['First step', '#dca2ba'], ['Second step', '#e9c3d3'],
  ['Order', '#f3dde7'], ['Final state', '#f9eef3'], ['Passes', '#ffffff']];

function ChainBars() {
  const [ref, seen] = useInView();
  return (
    <figure className={`illus chain${seen ? ' go' : ''}`} ref={ref}>
      <p className="ch-legend">
        First failure, in prompt order →{' '}
        {CHAIN_STAGES.map(([s, c]) => <span key={s}><i style={{ background: c }} />{s}</span>)}
      </p>
      {paperTables.chain.map((r, k) => (
        <div key={r.label} className={`ch-row${k === 0 ? ' all' : ''}${k === 4 ? ' gap' : ''}`}>
          <span className="ch-label">{r.label}</span>
          <span className="ch-bar">
            {r.shares.map((w, j) => (
              <span key={CHAIN_STAGES[j][0]} className="ch-seg" title={`${CHAIN_STAGES[j][0]}: ${(100 * w).toFixed(1)}%`}
                style={{ '--w': `${100 * w}%`, background: CHAIN_STAGES[j][1], transitionDelay: `${0.1 * k + 0.12 * j}s` }}>
                {r.labels[j]}
              </span>
            ))}
          </span>
          <span className="ch-n">{r.n.toLocaleString('en-US')}</span>
        </div>
      ))}
      <figcaption>
        Each task&rsquo;s two-step paths by the first question that fails, in percent, by the judge; the right
        column counts the paths.
      </figcaption>
    </figure>
  );
}

// ---- Curation: the item's video goes through the stages, scene by scene (Iram, 2026-12-05) ----
// Phases in order; each belongs to one of the four stages. The video is one element that moves between places.
const PHASES = [
  { key: 'board', stage: 0, ms: 1700 }, { key: 'browse', stage: 0, ms: 2300 }, { key: 'pick', stage: 0, ms: 3400 },
  { key: 'construct', stage: 1, ms: 7600 }, { key: 'verify', stage: 2, ms: 6200 },
  { key: 'validate', stage: 3, ms: 2600 }, { key: 'filed', stage: 3, ms: 4600 },
];
const STAGE_NAMES = [['Collect', 'Curators'], ['Construct', 'Curator'], ['Verify', 'Both curators'],
  ['Validate', 'Curation code']];
// Places of the video in the scene, [left, top, width, height] in % of the scene (16:10).
const TILE = k => [(k % 3) * 34.5, 18 + Math.floor(k / 3) * 32, 31, 27.9];
const PICK_SLOT = 4;
const GRID = { left: 30.62, top: 19, w: 6.46, h: 10.33 };
const CELL = (r, c) => [GRID.left + c * GRID.w, GRID.top + r * GRID.h, GRID.w, GRID.h];
const PLACE = {
  board: TILE(PICK_SLOT), browse: TILE(PICK_SLOT), pick: [10, 6, 80, 72], construct: [10, 6, 80, 72],
  verify: [10, 6, 80, 72], validate: [27, 12, 46, 41.4], filed: CELL(3, 3),
};

function useReducedMotion() {
  const [reduced] = useState(() => typeof window !== 'undefined'
    && window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
  return reduced;
}

function useTyping(text, run, cps = 70) {
  const [n, setN] = useState(0);
  useEffect(() => {
    if (!run) return undefined;
    const t = setInterval(() => setN(k => (k >= text.length ? k : k + 2)), 1000 / cps * 2);
    return () => clearInterval(t);
  }, [run, text, cps]);
  return run ? text.slice(0, n) : text;
}

function CurationJourney() {
  const it = curationItem;
  const reduced = useReducedMotion();
  const [ref, seen] = useInView();
  const [phase, setPhase] = useState(reduced ? 3 : 0);
  const [paused, setPaused] = useState(reduced);
  const [cycle, setCycle] = useState(0);
  const p = PHASES[phase];
  useEffect(() => {
    if (paused || !seen) return undefined;
    const t = setTimeout(() => {
      if (phase === PHASES.length - 1) setCycle(c => c + 1);
      setPhase(k => (k + 1) % PHASES.length);
    }, p.ms);
    return () => clearTimeout(t);
  }, [phase, paused, seen, p.ms]);
  const jump = s => { setPhase(PHASES.findIndex(x => x.stage === s)); setCycle(c => c + 1); };
  const typed = useTyping(it.prompt, p.key === 'construct' && !reduced);
  const [l, tp, w, h] = PLACE[p.key];
  const onBoard = ['board', 'browse'].includes(p.key);
  const showGrid = ['validate', 'filed'].includes(p.key);
  return (
    <div className="cs" ref={ref}>
      <div className="cs-steps" role="tablist" aria-label="Curation stages">
        {STAGE_NAMES.map(([name, who], s) => (
          <button key={name} role="tab" aria-selected={p.stage === s}
            className={`cs-step${p.stage === s ? ' on' : ''}${p.stage > s ? ' done' : ''}`} onClick={() => jump(s)}>
            <span className="cs-n">{s + 1}</span><span className="cs-name">{name}</span><span className="cs-who">{who}</span>
            {p.stage === s && !paused && <span className="cs-bar" key={`${cycle}-${phase}`} style={{ animationDuration: `${PHASES.filter(x => x.stage === s).reduce((a, x) => a + x.ms, 0)}ms` }} />}
          </button>
        ))}
      </div>
      <div className="cs-body">
        <div className={`cs-scene ph-${p.key}`}>
          {/* the board of six candidates; one is the real clip, the others are placeholders */}
          {[0, 1, 2, 3, 4, 5].map(k => k !== PICK_SLOT && (
            <div key={k} className={`cs-cand${onBoard ? ' in' : ''}`}
              style={{ left: `${TILE(k)[0]}%`, top: `${TILE(k)[1]}%`, width: `${TILE(k)[2]}%`, height: `${TILE(k)[3]}%`, transitionDelay: `${0.07 * k}s` }}>
              <span>candidate</span>
            </div>
          ))}
          {onBoard && <p className="cs-boardlabel">Board: six candidates for this asset slot</p>}
          {p.key === 'browse' && <span className="cs-cursor" aria-hidden="true" />}
          {/* the 36 task-law cells, where the item is filed */}
          {showGrid && (
            <div className="cs-grid" aria-hidden="true">
              {TASK_CODES.map((t, r) => LAW_COLOURS.map(([law, c], k) => (
                <span key={t + law} className={`cs-cell${r === 3 && k === 3 ? ' target' : ''}`}
                  style={{ left: `${CELL(r, k)[0]}%`, top: `${CELL(r, k)[1]}%`, width: `${GRID.w}%`, height: `${GRID.h}%`, '--c': c }} />
              )))}
              {TASK_CODES.map((t, r) => <span key={t} className="cs-rowlab" style={{ top: `${CELL(r, 0)[1]}%` }}>{t}</span>)}
              <span className="cs-collab" style={{ left: `${CELL(0, 3)[0]}%` }}>Comm.</span>
            </div>
          )}
          <div className={`cs-video${p.key === 'pick' ? ' picked' : ''}${p.key === 'filed' ? ' filed' : ''}`}
            style={{ left: `${l}%`, top: `${tp}%`, width: `${w}%`, height: `${h}%` }}>
            <video src={it.video} autoPlay loop muted playsInline preload="metadata" aria-label="Source video" />
            {p.key === 'pick' && <span className="cs-tag">picked · {it.provider} {it.providerId}</span>}
            {p.key === 'construct' && <span className="cs-tag soft">source video · TVE</span>}
            {p.key === 'verify' && <span className="cs-scan" aria-hidden="true" />}
            {p.key === 'validate' && <span className="cs-lock" aria-hidden="true">🔒</span>}
          </div>
          {p.key === 'filed' && (
            <span className="cs-plus" style={{ left: `${CELL(3, 3)[0] + GRID.w / 2}%`, top: `${CELL(3, 3)[1]}%` }}>+1 item</span>
          )}
        </div>
        <div className="cs-panel" key={p.stage}>
          {p.stage === 0 && (
            <>
              <p className="cs-h">Collect</p>
              <p className="cs-t">For each asset slot, the curators search four open providers and pick one of six
                candidates on a board.</p>
              <p className="cs-chips">{['Pexels', 'Pixabay', 'Openverse', 'Wikimedia Commons'].map((x, k) => (
                <span key={x} className={`cs-chip${p.key === 'pick' && x === it.provider ? ' on' : ''}`}
                  style={{ animationDelay: `${0.25 * k}s` }}>{x}</span>))}</p>
              {p.key === 'pick' && (
                <div className="cs-reveal">
                  <p className="cs-asset">{it.assetName}</p>
                  <p className="cs-t">{it.provider} clip {it.providerId} by {it.creator}</p>
                  <p className="cs-t">Cut to one window, {it.window}: {it.format}</p>
                </div>
              )}
            </>
          )}
          {p.stage === 1 && (
            <>
              <p className="cs-h">Construct</p>
              <p className="cs-label">Prompt, Path A</p>
              <p className="cs-prompt">{typed}<span className="cs-caret" aria-hidden="true" /></p>
              <p className="cs-label">Expected success</p>
              <ul className="cs-list">{it.expected.slice(0, 3).map((e, k) => (
                <li key={e.k} className="cs-pop" style={{ animationDelay: `${3.6 + 0.6 * k}s` }}><b>{e.k}:</b> {e.v}</li>))}</ul>
            </>
          )}
          {p.stage === 2 && (
            <>
              <p className="cs-h">Verify</p>
              <p className="cs-t">Each curator reviews their own items, then the other&rsquo;s, against the media.</p>
              <ul className="cs-ticks">{it.defects.map((d, k) => (
                <li key={d} style={{ animationDelay: `${0.5 + 0.45 * k}s` }}>{d}</li>))}</ul>
              <p className="cs-badge cs-pop" style={{ animationDelay: '3.6s' }}>Rules E1–E8 ✓ · this item: {it.fixStatus.toLowerCase()}</p>
            </>
          )}
          {p.stage === 3 && (
            <>
              <p className="cs-h">Validate</p>
              <ul className="cs-ticks">{it.checks.map((d, k) => (
                <li key={d} style={{ animationDelay: `${0.3 * k}s` }}>{d}</li>))}</ul>
              <p className="cs-hash cs-pop" style={{ animationDelay: '1.2s' }}><span>prompt</span>{it.promptSha.slice(0, 24)}…</p>
              <p className="cs-hash cs-pop" style={{ animationDelay: '1.5s' }}><span>video</span>{it.videoSha.slice(0, 24)}…</p>
              {p.key === 'filed' && <p className="cs-stamp">Confirmed by both curators ✓</p>}
              {p.key === 'filed' && <p className="cs-t cs-pop" style={{ animationDelay: '0.6s' }}>Filed in TVE × Commutativity: one of 1,080 items.</p>}
            </>
          )}
        </div>
      </div>
      <p className="cs-caption">
        One real item, <b>{it.item}</b>, on its way into the benchmark. The five other board tiles are placeholders.
        Click a stage to play it again{reduced ? '' : <>, or <button type="button" className="cs-pause" onClick={() => setPaused(x => !x)}>{paused ? 'play ▶' : 'pause ❚❚'}</button></>}.
      </p>
    </div>
  );
}

// From the same answers to the scores (Stage 2, stage2_v2): which questions count for each score, the rule that
// grades them 1-5, the reported (s - 1) / 4, Overall and Success; values of record (judgeFrames.scoring).
function qLabel(q) {
  const [kind, what] = q.qid.split(':');
  const name = { start: 'start', final: 'end', event: 'changes', order: 'order', stmt: 'scene' }[kind] || kind;
  return what ? `${name} · ${what}` : name;
}

function Chips({ qs, paths }) {
  return (
    <span className="sb-chips">
      {qs.map(q => (
        <span key={`${q.path}${q.qid}`} className={`sb-chip ${q.yes ? 'ok' : 'no'}`} title={`${q.q} Judge: ${q.answer}`}>
          {paths && <b>{q.path === 'path_a' ? 'A' : 'B'}</b>}{qLabel(q)} {q.yes ? '✓' : '✗'}
        </span>
      ))}
    </span>
  );
}

function ScoreBreakdown() {
  const s = judgeFrames.scoring;
  const a = s.paths.path_a;
  const f = v => v.toFixed(2);
  const rows = [
    { name: 'Law Adherence', note: 'both paths together', chips: <Chips qs={s.law.questions} paths />,
      grade: s.law.grade, rule: s.law.rule, rep: s.reported.law },
    { name: 'Operation Accuracy', note: 'per path; A and B alike', chips: <Chips qs={a.opQs} />,
      grade: a.operation, rule: s.rules[a.operation], rep: s.reported.operation },
    { name: 'Scene Fidelity', note: 'per path; A and B alike', chips: <Chips qs={a.sceneQs} />,
      grade: a.scene, rule: s.rules[a.scene], rep: s.reported.scene },
    { name: 'Visual Quality', note: 'per path; A and B alike',
      chips: <span className="sb-chips">{a.visualQs.map(q => <span key={q.q} className="sb-chip ok" title={q.q}>worst defect: {q.answer} ✓</span>)}</span>,
      grade: a.visual, rule: 'the worst of the three defect answers (none = 5)', rep: s.reported.visual },
  ];
  const op = s.reported.operation;
  return (
    <div className="sb">
      {rows.map((r, k) => (
        <div key={r.name} className="sb-row" style={{ animationDelay: `${0.15 * k}s` }}>
          <p className="sb-name">{r.name}<span>{r.note}</span></p>
          {r.chips}
          <p className="sb-math">
            <span className="sb-rule">{r.rule}</span>
            <span className="sb-eq">→ <b>{r.grade}</b>/5 → ({r.grade} − 1) / 4 = <b>{f(r.rep)}</b></span>
          </p>
        </div>
      ))}
      <div className="sb-row total" style={{ animationDelay: '0.6s' }}>
        <p className="sb-name">Overall<span>scene and visual count only up to the operation score</span></p>
        <p className="sb-math"><span className="sb-eq">
          ¼ [ {f(s.reported.law)} + {f(op)} + min({f(s.reported.scene)}, {f(op)}) + min({f(s.reported.visual)}, {f(op)}) ] = <b>{s.overall.toFixed(4)}</b>
        </span></p>
      </div>
      <div className="sb-row total" style={{ animationDelay: '0.75s' }}>
        <p className="sb-name">Success<span>every Law and Operation question of both paths is yes</span></p>
        <p className="sb-math"><span className="sb-eq">{s.success ? 'yes' : 'no'} → <span className={`chip ${s.success ? 'pass' : 'fail'}`}>{s.success ? 'Pass ✓' : 'Fail ✗'}</span></span></p>
      </div>
      <p className="sb-foot">The video looks clean (Visual 1.00) and keeps its scene in part (0.50), but it makes neither
        change, so Overall gives that no credit.</p>
    </div>
  );
}

// ---- The judge, step by step, on one real path (Iram, 2026-12-05) ----
function JudgeExample() {
  const ex = liveExamples.find(e => e.item === judgeExample.item);
  const out = ex.outputs.find(o => o.label === judgeExample.path);
  const rows = judgeExample.rows.map(r => {
    const c = out.checks.find(k => k.q === r.q);
    if (!c) throw new Error(`judge example: no question "${r.q}"`);
    return { ...r, c };
  });
  const reduced = useReducedMotion();
  const [ref, seen] = useInView();
  const [step, setStep] = useState(reduced ? rows.length + 1 : 0);
  const [open, setOpen] = useState(false);
  const [view, setView] = useState('law');
  const done = step > rows.length;
  useEffect(() => {
    if (!seen || done) return undefined;
    const t = setTimeout(() => setStep(s => s + 1), step === 0 ? 1600 : 2300);
    return () => clearTimeout(t);
  }, [seen, step, done]);
  const cur = step >= 1 && step <= rows.length ? rows[step - 1] : null;
  const n = judgeFrames.output.length;
  const lit = k => !cur || cur.at === 'all' || (cur.at === 'first' ? k === 0 : k === n - 1);
  const strip = (frames, label) => (
    <div className="js-strip">
      <span className="js-striplab">{label}</span>
      <div className="js-frames" style={{ '--n': frames.length }}>
        {frames.map((f, k) => (
          <img key={f.src} src={f.src} alt="" className={lit(k) ? 'lit' : 'dim'} title={`${f.t.toFixed(2)} s`} />
        ))}
        {step === 0 && seen && !reduced && <span className="js-playhead" aria-hidden="true" />}
      </div>
    </div>
  );
  const total = ex.outputs.reduce((a, o) => a + o.checks.length, 0);
  return (
    <div className="js" ref={ref}>
      <div className="js-see">
        <p className="js-k"><span className="jx-step">0</span>What the judge is given: frames every 0.25 s
          ({judgeFrames.output.length} per video), never the prompt, the law or the expected answers</p>
        {strip(judgeFrames.source, 'Source')}
        {strip(judgeFrames.output, `${ex.model}, ${judgeExample.path}`)}
        <p className="js-ticks"><span>0 s</span><span>{(judgeFrames.output[n - 1].t).toFixed(2)} s</span></p>
      </div>
      <div className="js-stages">
        <div>
          <p className="js-k"><span className="jx-step">1</span>Stage 1 · Qwen3.8-27B answers neutral questions</p>
          <ol className="js-chat">
            {rows.map((r, k) => (
              <li key={r.q} className={`${k < step ? 'shown' : ''}${cur === r ? ' cur' : ''}`}
                onClick={() => setStep(k + 1)}>
                <p className="js-q">{r.c.q}</p>
                <p className="js-a">{r.c.answer}</p>
              </li>
            ))}
          </ol>
        </div>
        <div>
          <div className="js-k js-k2"><span><span className="jx-step">2</span>Stage 2 · code turns the answers into</span>
            <span className="js-tabs" role="tablist" aria-label="Stage 2 view">
              <button role="tab" aria-selected={view === 'law'} className={view === 'law' ? 'on' : ''} onClick={() => setView('law')}>the law check</button>
              <button role="tab" aria-selected={view === 'score'} className={view === 'score' ? 'on' : ''} onClick={() => setView('score')}>the scores</button>
            </span>
          </div>
          {view === 'score' ? <ScoreBreakdown /> : (<>
          <ol className="js-code">
            {rows.map((r, k) => (
              <li key={r.q} className={`${k < step ? (r.c.yes ? 'ok' : 'no') : ''}${cur === r ? ' cur' : ''}`}>
                <code>{r.code}</code>
                <span className="js-got">{k < step ? (r.c.yes ? '✓' : `✗ ${r.c.answer}`) : '…'}</span>
              </li>
            ))}
          </ol>
          <div className={`js-verdict${done ? ' show' : ''}`}>
            <p><b>{ex.law}</b> · {ex.reasons.map(r => `${r.check}: ${r.finding}`).join(' · ')}</p>
            <span className="chip fail">Fail ✗</span>
          </div>
          </>)}
        </div>
      </div>
      <p className={`js-insight${done ? ' show' : ''}`}>{judgeExample.insight}</p>
      <div className="js-foot">
        <button className="checks-toggle" onClick={() => setStep(0)}>↻ Replay</button>
        <button className="checks-toggle" onClick={() => setOpen(!open)} aria-expanded={open}>
          {open ? '▾' : '▸'} All {total} questions the judge answered (Path A and Path B)
        </button>
      </div>
      {open && (
        <div className="all-checks-body jx-body">
          {ex.outputs.map(o => (
            <div key={o.label}>
              <p className="path-title">{o.label}</p>
              <ul className="checks">{o.checks.map(c => <Check key={c.q} c={c} />)}</ul>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

function App() {
  return (
    <>
      <Header />
      <main>
        <Hero />

        <Section id="live" head={heads.live} band>
          <LiveCarousel />
        </Section>

        <Overview />

        <Section id="comparison" head={heads.comparison}>
          <Comparison />
        </Section>

        <Section id="benchmark" head={heads.benchmark} band>
          <h3 className="first">Six algebraic laws</h3>
          <Split wide aside={<LawGrid />}>
            <div className="cards three">
              {laws.map(l => (
                <div key={l.name} className="card law">
                  <p className="card-label">{l.paths === 2 ? 'Two calls · Path A, Path B' : 'One call'}</p>
                  <h4>{l.name}</h4>
                  <p className="law-form" dangerouslySetInnerHTML={{ __html: l.form }} />
                  <p className="card-text">{l.check}</p>
                </div>
              ))}
            </div>
            <More label="How the laws are checked">
              <p className="small">
                Let <i className="m">x</i> be the scene&rsquo;s state (the described initial scene for generation, the
                source video for editing), <i className="m">f</i> and <i className="m">g</i> operations,
                and <i className="m">w<sub>a</sub></i>, <i className="m">w<sub>b</sub></i> two writes to the same
                property. <i className="m">u</i> ≈ <i className="m">v</i> means the two agree on the item&rsquo;s
                declared visible attributes; pixel equality is not required. Every operation must keep what the item
                declares as preserved, and every required intermediate event must be visible: a correct final frame
                does not excuse a missing step. Commutativity and Non-commutativity items use two independent calls:
                Path A asks for <i className="m">f</i> then <i className="m">g</i>, Path B for <i className="m">g</i> then
                {' '}<i className="m">f</i>, with the same model, settings, inputs and seed. Neither prompt mentions the
                other path, the law or the answer key.
              </p>
            </More>
          </Split>
          <h3>Six task families</h3>
          <Split wide aside={<TaskInputs />}>
            <div className="cards three">
              {tasks.map(t => (
                <div key={t.code} className="card task">
                  <p className="card-label">{t.group}</p>
                  <p className="task-code">{t.code}</p>
                  <h4>{t.name}</h4>
                  <p className="card-text">{t.inputs.charAt(0).toUpperCase() + t.inputs.slice(1)}.</p>
                </div>
              ))}
            </div>
          </Split>
        </Section>

        <Section id="data" head={heads.data}>
          <div className="stats">
            {stats.map(s => <div key={s.label}><strong>{s.value}</strong><span>{s.label}</span></div>)}
          </div>
          <h3>Curation</h3>
          <Split aside={<ThemeCloud />}>
            <CurationJourney />
            <More label="How each stage works">
              {curation.map(c => <p key={c.stage} className="small"><b>{c.stage}.</b> {c.text}</p>)}
            </More>
          </Split>
        </Section>

        <Section id="judge" head={heads.judge} band>
          <ol className="cards three steps-cards">
            {judge.map(j => (
              <li key={j.step} className="card">
                <p className="card-label">{j.step}</p>
                <h4>{j.title}</h4>
                <p className="card-text">{j.text}</p>
              </li>
            ))}
          </ol>
          <h3>One actual example</h3>
          <JudgeExample />
        </Section>

        <Section id="leaderboard" head={heads.leaderboard}>
          <Results />
        </Section>

        <Section id="findings" head={heads.findings} band>
          <div className="cards two findings-cards">
            {findings.map((f, k) => (
              <div key={f.title} className={`card${f.chart ? ' with-chart' : ''}`}>
                <p className="card-label">{String(k + 1).padStart(2, '0')}</p>
                <h4>{f.title}</h4>
                {f.big ? <p className="big-line"><span className="big">{f.big}</span> <span>{f.text}</span></p>
                  : <p className="card-text">{f.text}</p>}
                {f.chart && <ChainBars />}
              </div>
            ))}
          </div>
        </Section>

        <Section id="ablations" head={heads.ablations}>
          <Ablations />
        </Section>

        <Section id="citation" head={heads.citation} band>
          <pre className="bib">The BibTeX entry will be added when the paper is public.</pre>
        </Section>
      </main>
      <footer className="footer">
        <p>
          © {new Date().getFullYear()} <a href={links.lab} {...ext}>Gaash Research Lab</a>, National Institute of
          Technology Srinagar. Videos produced by the evaluated models are machine generated.
        </p>
      </footer>
    </>
  );
}

export default App;
