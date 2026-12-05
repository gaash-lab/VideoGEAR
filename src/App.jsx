import { useLayoutEffect, useRef, useState } from 'react';
import {
  links, moreResearch, hero, features, abstract, laws, tasks, stats, curation, judge, findings, figures,
} from './content';
import { leaderboard } from './leaderboard';
import { liveExamples } from './liveExamples';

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
    </section>
  );
}

function Section({ id, title, band, children }) {
  return (
    <section id={id} className={`section${band ? ' band' : ''}`}>
      <div className="container">
        <h2>{title}</h2>
        {children}
      </div>
    </section>
  );
}

function Figure({ fig, narrow }) {
  return (
    <figure className={`fig${narrow ? ' narrow' : ''}`}>
      <a href={fig.src} {...ext}><img src={fig.src} alt={fig.alt} loading="lazy" /></a>
      <figcaption>{fig.caption}</figcaption>
    </figure>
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
                <td>{r.rank}</td>
                <td><Num c={r.law} /></td>
                <td><Num c={r.operation} /></td>
                <td><Num c={r.overall} /></td>
                <td><Num c={r.success} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <p className="small">
        The judge&rsquo;s ranking within each task by Overall (180 items per task). ± is half the width of the 95%
        item-bootstrap interval; Rank is the 95% bootstrap interval of the rank; bold marks the best value in a column.
        Models are compared only within a task: a model runs a task only if its official interface accepts the
        task&rsquo;s inputs unchanged. Overall = ¼ [Law + Operation + min(Scene, Operation) + min(Visual, Operation)].
      </p>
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

function App() {
  return (
    <>
      <Header />
      <main>
        <Hero />

        <Section id="live" title="Live Examples" band>
          <p className="text">
            One item per task family, each under a different law, with the actual output of an evaluated model (seed 0).
            Each slide shows what the model was given, its video, the verbatim prompt and the judge&rsquo;s verdict
            with every question the judge answered. These are the items of the paper&rsquo;s examples figure, chosen
            by hand: examples, not a random sample.
          </p>
          <LiveCarousel />
        </Section>

        <Overview />

        <Section id="abstract" title="Abstract" band>
          <div className="text">{abstract.map(p => <p key={p.slice(0, 24)}>{p}</p>)}</div>
        </Section>

        <Section id="benchmark" title="Benchmark">
          <p className="text">
            Let <i className="m">x</i> be the scene&rsquo;s state (the described initial scene for generation, the source
            video for editing), <i className="m">f</i> and <i className="m">g</i> operations,
            and <i className="m">w<sub>a</sub></i>, <i className="m">w<sub>b</sub></i> two writes to the same property.
            {' '}<i className="m">u</i> ≈ <i className="m">v</i> means the two agree on the item&rsquo;s declared visible
            attributes; pixel equality is not required.
          </p>
          <h3>Six algebraic laws</h3>
          <div className="table-wrap">
            <table className="laws">
              <thead><tr><th>Law</th><th>Form</th><th>What is checked</th><th>Model calls</th></tr></thead>
              <tbody>
                {laws.map(l => (
                  <tr key={l.name}>
                    <td className="model">{l.name}</td>
                    <td className="form" dangerouslySetInnerHTML={{ __html: l.form }} />
                    <td>{l.check}</td>
                    <td>{l.paths === 2 ? 'Two (Path A, Path B)' : 'One'}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text small-gap">
            Every operation must keep what the item declares as preserved, and every required intermediate event must be
            visible: a correct final frame does not excuse a missing step. Commutativity and Non-commutativity items use
            two independent calls: Path A asks for <i className="m">f</i> then <i className="m">g</i>, Path B
            for <i className="m">g</i> then <i className="m">f</i>, with the same model, settings, inputs and seed.
            Neither prompt mentions the other path, the law or the answer key.
          </p>
          <h3>Six task families</h3>
          <div className="table-wrap">
            <table>
              <thead><tr><th>Group</th><th>Task</th><th>Inputs</th></tr></thead>
              <tbody>
                {tasks.map(t => (
                  <tr key={t.code}>
                    <td>{t.group}</td>
                    <td className="model">{t.name} ({t.code})</td>
                    <td>{t.inputs}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Section>

        <Section id="data" title="Dataset" band>
          <div className="stats">
            {stats.map(s => <div key={s.label}><strong>{s.value}</strong><span>{s.label}</span></div>)}
          </div>
          <h3>Curation</h3>
          <ol className="steps">
            {curation.map(c => <li key={c.stage}><b>{c.stage}.</b> {c.text}</li>)}
          </ol>
          <Figure fig={figures.statistics} />
        </Section>

        <Section id="judge" title="Evaluation">
          <ol className="steps">
            {judge.map(j => <li key={j.step}><b>{j.step}: {j.title}.</b> {j.text}</li>)}
          </ol>
        </Section>

        <Section id="leaderboard" title="Leaderboard" band>
          <Leaderboard />
        </Section>

        <Section id="findings" title="Main Findings">
          <ul className="findings">
            {findings.map(f => <li key={f.value}><b>{f.value}</b> {f.text}</li>)}
            <li>Editors often show the target state from the first frame without making the change.</li>
          </ul>
          <Figure fig={figures.chain} narrow />
        </Section>

        <Section id="citation" title="BibTeX" band>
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
