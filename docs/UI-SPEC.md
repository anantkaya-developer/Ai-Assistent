# JARVIS — UI Specification

Ye document batata hai ki UI ko **kya-kya dikhana hai**, **kya-kya handle karna hai**,
aur **server se kya data milta hai**. Isko kisi bhi design/AI tool mein paste karke
UI banwa sakte ho — sab kuch yahin likha hai.

---

## 1. Product ek line mein

Ek personal AI assistant jo aapke devices (Mac, Android phone) ko control karta hai.
Sab kuch local chalta hai — Ollama model, koi cloud API nahi.
User **bolta** hai ya **likhta** hai; assistant plan banata hai, sahi device pe skill
chalata hai, aur jawab deta hai.

## 2. UI kahan chalti hai

| | |
|---|---|
| Type | Single-page web app, browser mein (`http://<mac-ip>:PORT/?key=<owner-key>`) |
| Primary | Mac browser, full screen, landscape |
| Secondary | iPhone/Android browser, PWA install ke saath (manifest already hai) |
| Theme | Dark only. Light theme ki zarurat nahi. |
| Language | Interface English, assistant ke jawab Hinglish |
| Font | Koi bhi — abhi monospace use ho raha hai |

## 3. Andar kya chal raha hai (context)

```
User ──► Server (Mac, FastAPI) ──► Agent (device pe, WebSocket) ──► kaam
              ├── Brain: Ollama (local LLM, model: qwen3:8b)
              ├── Hub: har connected device ka socket
              ├── Memory: baat-cheet ka history
              └── Reminders: background clock
```

- Har agent connect hote waqt apni **skills** ki list bhejta hai.
- Naya device add karna = naya agent likhna. UI ko **hardcode nahi** karna chahiye
  ki kaunse device hai ya kaunsi skills hai — sab server se aata hai.

---

## 4. API contract — server se kya milta hai

Sab authenticated endpoints ko `?key=<owner-key>` chahiye (URL mein already hota hai).

### 4.1 `POST /say` — text bhejo
Request: `{"text": "downloads mein kya hai"}`

Response:
```json
{
  "reply": "34 files hai — 12 screenshots, 6 installers, 16 documents.",
  "ok": true,
  "skill": "list_files",
  "steps": 3,
  "skills": ["search_files", "list_files"]
}
```
| Field | Kab aata hai | UI kya kare |
|---|---|---|
| `reply` | **hamesha** | Bada, screen ka main jawab |
| `ok` | skill chali to | `false` = laal/error state |
| `skill` | ek skill chali to | chhota badge — "list_files" |
| `steps` | multi-step plan mein | "3 steps" dikhao |
| `skills` | multi-step plan mein | har step ka naam list mein |
| `message` | message padha gaya to | `{sender, body}` — alag card |

### 4.2 `POST /listen` — audio bhejo (multipart)
Fields: `audio` (webm/wav blob), `hands_free` ("1" ya khaali)

Response:
```json
{ "heard": "downloads saaf kar do", "reply": "...", "ok": true, "skill": "..." }
```
Special cases — **UI ko ye handle karna hai:**
| Response | Matlab | UI kya kare |
|---|---|---|
| `{"heard": "", "reply": "Kuch sunai nahi diya..."}` | kuch samajh nahi aaya | reply dikhao |
| `{"heard": "...", "ignored": true}` | hands-free mein bekaar shor | **kuch mat dikhao**, chup raho |
| `{"heard": "...", "ignored": true, "echo": true}` | doosre mic ne bhi suna | **kuch mat dikhao** |
| `{"heard": "jarvis", "reply": "Haan, boliye.", "awake": true}` | naam liya, kaam nahi bataya | "listening" state mein jao |

### 4.3 `GET /stats` — live readings (har 3-5 second poll karo)
```json
{
  "devices": {
    "Mac mini": {
      "cpu": 34, "memory": 61, "battery": 82, "charging": false,
      "volume": 42, "muted": false, "wifi": "192.168.1.7",
      "disk": {"percent": 48, "free": "220 GB"},
      "uptime": "4:12",
      "summary": "Battery 82%, volume 42%, disk 48% bhara, wifi juda hua."
    }
  },
  "online": [
    {"name": "Mac mini", "platform": "darwin", "skills": 19}
  ]
}
```
**Note:** `devices` khaali ho sakta hai agar device offline hai ya uske paas
`system_stats` skill nahi hai. Har field `null` ho sakta hai — UI crash nahi honi chahiye.

### 4.4 `GET /devices` — sab paired devices
```json
{ "devices": [
  {"device_id": "abc", "name": "Mac mini", "platform": "darwin", "online": true}
]}
```

### 4.5 `GET /health`
```json
{ "ok": true, "model": "qwen3:8b", "model_ready": true,
  "devices_online": ["Mac mini"], "skills": 27, "voice_warm": true }
```
`model_ready: false` → UI mein warning dikhao ("model nahi mila").

### 4.6 `GET /greeting` — page khulte hi
```json
{ "text": "Shubh sandhya, Anant. Main haazir hoon. Mac mini juda hua hai, 27 kaam kar sakta hoon.", "name": "Anant", "first": false }
```

