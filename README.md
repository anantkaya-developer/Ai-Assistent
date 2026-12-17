# Personal Assistant

Ek AI assistant jo aapke devices ko control karta hai. Poora free, poora local —
koi API key nahi, koi monthly bill nahi, internet ke bina bhi chalta hai.

## Kaise kaam karta hai

```
Aap  ──►  Server (Mac)  ──►  Agent (device pe)  ──►  Kaam ho gaya
          ├── Brain: Ollama (local AI)
          └── Hub:   har device ka connection
```

**Server** aapki baat sunta hai, local AI se poochta hai "kya karna hai", phir
sahi device ko command bhejta hai. **Agent** har device pe chalta hai aur wo
command execute karta hai.

Naya device add karna = ek naya agent likhna. Brain ko chhune ki zarurat nahi —
har agent connect hote waqt khud bata deta hai ki wo kya kar sakta hai.

## Setup (ek baar)

```bash
brew install ollama python@3.11
brew services start ollama
ollama pull qwen3:8b
```

## Chalana

Do terminal chahiye.

**Terminal 1 — server:**
```bash
./run.sh server
```
Ye 3 cheezein print karega: pairing code, aur do chat link (ek Mac ke liye, ek phone ke liye).

**Terminal 2 — Mac agent:**
```bash
./run.sh pair <code>    # sirf pehli baar
./run.sh mac
```

Ab server wala link browser mein kholo aur baat karo — wo purple dashboard
khulega, live data ke saath. Halka wala chat page `/lite` pe hai. Ya terminal se:
```bash
./run.sh say "downloads mein kya hai"
```

## Kya bol sakte ho

| Aap bolo | Kya hoga |
|---|---|
| "downloads mein kya hai" | folder ki list |
| "aukra wali file dhoondo" | Spotlight se search |
| "ye link download karo …" | Downloads mein aa jayega |
| "chrome kholo" | app khul jayega |
| "arijit singh chalao" | Apple Music se gaana |
| "volume 30 kar do" | volume set |
| "battery kitni hai" | battery status |
| "youtube pe flutter tutorial search karo" | browser mein search |
| "screen lock kar do" | Mac lock |

## Cloud wale features (OpenAI key ke saath)

Upar wala sab **bina key ke, bina internet ke** chalta hai — wahi is project ka
asli waada hai aur wo nahi badla. Neeche wale aath kaam ek local 8B model se
honge hi nahi: screenshot dekhna, bees step ka plan yaad rakhna, aur code
likhna. In teen cheezon ke liye key lagti hai.

Key nahi hai to ye aath skills catalog mein aati hi nahi — planner unhe dekhta
tak nahi, aur assistant waisa hi rehta hai jaisa pehle tha.

```bash
./run.sh key sk-...        # data/openai.key mein save ho jayegi
./launchd/restart.sh
```

Hatana ho to `./run.sh nokey`.

> `export OPENAI_API_KEY=...` se kaam **nahi** chalega jab server launchd se
> chal raha ho — launchd agent login shell se kuch inherit nahi karta, isliye
> key har process tak pahunchti hai siwaye usi ke jise chahiye. Isliye file.

| Aap bolo | Kya hoga |
|---|---|
| "downloads saaf karo aur badi files ki list do" | **mission** — kai step khud chalayega, har step ka result dekh ke agla decide karega |
| "jira kholo aur mera ticket assign karo" | **screen control** — screenshot dekh ke asli mouse-keyboard se click karega |
| "pata karo X kya hai phir uspe message likho" | **office** — 4 AI workers kaam baant lenge |
| "wo rent agreement kahan hai" | **life search** — aapki files matlab se dhoondega, filename se nahi |
| "aisi skill banao jo …" | **skill forge** — naya Python skill likhega, code dikhayega, turant load karega |
| "meeting ke notes lo" | **scribe** — sunta rahega, phir faisle + action items dega |
| — | **watcher** — har 5 min khud dekhta hai, sirf zaroori baat pe bolta hai |
| — | **missed call** — phone pe call miss hote hi bata dega |

