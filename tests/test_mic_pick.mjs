// Which microphone the dashboard listens through, checked against the shipped
// page rather than a copy of the logic.
//
// This exists because of a bug that looked nothing like a microphone bug. The
// owner's earbuds are one Bluetooth device doing both jobs; opening their mic
// puts the whole thing into headset mode, which has its own stored volume. Set
// the music to 90 and it came back 40 -- again after being set by hand, and
// again while a video was playing. Nothing in this project had touched it. The
// fix is simply not to listen through those earbuds.
import { readFileSync } from 'fs';
const src = readFileSync(new URL('../server/ui.next.html', import.meta.url), 'utf8');
const m = src.match(/function builtInMic\(devices\)\{[\s\S]*?\n\}/);
if (!m) { console.log('FAIL: builtInMic not found in the page'); process.exit(1); }
const builtInMic = eval('(' + m[0].replace('function builtInMic', 'function') + ')');

const cases = [
  ['earbuds + built-in', [
     {kind:'audioinput', deviceId:'bt', label:'TICON-TREND PODS'},
     {kind:'audioinput', deviceId:'mac', label:'MacBook Air Microphone'}], 'mac'],
  ['earbuds only', [
     {kind:'audioinput', deviceId:'bt', label:'TICON-TREND PODS'}], null],
  ['labels not granted yet', [
     {kind:'audioinput', deviceId:'x', label:''}], null],
  ['built-in named differently', [
     {kind:'audioinput', deviceId:'bt', label:'AirPods Pro'},
     {kind:'audioinput', deviceId:'i', label:'Built-in Microphone'}], 'i'],
  ['an output with the same name is not picked', [
     {kind:'audiooutput', deviceId:'o', label:'MacBook Air Speakers'},
     {kind:'audioinput', deviceId:'bt', label:'TICON-TREND PODS'}], null],
];
let bad = 0;
for (const [name, devs, want] of cases) {
  const got = builtInMic(devs); const id = got ? got.deviceId : null;
  const ok = id === want;
  if (!ok) bad++;
  console.log(`${ok ? '[PASS]' : '[FAIL]'} ${name} -> ${id}`);
}
process.exit(bad ? 1 : 0);

console.log(`\n${cases.length - bad} passed, ${bad} failed`);