### 4.7 `GET /alerts?since=<id>` — assistant ne khud kya kaha (har 5 sec poll)
```json
{ "alerts": [{"id": 4, "text": "Battery 20% se kam hai", "kind": "note", "at": 1755800000}], "last": 4 }
```
Ye **user ne poocha nahi** — ye khud aaya hai. UI mein alag dikhna chahiye (toast/notification).

### 4.8 `POST /pair` — naya device jodna
Request `{"code": "123456", "device_id": "...", "name": "...", "platform": "..."}`
Response `{"ok": true, "token": "..."}` ya `{"ok": false, "error": "..."}`

`GET /pair-code` se abhi ka pairing code milta hai — UI mein dikhana chahiye jab
user "add device" kare.

---

## 5. UI ko kya-kya handle karna hai (checklist)

### 5.1 Conversation states — sabse zaroori
UI ko ye **6 states** clearly dikhane hai:

| State | Kab | Kaisa dikhe |
|---|---|---|
| `idle` | kuch nahi ho raha | shaant, ambient |
| `listening` | mic on, sun raha hai | live waveform/pulse |
| `thinking` | server ko bhej diya, jawab ka intezaar | spinner/breathing — **2-8 second lag sakta hai** |
| `working` | skill chal rahi hai | step-by-step progress |
| `answered` | jawab aa gaya | bada jawab |
| `error` | `ok: false` ya network fail | laal, error text |

### 5.2 Voice input — teen tareeke
1. **Push to talk** — button dabao, bolo, dobara dabao
2. **Hands-free** — mic hamesha khula, "jarvis" bolne pe jaagta hai
   - Silence detector se clip cut hoti hai
   - `ignored: true` wale jawab **screen pe nahi dikhne chahiye**
3. **Type** — keyboard se

Teeno ke beech switch karna aasan hona chahiye.

### 5.3 Dangerous actions — confirmation flow
Kuch skills `dangerous: true` hoti hai (file delete, message bhejna).
Server pehle **poochta** hai, phir karta hai:

```
User:    "wo file delete kar do"
Server:  {"reply": "delete_file chalaun? haan ya na"}   ← confirm chahiye
User:    "haan"  →  kaam ho gaya
User:    "na"    →  {"reply": "Theek hai, chhod diya."}
```
UI mein iske liye **Haan / Na buttons** aane chahiye — sirf typing nahi.

### 5.4 Message offer flow
Jab koi message aata hai, server poochta hai "padh ke sunaun?"
User "haan" bole to `{"message": {"sender": "...", "body": "..."}}` aata hai.
Isko **alag card** mein dikhao, normal reply se alag.

### 5.5 Multi-step missions
Jab `steps > 1` ho, UI ko **har step alag dikhana** chahiye:
```
✓ 34 files scanned
✓ classified by type
▸ creating folders          64%
· moving files              queued
· report                    queued
```
Abhi server sirf final `skills[]` array bhejta hai — **live progress ke liye
server mein streaming add karni padegi** (ye kaam abhi baaki hai).

### 5.6 Devices panel
- Har device: naam, platform, online/offline dot, kitni skills
- Offline device dikhna chahiye (chhupana nahi)
- "Add device" button → pairing code dikhaye

### 5.7 System readings
`/stats` se jo aaye: battery (+ charging), CPU, memory, disk, volume (+ muted),
wifi, uptime. Sab **optional** — jo na mile wo "—" dikhao.

### 5.8 Alerts / khud se boli hui baatein
`/alerts` se aane wali cheezein — reminder, battery low, message aaya.
Ye conversation se **alag** dikhni chahiye.

---

## 6. Adaptive UI — task ke hisaab se badalna

Ye sabse important requirement hai. **UI fix nahi honi chahiye** —
har task type ke liye alag dikhni chahiye.

**Fix rehta hai:** header (naam, mode badge, device count, time),
aur neeche command bar (mic, text input, state).

**Task ke hisaab se badalta hai:** beech ka main area, side panels, accent colour.

| Mode | Trigger (kaunsi skill chali) | Main area mein kya |
|---|---|---|
| **idle** | kuch nahi | ambient — clock, device map |
| **files** | `list_files` `search_files` `download_file` `delete_file` `open_file` `read_file` | file list, before→after folders, progress |
| **music** | `play_music` `pause_music` `now_playing` `next_track` `play_video` | album art, track name, seek bar, queue |
| **system** | `battery` `system_stats` `set_volume` `mute` `lock_screen` | charts, battery ring, volume slider |
| **web** | `search_web` `open_url` `play_on_youtube` | jawab upar, links neeche, sources |
| **messages** | `read_messages` `read_whatsapp` `send_message` `send_sms` | message thread, sender, reply box |
| **screen** | `read_screen` `screenshot` | screenshot preview |
| **time** | reminders | din ka timeline, pending reminders |

Mode `skill` field se decide hoga jo `/say` ya `/listen` response mein aata hai.

**Naya agent = naya mode.** Design aisa hona chahiye ki naya mode add karna
aasan ho — hardcode nahi.

---

