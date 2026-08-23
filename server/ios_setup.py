"""The iPhone setup page.

iOS cannot run an agent, so the iPhone joins this system as a controller
rather than as a device: Siri takes the sentence, the server plans it, and
some other device carries it out. Everything here is something the owner has
to do by hand on the phone -- Apple gives no way to install a shortcut or
trust a certificate programmatically -- so the page's whole job is to make
those steps unambiguous and to fill in the URL and key so nothing has to be
typed from memory.
"""

import html


PAGE = """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>iPhone setup</title>
<style>
  :root {{ color-scheme: light dark; --bg:#faf9f7; --fg:#1a1a1a; --card:#fff;
          --line:#e5e2dd; --accent:#2b6cb0; --dim:#6b6b6b; --warn:#8a5a00;
          --warnbg:#fff8e6; }}
  @media (prefers-color-scheme: dark) {{
    :root {{ --bg:#16181d; --fg:#e8e6e3; --card:#1f2229; --line:#2f333c;
            --accent:#4a9eff; --dim:#9a9a9a; --warn:#e0b050; --warnbg:#2a2418; }}
  }}
  * {{ box-sizing:border-box; }}
  body {{ margin:0; background:var(--bg); color:var(--fg);
         font:16px/1.6 -apple-system, BlinkMacSystemFont, sans-serif;
         padding:max(20px, env(safe-area-inset-top)) 18px
                 max(28px, env(safe-area-inset-bottom)); }}
  main {{ max-width:640px; margin:0 auto; }}
  h1 {{ font-size:24px; margin:0 0 6px; }}
  .sub {{ color:var(--dim); margin:0 0 26px; font-size:15px; }}
  h2 {{ font-size:17px; margin:32px 0 10px; display:flex; align-items:center;
       gap:9px; }}
  .n {{ background:var(--accent); color:#fff; width:25px; height:25px;
       border-radius:50%; display:inline-flex; align-items:center;
       justify-content:center; font-size:13px; font-weight:600; flex:none; }}
  .card {{ background:var(--card); border:1px solid var(--line);
          border-radius:12px; padding:15px 17px; margin:0 0 14px; }}
  ol, ul {{ margin:0; padding-left:20px; }}
  li {{ margin:7px 0; }}
  code {{ font-family:ui-monospace, SFMono-Regular, Menlo, monospace;
         font-size:13.5px; background:var(--bg); border:1px solid var(--line);
         padding:2px 6px; border-radius:5px; word-break:break-all; }}
  .copy {{ display:block; width:100%; text-align:left; background:var(--bg);
          border:1px solid var(--line); border-radius:9px; padding:11px 13px;
          font-family:ui-monospace, Menlo, monospace; font-size:13px;
          color:var(--fg); word-break:break-all; cursor:pointer;
          margin:9px 0 4px; }}
  .copy:active {{ background:var(--accent); color:#fff; }}
  .hint {{ font-size:12.5px; color:var(--dim); margin:0 0 12px; }}
  .warn {{ background:var(--warnbg); border:1px solid var(--warn);
          border-radius:10px; padding:13px 15px; margin:14px 0;
          font-size:14.5px; }}
  .warn b {{ color:var(--warn); }}
  a.big {{ display:block; text-align:center; background:var(--accent);
          color:#fff; padding:14px; border-radius:11px; font-weight:600;
          text-decoration:none; margin:12px 0; }}
  .no {{ color:var(--dim); font-size:14px; }}
</style>

<main>
<h1>iPhone setup</h1>
<p class="sub">iPhone device nahi banega — <b>controller</b> banega. Siri se
bologe, kaam Mac ya Android pe hoga.</p>

<div class="warn">
<b>Pehle ye jaan lo.</b> iPhone se aap Mac aur Android control kar paoge.
Par iPhone <i>khud</i> pe call, SMS ya app control nahi hoga — Apple kisi bhi
app ko ye karne nahi deta. Ye meri limitation nahi, iOS ki hai.
</div>

<h2><span class="n">1</span> Chat app home screen pe</h2>
<div class="card">
<a class="big" href="{base}/?key={key}">Chat kholo</a>
<ol>
  <li>Upar wala button dabao — Safari mein khulega</li>
  <li>Neeche <b>Share</b> button (⬆️) dabao</li>
  <li><b>Add to Home Screen</b> chuno</li>
</ol>
<p class="hint">Ab ye asli app jaisa dikhega — apna icon, apni screen.</p>
</div>

{cert_section}

<h2><span class="n">{shortcut_step}</span> Siri Shortcut banao</h2>
<div class="card">
<p style="margin:0 0 10px">Ye asli cheez hai. Iske baad bas
<b>"Hey Siri, Assistant"</b> bolna hai.</p>
<ol>
  <li><b>Shortcuts</b> app kholo → <b>+</b> dabao</li>
  <li><b>Add Action</b> → search karo <b>Dictate Text</b> → add karo</li>
  <li>Phir <b>Get Contents of URL</b> add karo, aur usme:
    <ul>
      <li><b>URL</b> — ye paste karo (dabane pe copy ho jayega):
        <button class="copy" onclick="cp(this,'{base}/ask')">{base}/ask</button>
      </li>
      <li><b>Method</b> → <code>POST</code></li>
      <li><b>Headers</b> → <b>Add new header</b>:<br>
        Key: <code>X-Owner-Key</code><br>
        Value:
        <button class="copy" onclick="cp(this,'{key}')">{key}</button>
      </li>
      <li><b>Request Body</b> → <code>Form</code> → <b>Add new field</b>:<br>
        Key: <code>q</code><br>
        Value: <b>Dictated Text</b> chuno (keyboard ke upar variable bar se)
      </li>
    </ul>
  </li>
  <li><b>Speak Text</b> add karo — Text mein <b>Contents of URL</b> chuno</li>
  <li>Upar naam rakho: <b>Assistant</b> → <b>Done</b></li>
</ol>
</div>

<h2><span class="n">{test_step}</span> Test karo</h2>
<div class="card">
<p style="margin:0 0 8px">Bolo:</p>
<ul>
  <li><b>"Hey Siri, Assistant"</b></li>
  <li>Phir bolo: <i>"Mac ki battery kitni hai"</i></li>
</ul>
<p class="hint">Jawab bol ke sunayega. Agar kuch na ho — Mac aur iPhone same
wifi pe hone chahiye, aur Mac pe server chalu hona chahiye.</p>
</div>

<h2>Aur kya bol sakte ho</h2>
<div class="card">
<ul>
  <li>"Mac pe Chrome kholo"</li>
  <li>"Downloads mein kya hai"</li>
  <li>"Volume 30 kar do"</li>
  <li>"Phone ki battery kitni hai"</li>
  <li>"Mummy ko call karo" <span class="no">— Android phone se</span></li>
</ul>
</div>
</main>

<script>
function cp(button, text) {{
  navigator.clipboard.writeText(text);
  const was = button.textContent;
  button.textContent = 'copy ho gaya';
  setTimeout(() => {{ button.textContent = was; }}, 1200);
}}
</script>
"""