Do cheezein saaf saaf:

- **Screen control** ko System Settings > Privacy & Security > **Accessibility**
  mein permission chahiye. Bina uske click post to ho jaate hain par kuch hota
  nahi — bilkul waisa dikhta hai jaise model galat jagah click kar raha ho.
- **Call uthana AI se nahi hoga.** Android kisi app ko call answer karne nahi
  deta, aur Termux:API mein recording ka koi rasta nahi. Jo ho sakta hai wo ho
  raha hai: miss hote hi pata chal jayega, kisne kiya pata chalega, aur SMS
  jawab bhej sakte ho.

Kharcha kam rakhne ke liye routing abhi bhi local Ollama karta hai. OpenAI
sirf tab chalta hai jab in aath mein se koi kaam ho.

### Model tiers, usage aur budget

Cloud calls model ka naam nahi, **tier** maangte hain — kaunsa model chalega
ye ek jagah (`server/models.py`) tay hota hai:

| Tier | Kaam | Default | Badalna ho to |
|---|---|---|---|
| `smart` | planning, screenshot, code | `gpt-4o` | `ASSISTANT_MODEL_SMART` |
| `fast` | roz ke cloud jawab | small wala | `ASSISTANT_MODEL_FAST` |
| `small` | timer wale kaam (watcher, drafting) | `gpt-4o-mini` | `ASSISTANT_MODEL_SMALL` |

Purane `ASSISTANT_GPT` / `ASSISTANT_GPT_SMALL` bhi chalte hain. Primary model
baar baar fail ho (429/5xx/network) to ek baar **fallback** model try hota
hai — default mein small tier; `ASSISTANT_MODEL_FALLBACK` se doosra model
chuno ya `none` likh ke band kar do. Galat request (400 jaise) pe fallback
nahi hota, wo doosre model pe bhi utni hi galat hai.

Har call ke tokens `data/usage.json` mein model-wise, din-wise likhe jaate
hain, aur server startup pe aaj ka usage print karta hai. Roz ka kharcha
rokna ho to ceiling lagao:

```bash
export ASSISTANT_DAILY_TOKEN_BUDGET=200000   # tokens per day, sab models mila ke
```

Default mein koi ceiling nahi hai — brake tabhi lagega jab aap lagao ge.
Ceiling hit hote hi cloud skills Hinglish mein mana kar deti hain aur local
assistant waise hi chalta rehta hai.

## Security

Ye system aapke device pe kuch bhi chala sakta hai, isliye teen taale lage hain:

1. **Owner key** — chat endpoint bina key ke 401 deta hai. Key `data/owner.key`
   mein hai aur server startup pe link ke saath print hoti hai.
2. **Device pairing** — har device ek one-time code se join karta hai aur uske
   badle permanent token milta hai. Token hashed store hota hai.
3. **Path sandbox** — assistant sirf Desktop, Documents, Downloads, Movies,
   Music, Pictures aur Developer ko chhoo sakta hai. `/etc`, `~/.ssh` waghera
   block hain, `..` se bhi bahar nahi nikal sakta.

Delete jaise kaam pehle confirmation maangte hain, aur `rm` ki jagah **Trash**
mein jaate hain — galti recover ho sakti hai.

## Android phone jodna

Phone pe (Play Store se nahi — **F-Droid** se):

1. **F-Droid** install karo — fdroid.org
2. F-Droid se **Termux** aur **Termux:API** — dono
3. Termux kholo aur server console pe jo line chhapi hai wo paste karo:

```
curl -s 'http://<mac-ip>:8765/setup.sh?key=<key>' | sh
```

Bas. Wo ek command sab kuch karti hai — python, termux-api, storage permission,
agent files, aur pairing. Uske baad phone pe:

