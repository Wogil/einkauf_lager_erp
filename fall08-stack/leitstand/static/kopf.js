// Gemeinsame Kopfzeile für alle Leitstand-Seiten.
// Einbinden direkt nach <body>: <header id="kopf"></header><script src="/static/kopf.js"></script>
// Zeile 1: Marke, Werkzeuge-Menü, Konto-Menü. Zeile 2: Reiter, nach Bereichen gruppiert.
(() => {
  const BEREICHE = [
    {name: 'Rechnungsprüfung', reiter: [
      {id: 'durchlauf', href: '/#durchlauf', text: 'Durchlauf'},
      {id: 'vergleich', href: '/#vergleich', text: 'Musterlösung'},
      {id: 'ki', href: '/#ki', text: 'KI-Anfragen'},
      {id: 'grenzwerte', href: '/grenzwerte', text: 'Grenzwerte'},
    ]},
    {name: 'KI-Modelle', reiter: [
      {id: 'benchmark', href: '/benchmark', text: 'Modellvergleich'},
      {id: 'modelle', href: '/modelle', text: 'Modelle & Schlüssel'},
    ]},
  ];

  const css = `
  header.lk { background:var(--karte); border-bottom:1px solid var(--linie); position:sticky; top:0; z-index:20; }
  .lk-innen { max-width:1240px; margin:0 auto; padding:0 16px; }
  .lk-oben { display:flex; align-items:center; gap:8px; min-height:52px; }
  .lk-marke { display:flex; align-items:center; gap:10px; text-decoration:none; color:var(--text); font-weight:700; font-size:15px; white-space:nowrap; margin-right:auto; }
  .lk-logo { width:26px; height:26px; border-radius:7px; background:var(--akzent); color:var(--akzent-text); display:grid; place-items:center; font-size:11px; font-weight:800; letter-spacing:-.02em; }
  .lk-marke span { color:var(--leise); font-weight:500; }
  .lk-menue { position:relative; }
  .lk-menue > summary { list-style:none; display:flex; align-items:center; gap:7px; height:34px; padding:0 10px; border-radius:8px; cursor:pointer;
                        color:var(--text); font-weight:600; white-space:nowrap; user-select:none; -webkit-user-select:none; }
  .lk-menue > summary::-webkit-details-marker { display:none; }
  .lk-menue > summary:hover, .lk-menue[open] > summary { background:var(--flaeche); }
  .lk-menue > summary:focus-visible, .lk-pop a:focus-visible, .lk-reiter:focus-visible, .lk-marke:focus-visible { outline:2px solid var(--text); outline-offset:2px; }
  .lk-menue > summary.aktiv { background:var(--flaeche); }
  .lk-pfeil { width:12px; height:12px; color:var(--leise); transition:transform .15s ease; }
  .lk-menue[open] .lk-pfeil { transform:rotate(180deg); }
  .lk-ikon { width:16px; height:16px; color:var(--leise); flex:none; }
  .lk-avatar { width:26px; height:26px; border-radius:50%; background:var(--flaeche); border:1px solid var(--linie); display:grid; place-items:center;
               font-size:11px; font-weight:700; color:var(--text); flex:none; }
  .lk-pop { position:absolute; right:0; top:calc(100% + 6px); min-width:250px; background:var(--karte); border:1px solid var(--linie); border-radius:12px;
            box-shadow:0 10px 30px rgba(0,0,0,.12); padding:6px; z-index:45; }
  .lk-pop-kopf { padding:8px 10px 10px; border-bottom:1px solid var(--linie); margin:-6px -6px 6px; padding-top:12px; padding-left:16px; padding-right:16px; }
  .lk-pop-kopf b { display:block; }
  .lk-pop-kopf small, .lk-pop-titel { color:var(--leise); font-size:12px; }
  .lk-pop-titel { padding:6px 10px 4px; font-weight:600; text-transform:uppercase; letter-spacing:.05em; font-size:11px; }
  .lk-pop a { display:flex; align-items:center; gap:10px; padding:7px 10px; border-radius:8px; text-decoration:none; color:var(--text); font-weight:600; }
  .lk-pop a:hover { background:var(--flaeche); }
  .lk-pop a span { display:flex; flex-direction:column; min-width:0; flex:1; }
  .lk-pop a small { color:var(--leise); font-weight:400; font-size:12px; }
  .lk-pop a .lk-extern { color:var(--leise); font-weight:400; flex:none; }
  .lk-pop hr { border:0; border-top:1px solid var(--linie); margin:6px -6px; }
  .lk-pop a.lk-weg { color:var(--rot, var(--krit, #b42318)); }
  .lk-unten { display:flex; align-items:stretch; overflow-x:auto; scrollbar-width:none; margin:0 -16px; padding:0 16px; }
  .lk-unten::-webkit-scrollbar { display:none; }
  .lk-bereich { display:flex; align-items:stretch; gap:2px; }
  .lk-bereich + .lk-bereich { margin-left:12px; padding-left:12px; position:relative; }
  .lk-bereich + .lk-bereich::before { content:''; position:absolute; left:0; top:11px; bottom:11px; width:1px; background:var(--linie); }
  .lk-bereichsname { align-self:center; font-size:11px; font-weight:600; letter-spacing:.05em; text-transform:uppercase; color:var(--leise); padding-right:6px; white-space:nowrap; }
  .lk-reiter { position:relative; display:flex; align-items:center; padding:9px 10px 11px; text-decoration:none; color:var(--text2, var(--leise)); font-weight:600; white-space:nowrap; border-radius:6px 6px 0 0; }
  .lk-reiter:hover { color:var(--text); }
  .lk-reiter[aria-current="page"] { color:var(--text); }
  .lk-reiter[aria-current="page"]::after { content:''; position:absolute; left:10px; right:10px; bottom:-1px; height:2px; border-radius:2px; background:var(--text); }
  @media (max-width: 760px) {
    .lk-bereichsname, .lk-name, .lk-werkzeug-text { display:none; }
    .lk-menue > summary { padding:0 8px; }
  }
  @media (max-width: 640px) { header.lk { position:static; } .lk-pop { position:fixed; left:12px; right:12px; top:56px; min-width:0; } }
  @media (prefers-reduced-motion: reduce) { .lk-pfeil { transition:none; } }
  `;

  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const pfeil = '<svg class="lk-pfeil" viewBox="0 0 12 12" aria-hidden="true"><path d="M3 4.5 6 7.5 9 4.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const raster = '<svg class="lk-ikon" viewBox="0 0 16 16" aria-hidden="true"><g fill="none" stroke="currentColor" stroke-width="1.5"><rect x="2" y="2" width="5" height="5" rx="1.2"/><rect x="9" y="2" width="5" height="5" rx="1.2"/><rect x="2" y="9" width="5" height="5" rx="1.2"/><rect x="9" y="9" width="5" height="5" rx="1.2"/></g></svg>';

  function aktuell() {
    const p = location.pathname.replace(/\/+$/, '');
    if (p === '/benchmark') return 'benchmark';
    if (p === '/modelle') return 'modelle';
    if (p === '/grenzwerte') return 'grenzwerte';
    return (location.hash.slice(1).split('/')[0]) || 'durchlauf';
  }

  function zeichnen(info) {
    const kopf = document.getElementById('kopf');
    if (!kopf) return;
    const L = info?.links || {};
    const ich = info?.ich || null;
    const name = ich ? (ich.anzeige || ich.name || '') : '';
    const kuerzel = name.split(/[\s._-]+/).filter(Boolean).slice(0, 2).map(w => w[0].toUpperCase()).join('') || '?';
    const extern = (href, titel, text) => href
      ? `<a href="${esc(href)}" target="_blank" rel="noopener"><span>${titel}<small>${text}</small></span><span class="lk-extern" aria-hidden="true">↗</span></a>` : '';
    const werkzeuge = [
      extern(L.n8n && L.n8n + '/home/workflows', 'n8n', 'Workflows bearbeiten'),
      extern(L.n8n && L.n8n + '/home/executions', 'n8n Ausführungen', 'Letzte Workflow-Läufe'),
      extern(L.mailpit && L.mailpit + '/', 'Mailpit', 'Postfach der Testumgebung'),
      extern(L.pruefdienst && L.pruefdienst + '/docs', 'Prüfdienst-API', 'Schnittstellen ausprobieren'),
    ].join('');

    kopf.className = 'lk';
    kopf.innerHTML = `
      <div class="lk-innen">
        <div class="lk-oben">
          <a class="lk-marke" href="/#durchlauf"><span class="lk-logo" aria-hidden="true">F08</span>Fall 08 <span>Leitstand</span></a>
          ${werkzeuge ? `<details class="lk-menue">
            <summary aria-label="Werkzeuge">${raster}<span class="lk-werkzeug-text">Werkzeuge</span>${pfeil}</summary>
            <div class="lk-pop" role="menu"><div class="lk-pop-titel">Öffnet in neuem Tab</div>${werkzeuge}</div>
          </details>` : ''}
          <details class="lk-menue" id="lk-konto">
            <summary aria-label="Konto${name ? ': ' + esc(name) : ''}"><span class="lk-avatar" aria-hidden="true">${esc(kuerzel)}</span><span class="lk-name">${esc(name || 'Konto')}</span>${pfeil}</summary>
            <div class="lk-pop" role="menu">
              ${ich ? `<div class="lk-pop-kopf"><b>${esc(name)}</b><small>${ich.admin ? 'Admin' : 'Mitglied'}${ich.name && ich.name !== name ? ' · ' + esc(ich.name) : ''}</small></div>` : ''}
              <a href="/#team" data-reiter="team"><span>Team &amp; Zugänge<small>${ich?.admin ? 'Zugänge anlegen und verwalten' : 'Eigenen Zugang ansehen'}</small></span></a>
              ${info?.anmeldung ? `<hr><a href="/logout" class="lk-weg"><span>Abmelden</span></a>` : ''}
            </div>
          </details>
        </div>
        <nav class="lk-unten" aria-label="Hauptnavigation">
          ${BEREICHE.map(b => `<div class="lk-bereich" role="group" aria-label="${esc(b.name)}">
            <span class="lk-bereichsname" aria-hidden="true">${esc(b.name)}</span>
            ${b.reiter.map(r => `<a class="lk-reiter" id="tab-${r.id}" href="${r.href}" data-reiter="${r.id}">${esc(r.text)}</a>`).join('')}
          </div>`).join('')}
        </nav>
      </div>`;
    markieren();
  }

  function markieren() {
    const a = aktuell();
    document.querySelectorAll('#kopf .lk-reiter').forEach(e => e.setAttribute('aria-current', e.dataset.reiter === a ? 'page' : 'false'));
    document.querySelector('#lk-konto > summary')?.classList.toggle('aktiv', a === 'team');
    document.querySelector('#kopf .lk-reiter[aria-current="page"]')?.scrollIntoView({block: 'nearest', inline: 'nearest'});
  }

  const stil = document.createElement('style');
  stil.textContent = css;
  document.head.appendChild(stil);
  zeichnen(null);

  window.LEITSTAND_INFO = fetch('/api/info', {headers: {Accept: 'application/json'}})
    .then(r => r.ok ? r.json() : null).catch(() => null);
  window.LEITSTAND_INFO.then(info => { if (info) zeichnen(info); });

  addEventListener('hashchange', markieren);
  // Menüs: nur eines offen, schließen bei Klick daneben, Escape oder Klick auf einen Eintrag
  document.addEventListener('click', e => {
    document.querySelectorAll('#kopf details.lk-menue[open]').forEach(d => {
      if (!d.contains(e.target) || e.target.closest('.lk-pop a')) d.open = false;
    });
  });
  document.addEventListener('toggle', e => {
    const d = e.target;
    if (d.matches?.('#kopf details.lk-menue') && d.open)
      document.querySelectorAll('#kopf details.lk-menue[open]').forEach(x => { if (x !== d) x.open = false; });
  }, true);
  document.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    const offen = document.querySelector('#kopf details.lk-menue[open]');
    if (offen) { offen.open = false; offen.querySelector('summary').focus(); }
  });
})();
