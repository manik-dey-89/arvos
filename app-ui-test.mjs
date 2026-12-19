// Drives the real ARVOS app page over CDP: opens the auth modal, switches to
// face login, lets the models load, and records console messages + screenshots.
import WebSocket from 'ws'
import fs from 'fs'
import http from 'http'

const cdpPort = 9222
const sleep = (ms) => new Promise(r => setTimeout(r, ms))

const json = (path) => new Promise((resolve, reject) => {
  http.get({ host: '127.0.0.1', port: cdpPort, path }, res => {
    let d = ''
    res.on('data', c => d += c)
    res.on('end', () => { try { resolve(JSON.parse(d)) } catch (e) { reject(e) } })
  }).on('error', reject)
})

const targets = await json('/json/list')
const page = targets.find(t => t.type === 'page')
if (!page) { console.error('FAIL: no page target'); process.exit(1) }

const ws = new WebSocket(page.webSocketDebuggerUrl, { perMessageDeflate: false, maxPayload: 64 * 1024 * 1024 })
let msgId = 0
const pending = new Map()
const events = []

const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++msgId
  pending.set(id, { resolve, reject })
  ws.send(JSON.stringify({ id, method, params }))
})

ws.on('message', raw => {
  const m = JSON.parse(raw)
  if (m.id && pending.has(m.id)) {
    const p = pending.get(m.id)
    pending.delete(m.id)
    m.error ? p.reject(new Error(m.error.message)) : p.resolve(m.result)
  } else if (m.method) {
    events.push(m)
  }
})

await new Promise((resolve, reject) => { ws.on('open', resolve); ws.on('error', reject) })

await send('Page.enable')
await send('Runtime.enable')
await send('Log.enable')

const consoleMessages = []
const logEntries = []
ws.on('message', raw => {
  const m = JSON.parse(raw)
  if (m.method === 'Runtime.consoleAPICalled') {
    consoleMessages.push(`${m.params.type}: ${m.params.args.map(a => a.value ?? a.description ?? '').join(' ').slice(0, 500)}`)
  }
  if (m.method === 'Log.entryAdded') {
    logEntries.push(`${m.params.entry.level}: ${m.params.entry.text}`.slice(0, 500))
  }
  if (m.method === 'Runtime.exceptionThrown') {
    consoleMessages.push('EXCEPTION: ' + (m.params.exceptionDetails?.exception?.description || m.params.exceptionDetails?.text || '').slice(0, 800))
  }
})

await send('Page.navigate', { url: 'http://localhost:3000/' })
await sleep(6000)

const shot = async (name) => {
  const r = await send('Page.captureScreenshot', { format: 'png' })
  fs.writeFileSync(`${process.env.TEMP}\\arvos-${name}.png`, Buffer.from(r.data, 'base64'))
}

const clickByText = async (text) => send('Runtime.evaluate', {
  expression: `(() => {
    const els = [...document.querySelectorAll('button')]
    const el = els.find(b => b.textContent.toLowerCase().includes('${text}'))
    if (!el) return 'NOT_FOUND'
    el.click(); return 'CLICKED'
  })()`,
  returnByValue: true,
})

await shot('home')

// Open the auth modal — the login entry is in the user menu area.
let r = await clickByText('sign in')
if (r.result.value === 'NOT_FOUND') {
  // try other likely labels
  for (const t of ['login', 'get started', 'account']) {
    r = await clickByText(t)
    if (r.result.value === 'CLICKED') break
  }
}
console.log('open modal click:', r.result?.value)
await sleep(2500)
await shot('modal')

r = await clickByText('face recognition')
console.log('face mode click:', r.result?.value)
await sleep(2500)
await shot('face-mode')

// Wait for the models to load inside the real app.
let modelsState = ''
for (let i = 0; i < 30; i++) {
  await sleep(1000)
  const state = await send('Runtime.evaluate', {
    expression: `(() => {
      const f = window.faceapi
      if (!f) return JSON.stringify({faceapi: false})
      return JSON.stringify({
        faceapi: true,
        tiny: !!(f.nets && f.nets.tinyFaceDetector && f.nets.tinyFaceDetector.isLoaded),
        lm: !!(f.nets && f.nets.faceLandmark68Net && f.nets.faceLandmark68Net.isLoaded),
        rec: !!(f.nets && f.nets.faceRecognitionNet && f.nets.faceRecognitionNet.isLoaded),
      })
    })()`,
    returnByValue: true,
  })
  modelsState = state.result.value
  if (modelsState.includes('"rec":true')) break
}
console.log('models state:', modelsState)
await shot('models-loaded')

// Inspect the modal DOM: badge, buttons, overlays.
const domState = await send('Runtime.evaluate', {
  expression: `(() => {
    const video = document.querySelector('video')
    const badge = [...document.querySelectorAll('div')].find(d => /Face detected|Improve lighting/.test(d.textContent) && d.textContent.length < 30)
    const loading = document.body.textContent.includes('Loading face models')
    const btns = [...document.querySelectorAll('button')].map(b => b.textContent.trim()).filter(Boolean).slice(0, 20)
    return JSON.stringify({ videoReady: !!(video && video.readyState >= 2), videoSize: video ? video.videoWidth + 'x' + video.videoHeight : null, badge: badge ? badge.textContent : null, loading, btns })
  })()`,
  returnByValue: true,
})
console.log('dom state:', domState.result.value)
await shot('final')

console.log('--- console messages ---')
consoleMessages.forEach(m => console.log(m))
console.log('--- browser log entries ---')
logEntries.forEach(l => console.log(l))

const hardErrors = [...consoleMessages, ...logEntries].filter(m => /error|exception|failed|uncaught/i.test(m))
  .filter(m => !/favicon|ERR_NAME_NOT_RESOLVED|net::/i.test(m))
console.log(hardErrors.length === 0 ? 'NO JS ERRORS' : `ERRORS (${hardErrors.length}):`)
hardErrors.forEach(e => console.log(' !!', e))

ws.close()
process.exit(0)