```
cd ~/assistant-agent && python agent.py
```

> Play Store wala Termux purana hai aur `termux-api` usme kaam nahi karta.
> F-Droid se hi lena.

### Phone pe kya bol sakte ho

| Aap bolo | Kya hoga |
|---|---|
| "mummy ko call karo" | call — pehle confirm poochega |
| "papa ko message bhejo ki late aaunga" | SMS — pehle confirm |
| "naye message padho" | inbox sunayega |
| "arijit ka gaana chalao" | phone ki storage se |
| "torch on kar do" | flashlight |
| "phone ki battery kitni hai" | battery + temperature |
| "location batao" | GPS + maps link |
| "ye link download karo …" | Android download manager |

Call aur SMS dono **confirm maangte hain** — kisi galat aadmi ko call ya
message chala jaana wapas nahi ho sakta.

## iPhone jodna

iPhone **device nahi** banega — **controller** banega. Wajah: iOS kisi app ko
background mein hamesha chalne nahi deta, aur call/SMS/app control kisi bhi
third-party app ko allow nahi karta. Ye Apple ka system-level block hai.

Jo ho sakta hai, wo actually zyada kaam ka hai: **Siri se pura system chalana.**

```
"Hey Siri, Assistant"  ->  "Mac pe Chrome kholo"  ->  ho gaya
```

Server chalu karo aur console pe jo link chhapa hai wo **iPhone pe kholo**:

```
https://<mac-ip>:8765/ios?key=<key>
```

Us page pe teen cheezein hain, sab step-by-step:

1. **Chat app home screen pe** — Safari se Add to Home Screen, apna icon mil jayega
2. **Certificate trust** — HTTPS on ho to Shortcuts self-signed cert reject karta
   hai, isliye ek baar install karna padta hai (page pe button hai)
3. **Siri Shortcut** — 5 action ka shortcut; URL aur key page pe copy button ke
   saath diye hain, kuch type nahi karna

Shortcut ke liye server pe alag endpoint hai — `/ask` — jo plain text leta hai
aur plain text deta hai. Shortcuts ko JSON parse karwane se ek extra action
banana padta, aur wahi wo jagah hai jahan aadmi haar ke shortcut banana chhod
deta hai.

### iPhone se kya bol sakte ho

Sab kuch jo Mac ya Android kar sakte hain:

| Bolo | Kahan hoga |
|---|---|
| "Mac pe Chrome kholo" | Mac |
| "Downloads mein kya hai" | Mac |
| "Volume 30 kar do" | Mac |
| "Mummy ko call karo" | Android phone |
| "Phone ki battery kitni hai" | Android phone |

iPhone **khud** pe kuch nahi hoga — na call, na SMS, na app control.

## Do device, ek assistant

Dono connected ho to device ka naam le lo:

```
"mac ki battery kitni hai"      -> Mac
"phone ki battery kitni hai"    -> phone
"battery kitni hai"             -> poochega kis device ki
```

Naam na lo aur dono kar sakte ho, to assistant guess nahi karta — poochta hai.

## Device manage karna

```bash
./run.sh devices              # kaun kaun paired hai, kaun online
./run.sh revoke <device-id>   # phone kho gaya? token turant band
```

Revoke turant lagu hota hai — chalta hua connection bhi kat jaata hai.

## Nayi skill add karna

`agents/mac/skills/` (ya `agents/android/skills/`) mein kisi bhi file mein:

```python
@skill("skill_ka_naam", "AI ke liye ye kya karta hai", {"arg": "arg kya hai"})
def skill_ka_naam(arg="") -> str:
    return "kya hua wo yahan"
```

Agent restart karo — bas. Server aur brain apne aap pick kar lenge.

Kuch data delete karta ho to `dangerous=True` lagao; tab pehle confirmation maangega.

## Structure