## 7. Skills ki poori list (abhi jo hai)

**Mac (19):** `open_app` `close_app` `running_apps` `list_files` `read_file`
`search_files` `download_file` `delete_file` `open_file` `play_music` `pause_music`
`resume_music` `next_track` `previous_track` `now_playing` `play_video` `search_web`
`open_url` `play_on_youtube` `read_messages` `read_whatsapp` `send_message`
`send_whatsapp` `read_screen` `screenshot` `set_volume` `volume_up` `volume_down`
`mute` `battery` `copy_to_clipboard` `read_clipboard` `lock_screen` `notify`
`sleep_mac` `system_stats`

**Android:** `battery` `call` `find_contact` `location` `torch` `vibrate` `speak`
`send_sms` `read_sms` `notify_phone` `wifi_info` `play_music` `pause_music`
`stop_music` `now_playing` `play_video` `list_files` `search_files` `download_file`
`delete_file` `search_web` `open_url` `copy_to_clipboard` `read_clipboard` `set_volume`

UI ko in naamon ko **hardcode nahi karna** — server `/health` mein count deta hai
aur har response mein `skill` naam. Naye skills apne aap aa jayenge.

---

## 8. Edge cases — inko zaroor handle karna

| Case | Kya ho | UI kya kare |
|---|---|---|
| Model load nahi hua | `model_ready: false` | banner: "Model nahi mila" |
| Koi device connected nahi | `online: []` | "Koi device juda nahi" — sirf baat ho sakti hai |
| Device beech mein disconnect | `/stats` se gayab | dot grey, purani reading fade |
| Jawab dheere aaya | 2-8 sec normal hai | thinking state, timeout nahi |
| `ok: false` | skill fail hui | error text, retry option |
| Mic permission nahi mili | browser block | saaf message + kaise theek karein |
| Phone pe kholi | chhoti screen | side panels neeche, main area bada |
| `ignored: true` | bekaar shor | **kuch mat karo** — screen na badle |
| Lambi baat-cheet | history badhti hai | koi scroll history nahi chahiye — sirf **aakhri jawab** dikhta hai |

---

## 9. Kya NAHI chahiye

- ❌ Chat history scroll (ye chat app nahi hai — ek waqt mein ek jawab)
- ❌ Login/signup (ek hi user hai, `?key=` se auth hota hai)
- ❌ Settings ka bada page (config file se chalta hai)
- ❌ Light theme
- ❌ Cloud sync, accounts, billing

---

## 10. Non-functional

- **Speed:** UI turant khulni chahiye. Koi build step nahi — ek hi HTML file
  jo server serve karta hai (`server/ui.html`).
- **No CDN:** sab kuch inline — server local hai, internet nahi ho sakta.
- **Polling:** `/stats` har 3-5s, `/alerts` har 5s. Ye background mein chalta rahe.
- **PWA:** manifest aur icon already hai — phone pe install ho sakti hai.
- **Safe areas:** iPhone notch ke liye `env(safe-area-inset-*)` use karna.

---

## 11. Doosre tool ke liye ready prompt

Neeche wala poora text copy karke v0 / Lovable / Figma Make / kisi bhi AI tool
mein paste karo:

> Build a single-page dark web UI for a local AI assistant called JARVIS.
> It is NOT a chat app — there is no message history to scroll. The screen
> shows one big current answer plus live instrument panels around it.
>
> **Layout:** fixed header (wordmark, current mode badge, connected device
> count, battery %, clock), fixed bottom command bar (mic button, text input,
> hands-free toggle, current state), and a main area between them.
>
> **The main area changes based on task type.** Modes: idle (ambient clock +
> device map), files (file list with before→after folders and step progress),
> music (album art, track, seek bar, queue), system (charts, battery ring,
> volume), web (answer first, then result links), messages (sender + body +
> reply box), time (day timeline with reminders). Each mode has its own accent
> colour. The header and command bar never change.
>
> **Six states to design:** idle, listening (live waveform), thinking (2-8s
> wait), working (step by step progress list), answered (big text), error (red).
>
> **Also needs:** device panel with online/offline dots, system readings
> (battery, CPU, memory, disk, volume, wifi, uptime — any can be missing),
> a toast for unprompted alerts, and Yes/No confirm buttons for dangerous
> actions like deleting files.
>
> **Constraints:** dark theme only, must work on both a desktop browser and a
> phone, everything inline in one HTML file (no CDN, no build step), and it
> must look expensive — like Linear, Raycast, or a PS5 menu, not like a
> student project.

---

## 12. Jab UI ban jaye — kaise jodna hai

1. Nayi UI ko `server/ui.html` mein daal do (poori file replace).
2. Ye JS functions chahiye honge:
   - `POST /say` body `{"text": "..."}` — text bhejne ke liye
   - `POST /listen` multipart — audio bhejne ke liye
   - `GET /stats` — har 3-5s
   - `GET /alerts?since=N` — har 5s
   - `GET /greeting` — page khulte hi
3. URL ka `?key=` har request mein bhejna hai.
4. Restart: `./launchd/restart.sh` (manual start mat karo — duplicate agents ban jaate hai).