CERT_SECTION = """<h2><span class="n">2</span> Certificate trust karo</h2>
<div class="card">
<p style="margin:0 0 10px">Server HTTPS pe hai. Shortcuts self-signed
certificate ko reject kar deta hai, isliye ise ek baar trust karna padega.</p>
<a class="big" href="{base}/cert">Certificate download karo</a>
<ol>
  <li>Download ke baad <b>Settings</b> kholo — upar
      <b>Profile Downloaded</b> dikhega, use dabao → <b>Install</b></li>
  <li>Phir <b>Settings → General → About → Certificate Trust Settings</b></li>
  <li><b>Assistant</b> ke saamne wala switch <b>on</b> karo</li>
</ol>
<p class="hint">Ye certificate sirf aapke Mac ke liye hai, sirf aapke wifi pe.
Iska kaam Safari aur Shortcuts ko santusht karna hai — asli security to
owner key aur device token hai.</p>
</div>
"""

NO_CERT_SECTION = """<h2><span class="n">2</span> HTTPS band hai</h2>
<div class="card">
<p style="margin:0">Server plain HTTP pe chal raha hai. Siri Shortcut aise bhi
kaam karega. Sirf ek cheez nahi chalegi — <b>phone ke browser ka mic</b>,
kyunki browser secure page ke bina mic nahi deta.</p>
<p class="hint" style="margin:10px 0 0">Wo bhi chahiye to Mac pe chalao:
<code>./run.sh https</code> — phir ye page dobara kholo.</p>
</div>
"""


def page(base_url: str, key: str) -> str:
    secure = base_url.startswith("https://")
    safe_base = html.escape(base_url, quote=True)
    safe_key = html.escape(key, quote=True)
    cert = (CERT_SECTION.format(base=safe_base) if secure else NO_CERT_SECTION)
    return PAGE.format(
        base=safe_base,
        key=safe_key,
        cert_section=cert,
        shortcut_step=3,
        test_step=4,
    )