```
server/     brain (Ollama), hub (device routing), auth, web UI
            cloud.py — jo bhi OpenAI maangta hai, sab ek jagah
            autopilot / computer / office / lifesearch / forge / scribe / watcher
agents/mac/ Mac agent + uski skills (control.py = mouse-keyboard)
            skills/plugins/ — jo skills model ne likhi hain
shared/     wire protocol dono ke beech
data/       device tokens, owner key, life index, meeting notes (git mein nahi)
```

## Awaaz se baat karo

Chat page pe **🎙 button** hai — dabao, bolo, phir dabao. Transcription isi Mac
pe hoti hai (Whisper), koi audio bahar nahi jaata. Header mein **"awaaz"**
checkbox on karo to jawab bol ke bhi sunayega.

Pehli baar Whisper model download hoga (~500MB). Uske baad har command ~4 second.

### Phone pe mic chahiye to HTTPS chahiye

Browser mic sirf "secure context" mein deta hai. Mac pe `127.0.0.1` secure
maana jaata hai, par phone jab `192.168.x.x` pe aata hai to nahi — mic maangne
se pehle hi block ho jaata hai.

```bash
./run.sh https        # certificate banao
./launchd/restart.sh  # server restart
```

Phone pe pehli baar warning aayegi — **Advanced > Proceed** dabao, ek hi baar.
Certificate self-signed hai; uska kaam sirf browser ko santusht karna hai.
Asli security device token aur owner key hai, wo dono waise hi lage rehte hain.

Wapas hatana ho to `./run.sh nohttps`. Agents dono taraf khud adjust kar lete
hain — re-pair karne ki zarurat nahi.

## Auto-start

```bash
./launchd/install.sh     # Mac ke saath khud chalu
./launchd/restart.sh     # nayi skill add karne ke baad
./launchd/uninstall.sh   # hatana
```

Server aur agent alag-alag chalte hain, taki agent restart karne pe baaki
devices na tootein. Crash ho to launchd apne aap wapas chalu kar deta hai.

Logs: `tail -f data/logs/*.log`

## Test

```bash
./run.sh test
```

275+ test chalte hain:

| Suite | Kya check karta hai |
|---|---|
| `tests/test_brain.py` (22) | planning, fabrication guard, device routing, JSON parsing |
| `test_integration.py` (13) | asli server + asli agent + asli skills, model stub karke |
| `tests/test_android.py` (35) | saare Android skills, nakli Termux pe |
| `tests/test_cloud.py` (55) | cloud half — generated code ka review, click coordinates, index consistency, bina key ke sab chhupa rehna. Ek bhi OpenAI call nahi jaati. |
| `tests/test_models.py` (36) | model tiers, usage ledger, daily budget brake, fallback aur Retry-After — sab nakli transport pe, ek bhi asli call nahi. |

`test_integration.py` mein iPhone wale surfaces bhi hain — `/ask` ka plain text
jawab, `/ios` page ka har placeholder bhara hua hona, icon, manifest, aur ye ki
bina owner key ke sab 401 dete hain.

## Ek zaroori design note

8B model kabhi-kabhi device ka sawaal apne se jawab de deta tha — "battery 85%"
jabki asli 91% thi. Sirf prompt se ye band nahi hua.

Isliye ab **deterministic guard** hai: agar model koi skill nahi chalata aur
uske jawab mein koi digit hai, to wo jawab reject ho jaata hai. Ek baar wapas
poocha jaata hai, aur dobara bhi jhooth bole to owner tak ek honest
"ye main bina check kiye nahi bata sakta" jaata hai.

Device ka koi bhi fact sirf skill chalne se aata hai. Model use bana nahi
sakta. — `server/brain.py`

## Aage kya

- WhatsApp reply — Android Accessibility Service chahiye, Python se nahi hoga
  (Kotlin app banana padega)
- Zyada skills — jo bhi chahiye, `skills/` mein ek function add karna hai
