# Workspace Skill: `French_Artifact_UI_Kit`

Create under **Workspace -> Skills -> Create** with name `French_Artifact_UI_Kit` and bind it to `pruefungs-trainer`.

```html
<!-- Reusable French Accent Bar + SpeechSynthesis Pattern for Open WebUI Artifacts -->
<!-- Runs cleanly inside a null-origin srcdoc iframe (zero localStorage / fetch calls). -->
<div class="accent-bar" id="accentBar"></div>
<input type="text" id="frInput" autocomplete="off" spellcheck="false" placeholder="Antwort auf Französisch..." />
<button type="button" id="speakBtn">Audio Écouter</button>

<script>
  let activeInput = document.getElementById('frInput');
  document.querySelectorAll('input[type="text"], textarea').forEach(el => {
    el.addEventListener('focus', () => { activeInput = el; });
  });

  const accents = ['é','è','ê','ë','à','â','ù','û','î','ï','ô','ç','œ','’','«','»'];
  const bar = document.getElementById('accentBar');
  accents.forEach(ch => {
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = ch;
    btn.style.cssText = 'min-width:36px;height:38px;margin:2px;font-size:17px;cursor:pointer;border-radius:6px;border:1px solid #ccc;background:#f8f9fa;';
    btn.addEventListener('mousedown', e => e.preventDefault());
    btn.addEventListener('click', () => {
      if (!activeInput) return;
      const start = activeInput.selectionStart ?? activeInput.value.length;
      const end = activeInput.selectionEnd ?? activeInput.value.length;
      activeInput.value = activeInput.value.slice(0, start) + ch + activeInput.value.slice(end);
      activeInput.selectionStart = activeInput.selectionEnd = start + ch.length;
      activeInput.focus();
    });
    bar.appendChild(btn);
  });

  function normalizeFr(str) {
    return str.trim().replace(/[’‘`]/g, "'").replace(/\s+/g, ' ').toLowerCase();
  }

  let frVoice = null;
  function loadFrVoice() {
    try {
      if (!('speechSynthesis' in window)) return;
      const voices = window.speechSynthesis.getVoices() || [];
      frVoice = voices.find(v => v.lang === 'fr-FR' && v.name.includes('Multilingual'))
             || voices.find(v => v.lang && v.lang.startsWith('fr')) || null;
    } catch (_) {}
  }
  if ('speechSynthesis' in window) {
    loadFrVoice();
    window.speechSynthesis.onvoiceschanged = loadFrVoice;
  }

  function speakFrench(text) {
    try {
      if (!('speechSynthesis' in window)) return;
      window.speechSynthesis.cancel();
      const u = new SpeechSynthesisUtterance(text);
      u.lang = 'fr-FR';
      u.rate = 0.88;
      if (frVoice) u.voice = frVoice;
      window.speechSynthesis.speak(u);
    } catch (_) {}
  }
</script>
```
