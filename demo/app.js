// Runs the project's Python package in the browser with Pyodide. No server, no model.
import { loadPyodide } from './vendor/pyodide/pyodide.mjs'

const FILES = ['__init__.py', 'parse.py', 'plain.py', 'store.py', 'synth.py', 'web.py']
const state = { airport: 'DCA', hours: 24 }
const $ = (id) => document.getElementById(id)
const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]))
let py

function call(fn, ...args) {
  py.globals.set('_args', py.toPy(args))
  return JSON.parse(py.runPython(`web.${fn}(*_args)`))
}

function card(n) {
  return `<article class="item ${n.severity}">
    <div class="meta"><b>${n.severity[0].toUpperCase() + n.severity.slice(1)}</b><span>${esc(n.category)}</span>
      <span>${n.status === 'active' ? 'In effect now' : n.status === 'upcoming' ? 'Not started yet' : 'Expired'}</span><span>${esc(n.id)}</span></div>
    <p class="plain">${esc(n.plain)}</p>
    <p class="raw">${esc(n.raw)}</p>
  </article>`
}

function render() {
  document.querySelectorAll('#airports button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.airport === state.airport))
  document.querySelectorAll('#windows button').forEach((b) => b.setAttribute('aria-pressed', Number(b.dataset.hours) === state.hours))
  const out = call('briefing_json', state.airport, new Date().toISOString(), state.hours)
  const c = out.counts
  const soon = state.hours ? `, ${c.upcoming} starting in the next ${state.hours} hours` : ''
  $('summary').innerHTML = `<strong>${esc(out.location)}</strong>: ${c.active} in effect now${soon}. ${c.high} high severity.`
  $('items').innerHTML = out.items.length ? out.items.map(card).join('')
    : '<p class="empty">No notices for this airport in this period.</p>'
}

function decode() {
  const out = call('decode_json', $('raw').value, new Date().toISOString())
  $('decoded').innerHTML = out.ok ? `<div style="margin-top:12px">${card(out.notam)}</div>`
    : `<p class="error">This text could not be read as a NOTAM: ${esc(out.error)}.</p>`
}

async function recorded() {
  const res = await fetch('./recorded.json')
  if (!res.ok) return
  const data = await res.json()
  if (!data) return
  $('recorded-note').textContent = `Real output from ${data.model}, recorded ${data.run_at.slice(0, 10)} on a fixed test set: ` +
    `${data.passed} of ${data.total} questions passed the automatic checks. The notice dates below belong to that test set.`
  $('answers').innerHTML = data.answers.map((a) => `<div class="qa">
    <p class="q">${esc(a.question)}</p><p class="a">${esc(a.text)}</p>
    <p class="check">${a.grounded ? 'Every citation checked against the notices' : 'Failed the citation check'}${a.proposal ? `. Draft waiting for approval: ${esc(a.proposal)}` : ''}${a.passed ? '' : '. Did not pass'}</p></div>`).join('')
  $('recorded').hidden = false
}

async function boot() {
  py = await loadPyodide({ indexURL: './vendor/pyodide/' })
  py.FS.mkdirTree('/home/pyodide/notam')
  for (const f of FILES) py.FS.writeFile(`/home/pyodide/notam/${f}`, await (await fetch(`./notam/${f}`)).text())
  py.runPython('import notam.web as web')
  const airports = call('airports')
  $('airports').innerHTML = Object.entries(airports).map(([code, name]) =>
    `<button data-airport="${code}" title="${esc(name)}">${code}</button>`).join('')
  $('airports').onclick = (e) => { const b = e.target.closest('button'); if (b) { state.airport = b.dataset.airport; render() } }
  $('windows').onclick = (e) => { const b = e.target.closest('button'); if (b) { state.hours = Number(b.dataset.hours); render() } }
  $('decode').onclick = decode
  render()
  recorded().catch(() => {})
}

boot().catch((e) => { $('summary').textContent = `The demo could not start: ${e.message}` })
