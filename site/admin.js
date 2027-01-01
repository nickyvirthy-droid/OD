/* ==========================================================================
   OMEGA DRAKON • PAINEL
   Arquivo: site/admin.js
   Descrição: JS do painel (/dashboard, /admin, /chat) — saiu das strings
              gigantes do Python em 23/10 (dívida técnica §4, item 6) e
              vive aqui como arquivo REAL: editável, `node --check`
              direto e servido estático por /site/{file}.
              Uma seção — formato-Órion: herói, KPIs, barra lateral e
              glifos. (A seção od-tema — 3 estados do tema + sincronia
              com a conta — saiu em 14/12/2026 por ordem do dono: tema
              fixo escuro, sem botão; sem tema não há o que sincronizar.)
              O servidor injeta esta tag ANTES do <script> da página
              (`_com_tema` em integrations/api/server.py): script clássico
              bloqueia, então a ordem é garantida — window.odFormato
              existe quando o script da página roda.
   Interface Viva: Nicky Virthy
   Arquiteto: Alex Projeti
   ======================================================================== */

/* ===== SEÇÃO: od-formato-orion ===== */
(function () {
  'use strict';
  /* od-formato-orion-js — fonte única, injetada pelo _com_tema. Saudação por
     período, relógio de São Paulo, pill de estado e KPIs — tudo lendo as
     MESMAS fontes de sempre (health / version / actions / stats). Sem
     resposta o campo fica "—" (nunca verde de mentira); falha daqui nunca
     derruba a página (try/catch). O /admin repassa os dados do loadSystem
     via pintar(); o /dashboard (todos os usuários) busca sozinho. */
  var nome = "";

  function saudacao() {
    var h = new Date().getHours();
    return h < 5 ? "Boa madrugada" : h < 12 ? "Boa manhã" : h < 18 ? "Boa tarde" : "Boa noite";
  }

  function fmtUptime(s) {
    if (s == null) return "—";
    var d = Math.floor(s / 86400), h = Math.floor((s % 86400) / 3600),
        m = Math.floor((s % 3600) / 60);
    return (d ? d + "d " : "") + (h ? h + "h " : "") + m + "m";
  }

  function cabecalhos() {
    var h = {};
    try {
      var t = localStorage.getItem("od_session_token");
      var k = localStorage.getItem("od_api_key");
      if (t) h["Authorization"] = "Bearer " + t;
      else if (k) h["X-API-Key"] = k;
    } catch (e) {}
    return h;
  }

  function relogio() {
    var el = document.getElementById("odRelogio");
    if (!el) return;
    el.textContent = new Date().toLocaleTimeString("pt-BR", {
      timeZone: "America/Sao_Paulo", hour12: false
    });
  }

  function pintar(health, stats, acoes) {
    try {
      var ola = document.getElementById("odOla");
      if (!ola) return;  // página sem o cabeçalho (ex.: chat)
      ola.textContent = saudacao() + (nome ? ", " + nome : "");
      document.getElementById("odData").textContent =
        new Date().toLocaleDateString("pt-BR", {
          weekday: "long", day: "2-digit", month: "long", year: "numeric"
        });
      var vivo = !!(health && health.ok);
      var on = document.getElementById("odOn");
      on.className = "pill" + (vivo ? " ok" : " err");
      on.innerHTML = '<span class="od-ponto' + (vivo ? "" : " err") + '"></span>' +
        (vivo ? "ONLINE" : "DEGRADADO");
      var up = (health && health.uptime_s != null) ? health.uptime_s : null;
      if (stats && stats.uptime_s != null) up = stats.uptime_s;
      var upTxt = fmtUptime(up);
      document.getElementById("kpiUptime").textContent = upTxt;
      var chipUp = document.getElementById("odChipUptime");
      if (chipUp) chipUp.textContent = "uptime " + upTxt;
      document.getElementById("kpiAcoes").textContent =
        acoes && acoes.count != null ? acoes.count : "—";
      var nt = stats && stats.nomad_tools;
      document.getElementById("kpiStack").textContent = nt ? nt.up + "/" + nt.total : "—";
      var chipSt = document.getElementById("odChipStack");
      if (chipSt) chipSt.textContent = nt ? "stack " + nt.up + "/" + nt.total : "stack —";
      var ch = (health && health.checks) || {};
      var nomes = Object.keys(ch);
      var bons = nomes.filter(function (n) { return ch[n] && ch[n].ok; }).length;
      document.getElementById("kpiChecks").textContent =
        nomes.length ? bons + "/" + nomes.length : "—";
      var saude = document.getElementById("odSaude");
      if (nomes.length && bons === nomes.length) {
        saude.textContent = "Tudo verde";
      } else if (nomes.length) {
        saude.textContent = bons + " ok · " + (nomes.length - bons) + " alerta";
      }
      document.getElementById("odSaudeDet").textContent =
        nomes.length + " checks · " + ((health && health.status) || "?");
      // Card do tempo (107ª): stats.clima vem do /dashboard/stats (HA
      // local, cache 5 min). Sem dado honesto, o card mostra "—".
      var tempo = document.getElementById("odTempo");
      if (tempo) {
        var cl = stats && stats.clima;
        var tempoDet = document.getElementById("odTempoDet");
        if (cl && cl.ok) {
          tempo.textContent = cl.temp != null
            ? String(cl.temp).replace(".", ",") + "°" : "—";
          if (tempoDet) {
            tempoDet.textContent = (cl.condicao_pt || "") +
              (cl.umidade != null ? " · " + cl.umidade + "% umidade" : "");
          }
        } else {
          tempo.textContent = "—";
          if (tempoDet) tempoDet.textContent = "tempo indisponível";
        }
      }
    } catch (e) { /* enfeite vivo: a falha dele não derruba a página */ }
  }

  function buscarJson(url, auth) {
    return fetch(url, auth ? { headers: cabecalhos() } : undefined)
      .then(function (r) { return r.ok ? r.json() : null; })
      .catch(function () { return null; });
  }

  function atualizar() {
    if (!document.getElementById("odOla")) return Promise.resolve();
    return Promise.all([
      buscarJson("/health", true),          // autenticada (o /health exige
                                             // credencial — sem ela vinha
                                             // 401 e a pílula mentia
                                             // DEGRADADO; auditoria 25/12)
      buscarJson("/dashboard/stats", true), // dono: uptime/stack (403 vira null)
      buscarJson("/actions", true)          // catálogo (contagem)
    ]).then(function (r) { pintar(r[0], r[1], r[2]); });
  }

  function versao() {
    buscarJson("/app/version").then(function (d) {
      if (!d || !d.version) return;
      var el = document.getElementById("odVer");
      if (el) el.textContent = "v" + d.version;
      var build = document.getElementById("odChipBuild");
      if (build) build.textContent = "build " + (d.version_code || "");
    });
  }

  /* --- Menu lateral (2026-10-20, formato Órion do dono) ------------------
     Barra fixa à esquerda (marca, itens, ☰ de recolher) como na
     referência. Montada AQUI, na fonte única: as TRÊS páginas recebem
     (pedido do dono em 20/10: "chat também pode manter o menu lateral")
     — no /chat só não há herói/KPIs/relogio, porque ele mantém o próprio
     cabeçalho. Itens sempre presentes: Painel, Chat, Site — o Admin só
     entra para papel admin: em /dashboard e /admin o quemAmI da página
     repassa o papel em odFormato.nome; no /chat, quem pergunta é o
     próprio FORMATO (papelChat — a página não tem quemAmI). Estado
     recolhido no localStorage, como no site. */
  function papelChat() {
    var temSessao = false;
    try { temSessao = !!localStorage.getItem("od_session_token"); } catch (e) {}
    if (!temSessao) return;      // anônimo: sem ida à API, sem item Admin
    buscarJson("/auth/me", true).then(function (d) {
      if (d && d.role === "admin") { lateralAdmin(); lateralFerramentas(); }
    });
  }
  // 25/12, ordem do dono (correção no mesmo dia: quando ele disse
  // "Rádio primeiro" era o BOTÃO do player — que já nasce acima dos
  // links, entre a marca e o menu —, não o link da ferramenta): os TRÊS
  // principais no topo (Site, Admin, Painel) e o resto em A-Z. Como o
  // menu nasce em três levas (base sempre; admin e ferramentas só com
  // o papel), quem entra depois é posicionado por data-ordem
  // (lateralInserir), sem redesenhar o que já está na tela.
  // 30/12 (ordem do dono): nomes padronizados "Português (Ferramenta)" no
  // menu e nas pílulas — ex.: Inventário (HomeBox), Caderno (FlatNotes). A
  // ordem A-Z continua a mesma (Dados fica depois de Curadoria; Inventário
  // depois de Curadoria e antes de Legado, como CyberChef/Homebox antes).
  var MENU_ORDEM = ["Site", "Admin", "Painel", "Caderno (FlatNotes)",
    "Caixa (File Browser)", "Chat", "Cofre (Vaultwarden)", "Compras",
    "Curadoria", "Dados (CyberChef)", "Inventário (HomeBox)", "Legado",
    "Marketplace", "Mídia (Jellyfin)", "Rádio (AzuraCast)"];
  // Opção A do dono (25/12): rótulo na cor da sua paleta + hover no
  // -soft da MESMA cor (od.css e o espelho do painel). Magenta ficou de
  // fora: é a cor destrutiva (conhecimento/cores_sistema.md) e nada no
  // menu é destrutivo.
  var CORES_MENU = {
    "Rádio (AzuraCast)": "laranja", "Site": "azul", "Admin": "vermelho",
    "Caderno (FlatNotes)": "branco", "Caixa (File Browser)": "ciano",
    "Chat": "azul", "Cofre (Vaultwarden)": "verde", "Compras": "verde",
    "Curadoria": "roxo",
    "Dados (CyberChef)": "roxo", "Inventário (HomeBox)": "ciano",
    "Legado": "ambar", "Marketplace": "laranja", "Mídia (Jellyfin)": "azul",
    "Painel": "verde"
  };
  function odCorDe(rot) { return "od-cor-" + (CORES_MENU[rot] || "azul"); }
  function odOrdemDe(rot) { return MENU_ORDEM.indexOf(rot); }
  // Insere o link no LUGAR certo da ordem canônica: antes do primeiro
  // item de rank maior; sem rank maior, vai para o fim. O rank viaja em
  // data-ordem — o atributo sobrevive ao innerHTML do menu base (a
  // propriedade JS não sobreviveria).
  function lateralInserir(links, a, rot) {
    a.className = odCorDe(rot);
    a.setAttribute("data-ordem", String(odOrdemDe(rot)));
    var ordem = odOrdemDe(rot);
    for (var i = 0; i < links.children.length; i++) {
      // rank ausente compara falso (NaN) — o item fica onde está.
      if (parseInt(links.children[i].getAttribute("data-ordem"), 10) > ordem) {
        links.insertBefore(a, links.children[i]);
        return;
      }
    }
    links.appendChild(a);
  }

  function lateralMontar() {
    if (document.getElementById("odLateral")) return;  // idempotente
    var itens = [
      // Já na ordem canônica (Site, Painel, Chat): o menu base nasce
      // por string, então ele já vem ordenado — para quem não é admin
      // não há Admin para posicionar no topo depois.
      { href: "/site", rot: "Site", ico: "🌐" },
      { href: "/dashboard", rot: "Painel", ico: "🖥️" },
      { href: "/chat", rot: "Chat", ico: "💬" }
    ];
    var aside = document.createElement("aside");
    aside.id = "odLateral";
    aside.className = "od-lateral";
    aside.setAttribute("aria-label", "Menu lateral");
    var marca = '<div class="od-lateral-topo">' +
      '<a class="od-lateral-marca" href="/dashboard">' +
      '<img src="/site/simbolo_minimo.png" alt="OD"></a>' +
      '<button class="od-lateral-btn" aria-label="Recolher menu lateral">' +
      '&#9776;</button></div><div class="od-lateral-links">';
    var html = marca;
    for (var i = 0; i < itens.length; i++) {
      // title primeiro: recolhido, o rótulo some e o hover mostra o nome.
      html += '<a href="' + itens[i].href + '" title="' + itens[i].rot + '"' +
        ' class="' + odCorDe(itens[i].rot) + '"' +
        ' data-ordem="' + odOrdemDe(itens[i].rot) + '">' +
        '<span class="od-ico" aria-hidden="true">' + itens[i].ico + "</span>" +
        '<span class="od-rot">' + itens[i].rot + "</span></a>";
    }
    aside.innerHTML = html + "</div>";
    document.body.appendChild(aside);
    document.documentElement.classList.toggle("od-com-lateral", true);
    var recolhido = false;
    try { recolhido = localStorage.getItem("od_lateral") === "recolhido"; }
    catch (e) {}
    document.documentElement.classList.toggle("od-lateral-recolhido", recolhido);
    var btn = aside.querySelector(".od-lateral-btn");
    if (btn) btn.addEventListener("click", function () {
      var agora = !document.documentElement
        .classList.contains("od-lateral-recolhido");
      document.documentElement.classList.toggle("od-lateral-recolhido", agora);
      try {
        localStorage.setItem("od_lateral", agora ? "recolhido" : "aberto");
      } catch (e) {}
    });
  }

  // 27/12 (avaliado UM POR VEZ com o dono): só estes links do menu abrem
  // em OUTRA ABA; todos os demais seguem na mesma aba. Cada item entra
  // aqui só depois de aprovado pelo dono (Caderno, Caixa, Cofre, CyberChef,
  // Homebox e Rádio).
  var NOVA_ABA = { "Caderno (FlatNotes)": true, "Caixa (File Browser)": true, "Cofre (Vaultwarden)": true, "Dados (CyberChef)": true, "Inventário (HomeBox)": true, "Mídia (Jellyfin)": true, "Rádio (AzuraCast)": true };
  function abrirEmOutraAba(a, rot) {
    if (!NOVA_ABA[rot]) return;
    a.setAttribute("target", "_blank");
    a.setAttribute("rel", "noopener");
  }

  function lateralAdmin() {
    var l = document.getElementById("odLateral");
    if (!l) return;
    var links = l.querySelector(".od-lateral-links");
    if (!links) return;
    // Páginas administrativas do dono (16/12, ordem do dono: *"estou
    // vendo no menu do site"*): saíram do menu do site e vivem SÓ aqui,
    // no menu do painel. Homebox, Curadoria, Legado, Marketplace e Admin
    // (Admin sempre por último).
    var itens = [
      { href: "/homebox", rot: "Inventário (HomeBox)", title: "Inventário — abre na rede de casa", ico: "📦" },
      { href: "/compras", rot: "Compras", title: "Lista de compras — o que falta e o que já tem no Homebox", ico: "🛒" },
      { href: "/radio-curadoria", rot: "Curadoria", title: "Curadoria do acervo", ico: "🎛️" },
      { href: "/legado", rot: "Legado", title: "Legado", ico: "📜" },
      { href: "/marketplace", rot: "Marketplace", title: "Marketplace", ico: "🏪" },
      { href: "/admin", rot: "Admin", title: "Admin", ico: "🛡️" }
    ];
    for (var i = 0; i < itens.length; i++) {
      var it = itens[i];
      if (links.querySelector('a[href="' + it.href + '"]')) continue;
      var a = document.createElement("a");
      a.setAttribute("href", it.href);
      a.setAttribute("title", it.title);
      abrirEmOutraAba(a, it.rot);
      a.innerHTML = '<span class="od-ico" aria-hidden="true">' + it.ico + '</span>' +
        '<span class="od-rot">' + it.rot + '</span>';
      lateralInserir(links, a, it.rot);
    }
  }

  // 29/10, pedido do dono: "o botão rádio dentro do menu admin não está
  // abrindo … ERR_CONNECTION_TIMED_OUT". A causa medida: a 8446 só existe
  // NA TAILNET — o `tailscale serve` escuta em 100.77.67.53:8446 (302 pela
  // tailnet, 000 pela LAN) e nenhum outro nó estava conectado no momento,
  // então o nome resolvia no cache e o TCP morria. Página aberta por http
  // (rede local) vai direto no painel da LAN na 8091, que já está aberta
  // (regra 18) e responde 200 no /login; por https (tailnet ou Funnel)
  // fica a 8446 — que continua nunca pública.
  function hrefNaOrigem(href) {
    if (location.protocol !== "http:" || href.indexOf(":8446") < 0) return href;
    return "http://" + location.hostname + ":8091";
  }

  function lateralFerramentas() {
    var l = document.getElementById("odLateral");
    if (!l || l.querySelector('a[href="/f/caderno/"]')) return;
    var links = l.querySelector(".od-lateral-links");
    if (!links) return;
    // Portário (22/10, pedido do dono): as 5 ferramentas no MENU, abrindo
    // DENTRO do site — mesma aba (ele reclamou da aba nova). Gate é a
    // sessão: sem login o /f/... leva para o formulário do chat.
    // As 4 do portário (a ferramenta de dev saiu em 22/10 — decisão do
    // dono: fica em casa/tailnet). Nenhuma senha extra: o portário é o
    // único gate.
    // 27/12 (avaliado UM POR VEZ com o dono): só o Rádio aponta para
    // outro host → abre em OUTRA ABA (aprovado; ver NOVA_ABA).
    var fs = [
      { href: "/f/caderno/", rot: "Caderno (FlatNotes)", ico: "📝" },
      { href: "/f/cyberchef/", rot: "Dados (CyberChef)", ico: "🧪" },
      { href: "/f/caixa/", rot: "Caixa (File Browser)", ico: "📂" },
      { href: "/f/cofre/", rot: "Cofre (Vaultwarden)", ico: "🔒" },
      // Rádio (28/10, pedido do dono): painel do AzuraCast pela porta TAILNET
      // 8446 (nunca pública) — proxy od conserta o Host com porta (guzzle
      // 500) e o login é o do próprio AzuraCast por cima.
      { href: "https://nicky-server.tail1b1f51.ts.net:8446", rot: "Rádio (AzuraCast)", ico: "📻" },
      // Mídia (31/12, pedido do dono: "libere acesso externo, crie link no
      // menu"): Jellyfin pela porta Funnel 10000 — HTTPS público, login
      // próprio do Jellyfin (par padrão da OD). Fora do portário porque a
      // UI é SPA de caminhos absolutos (mesmo motivo do Rádio).
      { href: "https://nicky-server.tail1b1f51.ts.net:10000", rot: "Mídia (Jellyfin)", ico: "🎬" }
    ];
    for (var i = 0; i < fs.length; i++) {
      var a = document.createElement("a");
      a.setAttribute("href", hrefNaOrigem(fs[i].href));
      a.setAttribute("title", fs[i].rot);
      abrirEmOutraAba(a, fs[i].rot);
      a.innerHTML = '<span class="od-ico" aria-hidden="true">' + fs[i].ico +
        '</span><span class="od-rot">' + fs[i].rot + "</span>";
      lateralInserir(links, a, fs[i].rot);
    }
  }

  function topoBotao() {
    // Botão flutuante "voltar ao topo" (pedido do dono, 22/10 — Painel e
    // Admin; no chat o corpo não rola, mas o mesmo botão é inofensivo).
    if (document.getElementById("odTopo")) return;
    var b = document.createElement("button");
    b.id = "odTopo";
    b.setAttribute("aria-label", "Voltar ao topo");
    b.title = "Voltar ao topo";
    b.textContent = "↑";
    b.style.cssText = "position:fixed;right:18px;bottom:18px;z-index:40;" +
      "width:42px;height:42px;border-radius:50%;border:1px solid var(--border);" +
      "background:var(--bg2);color:var(--text);font-size:1.1rem;cursor:pointer;" +
      "display:none;box-shadow:0 4px 14px rgba(0,0,0,.35)";
    b.addEventListener("click", function () {
      window.scrollTo({top: 0, behavior: "smooth"});
    });
    window.addEventListener("scroll", function () {
      b.style.display = window.scrollY > 320 ? "block" : "none";
    }, {passive: true});
    document.body.appendChild(b);
  }

  /* --- Player da rádio (29/10, pedido do dono — "leva o mesmo player para
     /dashboard, /admin e /chat") -------------------------------------
     Espelho da seção 7 do site/od-nav.js, MESMA chave de estado
     (localStorage `od_radio`): o som atravessa a troca entre o site e o
     painel, porque o que viaja é o estado, não o elemento. Aqui a barra é
     montada por lateralMontar() com innerHTML, então o player entra nela
     DEPOIS — e, como abaixo de 1024px a barra é display:none, ganha a
     mesma pílula flutuante (sem ela o áudio religado seria mudo).
     Um SÓ <audio> por página, filho do body e escondido: recolher a barra
     não encerra a transmissão. O rótulo segue o estado REAL do elemento —
     autoplay segurado vira "Retomar", stream fora vira "Sem sinal". */
  var RADIO_CHAVE = "od_radio";
  var RADIO_ESTADOS = {
    parado:  { ico: "▶", rot: "Rádio",    aria: "Tocar a rádio Nicky" },
    tocando: { ico: "⏸", rot: "No ar",    aria: "Pausar a rádio" },
    retomar: { ico: "▶", rot: "Retomar",  aria: "Retomar a rádio" },
    erro:    { ico: "⚠", rot: "Sem sinal", aria: "Tentar de novo a rádio" }
  };
  var radio = { audio: null, estado: "parado", controles: [], ouvintes: [] };

  function radioFonte() {
    // Mesmo caminho do site: por https (tailnet/Funnel) o stream sai da
    // própria origem em /radio.mp3; por http (rede local) vai direto no
    // icecast da 8600 — fonte https nunca carrega http (mixed content).
    if (location.protocol === "https:") return location.origin + "/radio.mp3";
    return "http://" + location.hostname + ":8600/radio.mp3";
  }

  function radioQuerOuvir() {
    try { return localStorage.getItem(RADIO_CHAVE) === "tocando"; }
    catch (e) { return false; }
  }

  function radioGuardar(ligado) {
    try { localStorage.setItem(RADIO_CHAVE, ligado ? "tocando" : "parado"); }
    catch (e) {}
  }

  function radioPintar() {
    var texto = RADIO_ESTADOS[radio.estado] || RADIO_ESTADOS.parado;
    for (var i = 0; i < radio.controles.length; i++) {
      var c = radio.controles[i];
      c.ico.textContent = texto.ico;
      c.rot.textContent = texto.rot;
      c.btn.setAttribute("aria-label", texto.aria);
      c.btn.title = texto.aria;
      c.caixa.classList.toggle("ativo", radio.estado !== "parado");
    }
    for (var j = 0; j < radio.ouvintes.length; j++) {
      try { radio.ouvintes[j](radio.estado); } catch (e) {}
    }
  }

  function radioEstado(estado) {
    radio.estado = estado;
    radioPintar();
  }

  function radioTocar() {
    if (!radio.audio) return;
    if (!radio.audio.src) radio.audio.src = radioFonte();
    var promessa = null;
    try { promessa = radio.audio.play(); }
    catch (e) { radioEstado("erro"); return; }
    // O cache NÃO é apagado aqui: 'retomar'/'erro' continuam querendo
    // ouvir e é isso que a próxima página religa. Só a pausa do
    // ouvinte (radioAlternar) grava 'parado'.
    if (promessa && typeof promessa.catch === "function") {
      promessa.catch(function () { radioEstado("retomar"); });
    }
  }

  function radioAlternar() {
    if (!radio.audio) return;
    if (radio.estado === "tocando") {
      radioGuardar(false);          // pausa EXPLícita: atravessa a troca
      radio.audio.pause();
      radioEstado("parado");
    } else {
      radioTocar();
    }
  }

  function radioControle(flutuante) {
    var caixa = document.createElement("div");
    caixa.id = flutuante ? "odRadioFlut" : "odRadio";
    caixa.className = flutuante ? "od-radio od-radio-flut" : "od-radio";
    var btn = document.createElement("button");
    btn.type = "button";
    btn.className = "od-radio-btn";
    var ico = document.createElement("span");
    ico.className = "od-radio-ico";
    ico.setAttribute("aria-hidden", "true");
    btn.appendChild(ico);
    var rot = document.createElement("span");
    rot.className = "od-radio-rot";
    caixa.appendChild(btn);
    caixa.appendChild(rot);
    btn.addEventListener("click", function (e) {
      if (e && e.stopPropagation) e.stopPropagation();
      radioAlternar();
    });
    var controle = { caixa: caixa, btn: btn, ico: ico, rot: rot };
    radio.controles.push(controle);
    return controle;
  }

  function radioMontar() {
    var barra = document.getElementById("odLateral");
    if (!barra || !document.createElement || !document.body) return;

    var audio = document.createElement("audio");
    audio.className = "od-radio-audio";
    audio.preload = "none";
    audio.crossOrigin = "anonymous";
    audio.controls = false;
    // O estado sai dos EVENTOS do elemento (prova real de que tocou),
    // nunca do resultado de uma chamada — e a pausa do ouvinte é quem
    // grava, para o navegador não apagar o pedido ao descarregar.
    audio.addEventListener("play", function () {
      radioGuardar(true);
      radioEstado("tocando");
    });
    audio.addEventListener("pause", function () { radioEstado("parado"); });
    audio.addEventListener("error", function () { radioEstado("erro"); });
    radio.audio = audio;
    document.body.appendChild(audio);

    var controle = radioControle(false);
    var links = barra.querySelector(".od-lateral-links");
    if (links && links.parentNode === barra) barra.insertBefore(controle.caixa, links);
    else barra.appendChild(controle.caixa);
    document.body.appendChild(radioControle(true).caixa);

    // Religa no MESMO instante da montagem: encurta a lacuna da troca.
    if (radioQuerOuvir()) radioTocar();
    else radioEstado("parado");
  }

  // Contrato para quem quiser o MESMO player nesta página (mesmo formato
  // do site) — o estado é o do localStorage, compartilhado com o site.
  window.odRadio = {
    alternar: function () { radioAlternar(); },
    estado: function () { return radio.estado; },
    aoMudar: function (fn) { if (typeof fn === "function") radio.ouvintes.push(fn); }
  };

  // Interface para a página: o /admin chama pintar() no refresh do
  // loadSystem; quem logar entrega o nome (o cabeçalho chama pelo nome) —
  // e o papel, que decide o item Admin do menu lateral.
  window.odFormato = {
    nome: function (n, papel) {
      if (!n) return;
      nome = n;
      var ola = document.getElementById("odOla");
      if (ola) ola.textContent = saudacao() + ", " + nome;
      if (papel === "admin") { lateralAdmin(); lateralFerramentas(); }
    },
    pintar: pintar,
    atualizar: atualizar
  };

  // Início adiado até DOMContentLoaded: assim a PÁGINA consegue declarar
  // a bandeira odFormatoGerenciado antes (o /admin declara — o
  // loadSystem dele já busca health/stats/actions e repassa via
  // pintar(); o herói não repete as mesmas requests). Relógio e versão
  // continuam de graça; a busca dupla não.
  function iniciar() {
    // 16/12/2026: /chat virou página normal do site — com o menu do site
    // (od-nav.js) na página, ele é a fonte única do menu e do player.
    if (window.odRadio && document.getElementById("navPanel")) return;
    // A barra vale nas TRÊS páginas (pedido 20/10): monta ANTES do cedo.
    // Sem #odOla só não há herói/KPIs/relogio/atualizar — o chat mantém
    // o próprio cabeçalho, e o papel dele o FORMATO pergunta sozinho.
    lateralMontar();
    radioMontar();     // depois da barra: o player é filho dela (29/10)
    if (!document.getElementById("odOla")) { papelChat(); return; }
    topoBotao();   // só Painel/Admin montam (o chat não rola o corpo — 22/10)
    relogio();
    setInterval(relogio, 1000);
    versao();
    if (!window.odFormatoGerenciado) atualizar();
  }
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", iniciar);
  } else { iniciar(); }
})();
