/* ---------------------------------------------------------------------------
   OMEGA DRAKON — comportamento compartilhado do site (2026-10-10)
   ---------------------------------------------------------------------------
   Três comportamentos, sem dependência externa:

   0. MENU CANÔNICO (2026-12-11, reorganização do site) — os links do
      painel ⋮ nascem do MENU desta seção, não do HTML da página: eram 16
      páginas com 11 menus divergentes e 4 órfãs. A página só guarda o
      contêiner vazio; um teste cobra que nenhum link estático volte.

   1. MENU ⋮ — o mesmo ícone de três pontos do app. A nav antiga era uma
      fileira de 10 links que estourava a altura fixa e CORTAVA o texto
      (pedido do dono: "Divisória NAV está cortando os textos do Menu").
      Agora os links abrem num painel; Esc ou clique fora fecha.

   2. VOLTAR AO TOPO — círculo que aparece só depois de rolar.

   TEMA FIXO ESCURO (2026-12-12): o botão de tema foi REMOVIDO — o site usa
   APENAS a identidade canônica escura (Preto Profundo + Azul Elétrico).
   Temas nunca funcionaram bem; não há @media prefers-color-scheme,
   data-theme, nem ciclo system/claro/escuro. O CSS é determinístico.
   --------------------------------------------------------------------------- */
(function () {
  'use strict';

  /* --- 0. MENU CANÔNICO (reorganização do site, fases 1+2, 11/12 —
     e ORDENADO em 12/12, pedido do dono: *"o menu lateral quero uma
     organização melhor. os links da pagina principal devem ficar na
     ordem. exemplo: site#marca, site#ecossistema....autenticidade e
     historico... loja e markeplace são outra pagina, vão para baixo"* —
     e, no mesmo turno, *"o texto pagina principal e outras paginas está
     pra mais, não precisa"*: a ORDEM ficou, os RÓTULOS de grupo saíram).
     ÚNICA fonte dos links do painel ⋮ e da barra lateral. Antes cada
     página trazia o próprio bloco HTML: 16 páginas com 11 menus
     DIFERENTES (12/13/14 itens, ordens distintas) e páginas órfãs que
     ninguém linkava (marketplace, legado, teste-tema, radio-pro). Agora a
     página só tem o contêiner VAZIO <div class="nav-panel"
     id="navPanel"></div> e o conteúdo nasce aqui.

     ORDEM (12/12 + 13/12, regra nova 16/12): primeiro as âncoras da
     home NA ORDEM DAS SEÇÕES do index (marca → ecossistema → sistemas →
     produtos → autenticidade → histórico → plêiade → sobre; o #download
     é o CTA do rodapé, botão, não item de lista); depois as OUTRAS
     PÁGINAS EM ORDEM ALFABÉTICA A-Z (13/12, pendência nº 11 do dono —
     o exemplo de 12/12 "loja e marketplace primeiro" foi superado por
     esta ordem): Avatares → Chat → Loja → Marketplace →
     ProtoMaps → Rádio Nicky → Verificar peça. Os itens de sessão/
     administração (Painel, Homebox, Curadoria, Legado, Admin) formam um
     BLOCO ADMIN SEPARADO, DEPOIS de todas as páginas públicas e antes do
     CTA (ordem do dono 16/12: *"separe o publico do admin"*); dentro do
     bloco vale o A-Z, com o Admin sempre por último nos DOIS menus.
     Âncoras: na landing valem "#marca"; em qualquer outra página do site
     vira "/site#marca" (site multipágina).
     ---------------------------------------------------------------------- */
  var MENU = [
    { href: '#marca', rot: 'Marca' },
    { href: '#ecossistema', rot: 'Ecossistema' },
    { href: '#sistemas', rot: 'Sistemas' },
    { href: '#produtos', rot: 'Produtos' },
    { href: '#autenticidade', rot: 'Autenticidade' },
    { href: '#historico', rot: 'Histórico' },
    { href: '#pleiade', rot: 'Plêiade' },
    { href: '#sobre', rot: 'Sobre' },
    { href: '/site/avatares.html', rot: 'Avatares' },
    { href: '/chat', rot: 'Chat' },
    { href: '/site/loja.html', rot: 'Loja' },
    { href: '/site/protomaps.html', rot: 'ProtoMaps' },
    { href: '/site/radio.html', rot: 'Rádio Nicky' },
    { href: '/site/verificacao.html', rot: 'Verificar peça' },
    { href: '#download', rot: 'Baixar APK', cta: true }
  ];

  function menuMontar() {
    var painel = document.getElementById('navPanel');
    if (!painel) return;                 // sem contêiner não há menu
    // Já tem link? Ou é o harness de teste (painel montado à mão) ou o
    // script rodou duas vezes — nos DOIS casos não se mexe.
    if (painel.querySelector && painel.querySelector('a')) return;
    var caminho = (typeof location !== 'undefined' && location)
      ? (location.pathname || '') : '';
    var naLanding = caminho === '' || /\/site\/?$/.test(caminho) ||
      /\/site\/index\.html$/.test(caminho) || /(^|\/)index\.html?$/.test(caminho);
    var raiz = naLanding ? '' : '/site';
    var wrap = document.createElement('div');
    wrap.className = 'wrap';
    for (var i = 0; i < MENU.length; i++) {
      var item = MENU[i];
      var href = item.href.charAt(0) === '#' ? raiz + item.href : item.href;
      var link = document.createElement('a');
      link.setAttribute('href', href);
      if (item.cta) link.className = 'cta';
      link.textContent = item.rot;
      wrap.appendChild(link);
    }
    painel.appendChild(wrap);
  }
  menuMontar();

  /* --- 1. Menu ⋮ ------------------------------------------------------- */
  var toggle = document.querySelector('.nav-toggle');
  var painel = document.getElementById('navPanel');

  if (toggle && painel) {
    var abrir = function (sim) {
      painel.classList.toggle('aberto', sim);
      toggle.setAttribute('aria-expanded', sim ? 'true' : 'false');
    };
    var alternar = function () {
      abrir(!painel.classList.contains('aberto'));
    };

    toggle.addEventListener('click', function (evento) {
      evento.stopPropagation();   // não deixa o clique vazar pro document
      alternar();
    });

    // Clicar num link fecha o painel (a navegação segue normalmente).
    painel.addEventListener('click', function (evento) {
      if (evento.target.closest('a')) abrir(false);
    });

    // Clique fora fecha.
    document.addEventListener('click', function (evento) {
      if (!painel.classList.contains('aberto')) return;
      if (painel.contains(evento.target) || toggle.contains(evento.target)) return;
      abrir(false);
    });

    // Esc fecha — acessibilidade.
    document.addEventListener('keydown', function (evento) {
      if (evento.key === 'Escape') abrir(false);
    });
  }

  /* --- 2. Voltar ao topo ------------------------------------------------ */
  var topo = document.getElementById('toTop');
  if (topo) {
    var limite = 400;
    var marcado = false;
    window.addEventListener('scroll', function () {
      if (marcado) return;
      marcado = true;
      window.requestAnimationFrame(function () {
        topo.classList.toggle('visivel', window.scrollY > limite);
        marcado = false;
      });
    }, { passive: true });

    topo.addEventListener('click', function () {
      var suave = !window.matchMedia('(prefers-reduced-motion: reduce)').matches;
      window.scrollTo({ top: 0, behavior: suave ? 'smooth' : 'auto' });
    });
  }

  /* --- 3. CHIP VIVO DO TOPO (2026-10-17, formato Órion) ---------------
     Versão e estado REAIS na badge do herói, pelas rotas públicas
     /app/version e /health. Sem rede (ou com o núcleo fora) o HTML
     estático continua verdadeiro: o ponto fica cinza (estado
     desconhecido) e o texto do arquivo permanece — nunca pinta verde de
     mentira. Só escreve se os elementos existirem: as outras páginas do
     site seguem intactas. */
  function chipVivo() {
    var ver = document.getElementById('odSiteVer');
    var on = document.getElementById('odSiteOn');
    if (ver) {
      fetch('/app/version')
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (d && d.version) ver.textContent = 'v' + d.version;
        }).catch(function () {});
    }
    if (on) {
      fetch('/health')
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (d) {
          if (!d) return;
          on.className = 'od-site-on ' + (d.ok ? 'ok' : 'err');
        }).catch(function () {});
    }
  }
  chipVivo();

  /* --- 4. MENU LATERAL (2026-10-20, formato Órion do dono) -------------
     A referência dele (Sistema Órion, analisada na v1.39.0) traz barra
     fixa à esquerda: marca em cima, itens embaixo, botão de recolher.
     Este bloco MONTA essa barra clonando os MESMOS links do painel ⋮ —
     que desde 11/12 nasce do MENU canônico (seção 0): UM lugar só, o que
     mata a divergência que já aconteceu entre as páginas. Só monta onde
     há menu (as páginas com contêiner); sem elementos, sai sem erro (o
     harness de teste do tema segue limpo). Telas estreitas ficam com o ⋮
     de sempre; o estado recolhido fica no localStorage.
     ---------------------------------------------------------------------- */
  /* Ícones dos itens (pedido do dono 20/10: "quando o menu retrai fica
     pedaços de palavras, seria melhor ícones"). Tabela POR HREF na MESMA
     fonte única dos links; o resolvedor manda no "#ancora" (as variações
     "/site#anc" e "/site/pag.html#anc" são o MESMO item). Fora da
     tabela: "•", nunca palavra cortada — e a guarda de cobertura
     (test_api) obriga a tabela a cobrir TODOS os hrefs do MENU canônico
     + Painel/Admin/Homebox (injetados). */
  var ICONES = {
    '#marca': '🐉', '#ecossistema': '🌌', '#sistemas': '⚙️',
    '#produtos': '📦', '#autenticidade': '🔐', '#historico': '🕰️',
    '#pleiade': '✨', '#sobre': 'ℹ️', '#download': '📲',
    '/site/loja.html': '🛒', '/site/protomaps.html': '🗺️',
    '/site/verificacao.html': '🔍', '/site/avatares.html': '🎭',
    '/site/radio.html': '📻', '/radio-pro': '📻',
    '/radio-curadoria': '🎛️',
    '/site/historico.html': '🕰️', '/site/index.html': '🐉',
    '/marketplace': '🏪', '/legado': '📜',
    '/site': '🌐', '/dashboard': '🖥️', '/chat': '💬',
    '/admin': '🛡️', '/homebox': '📦'
  };
  function iconeDe(href) {
    var h = String(href || '');
    var anc = h.indexOf('#');
    if (anc >= 0) h = h.slice(anc);
    return ICONES[h] || '•';
  }
  /* Um item da barra = link com title (hover quando recolhido) + ícone
     + rótulo em <span class="od-rot">. O rótulo FICA no DOM (leitor de
     tela) e some só no CSS da recolhida; link com filho (imagem) não é
     reestruturado. Usado pelo clonar E pelo Admin (mesma casa, mesma
     forma). */
  function lateralItem(copia, href, rotulo) {
    if (!copia.title) copia.title = rotulo;
    if (copia.children && copia.children.length) return copia;
    copia.textContent = '';
    var ico = document.createElement('span');
    ico.className = 'od-ico';
    ico.setAttribute('aria-hidden', 'true');
    ico.textContent = iconeDe(href);
    var rot = document.createElement('span');
    rot.className = 'od-rot';
    rot.textContent = rotulo;
    copia.appendChild(ico);
    copia.appendChild(rot);
    return copia;
  }

  function lateralMontar() {
    if (document.getElementById('odLateral')) return;      // idempotente
    var painel = document.getElementById('navPanel');
    var itens = painel && painel.querySelectorAll
      ? painel.querySelectorAll('a') : null;
    if (!itens || !itens.length) return;                   // ex.: sem menu
    if (!document.createElement || !document.body) return;
    var marca = document.querySelector('nav .brand');

    var aside = document.createElement('aside');
    aside.id = 'odLateral';
    aside.className = 'od-lateral';
    aside.setAttribute('aria-label', 'Menu lateral');

    var topo = document.createElement('div');
    topo.className = 'od-lateral-topo';
    if (marca) topo.appendChild(marca.cloneNode(true));
    var botao = document.createElement('button');
    botao.className = 'od-lateral-btn';
    botao.setAttribute('aria-label', 'Recolher menu lateral');
    botao.textContent = '\u2630';                          // ☰
    topo.appendChild(botao);
    aside.appendChild(topo);

    /* O contêiner dos links é um <div> e NUNCA um <nav>: o od.css tem
       `nav { position: fixed; top:0; left:0; right:0 }` global (a barra do
       topo) e um <nav> aqui viraria uma faixa de ponta a ponta por cima
       da página — defeito real achado e corrigido em 20/10 com render. */
    var links = document.createElement('div');
    links.className = 'od-lateral-links';
    for (var i = 0; i < itens.length; i++) {
      var copia = itens[i].cloneNode(true);
      links.appendChild(lateralItem(copia, copia.getAttribute('href') || '',
                                    (copia.textContent || '').trim()));
    }
    aside.appendChild(links);
    document.body.appendChild(aside);
    document.documentElement.classList.toggle('od-com-lateral', true);

    var recolhido = false;
    try { recolhido = localStorage.getItem('od_lateral') === 'recolhido'; }
    catch (erro) {}
    document.documentElement.classList.toggle('od-lateral-recolhido', recolhido);

    botao.addEventListener('click', function () {
      var agora = !document.documentElement
        .classList.contains('od-lateral-recolhido');
      document.documentElement.classList.toggle('od-lateral-recolhido', agora);
      try {
        localStorage.setItem('od_lateral', agora ? 'recolhido' : 'aberto');
      } catch (erro) {}
    });
  }
  /* --- 5. ACESSO PELO MENU PRINCIPAL (2026-10-20, pedido do dono) -----
     "o acesso que poderia ser pelo menu principal, se estiver logado
     entra": o item Painel entra no ⋮ ANTES da clonagem (os dois menus
     saem dos MESMOS links) e leva ao /dashboard — logado, entra direto;
     sem sessão, o /dashboard manda pro /chat (login). Com sessão de
     DONO, o Admin entra nos DOIS (⋮ e barra) na RESPOSTA do /auth/me
     que o tema já busca (uma ida à API, resposta compartilhada — a
     promise vem da seção 3). Falhou a rede ou sem sessão? Só Painel:
     o menu nunca fica esperando rede nem adivinha papel.

     BLOCO ADMIN SEPARADO (16/12, ordem do dono: *"separe o publico do
     admin"*): os itens de sessão/administração NÃO se misturam com as
     páginas públicas. Eles entram DEPOIS da última página pública e
     ANTES do CTA "Baixar APK", num bloco próprio; dentro do bloco vale
     o A-Z (Admin é a exceção: sempre o último). As páginas públicas
     continuam em A-Z e as âncoras da home na ordem das seções. O item
     NUNCA some por causa da posição. */
  var BLOCO_ADMIN = {
    '/dashboard': 1, '/homebox': 1, '/radio-curadoria': 1,
    '/legado': 1, '/marketplace': 1, '/admin': 1
  };
  function normalizar(texto) {
    return String(texto || '').toLowerCase()
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '');
  }
  function acessoInserir(container, href, rotulo, ultimo) {
    if (!container || container.querySelector('a[href="' + href + '"]')) {
      return null;
    }
    var link = document.createElement('a');
    link.setAttribute('href', href);
    link.textContent = rotulo;
    var antes = null, cta = null;
    var alvo = normalizar(rotulo);
    var links = container.querySelectorAll('a');
    for (var i = 0; i < links.length; i++) {
      var h = links[i].getAttribute('href') || '';
      if (h === '#download' || h === '/site#download') {
        cta = links[i];                         // CTA fecha a navegação
        break;
      }
    }
    if (!ultimo) {
      // Posição A-Z SÓ dentro do bloco admin — nunca entre as páginas
      // públicas. Na BARRA o link clonado tem title (do lateralItem) e
      // textContent inflado pelo emoji do ícone; no ⋮ é o texto puro.
      for (var j = 0; j < links.length; j++) {
        if (!BLOCO_ADMIN[links[j].getAttribute('href') || '']) continue;
        if (normalizar(links[j].title || links[j].textContent) > alvo) {
          antes = links[j];
          break;
        }
      }
    }
    if (!antes) antes = cta;  // Admin (ultimo) e fim do bloco: antes do CTA
    if (antes && antes.parentNode) antes.parentNode.insertBefore(link, antes);
    else container.appendChild(link);
    return link;
  }

  function acessoMontar() {
    acessoInserir(document.getElementById('navPanel'), '/dashboard', 'Painel');
  }

  /* Barra lateral: MESMA regra A-Z do ⋮ (16/12 — paridade dos dois
     menus, que saem da mesma fonte). O link novo ganha title/ícone/
     rótulo igual aos clonados (lateralItem). */
  function acessoBarra(href, rotulo, title, ultimo) {
    var barra = document.getElementById('odLateral');
    var links = barra && barra.querySelector
      ? barra.querySelector('.od-lateral-links') : null;
    if (!links || links.querySelector('a[href="' + href + '"]')) return;
    var a = acessoInserir(links, href, rotulo, ultimo);
    if (!a) return;
    if (title) a.setAttribute('title', title);
    lateralItem(a, href, rotulo);
  }

  /* Ferramentas da casa (30/11, item do TODO: "Abrir o Homebox pelo
     site"): o inventário só escuta na LAN, então do site ele sai pela
     rota /homebox do od-core — que exige sessão de dono e responde 302
     para o endereço de casa. O atalho entra DEPOIS do /auth/me, como o
     Admin (a página pública não oferece link que só funciona em casa);
     nos DOIS menus ele vive no BLOCO ADMIN separado do público (ordem
     do dono 16/12), em A-Z, e o Admin continua por último. */
  function acessoHomebox() {
    acessoInserir(document.getElementById('navPanel'), '/homebox', 'Homebox');
    acessoBarra('/homebox', 'Homebox',
                'Inventário — abre na rede de casa');
  }

  function acessoAdmin(dados) {
    if (!dados || dados.role !== 'admin') return;
    acessoHomebox();
    // Curadoria do acervo (16/12, ordem do dono): a página própria entra
    // nos DOIS menus, no BLOCO ADMIN separado do público (ordem do dono
    // 16/12: "separe o publico do admin"); o Admin continua por último.
    acessoInserir(document.getElementById('navPanel'), '/radio-curadoria', 'Curadoria');
    // Legado (16/12, ordem do dono: *"legado é administrativo e não
    // público"*): saiu do MENU público e entra só para admin, no BLOCO
    // ADMIN separado do público.
    acessoInserir(document.getElementById('navPanel'), '/legado', 'Legado');
    // Marketplace (16/12, ordem do dono: *"se marketplace é admin, esta
    // no local errado, transfira para a cessão admin"*): saiu do MENU
    // público e entra só para admin, no BLOCO ADMIN separado do público.
    acessoInserir(document.getElementById('navPanel'), '/marketplace', 'Marketplace');
    acessoInserir(document.getElementById('navPanel'), '/admin', 'Admin', true);
    acessoBarra('/radio-curadoria', 'Curadoria');
    acessoBarra('/legado', 'Legado');
    acessoBarra('/marketplace', 'Marketplace');
    acessoBarra('/admin', 'Admin', null, true);
  }

  /* Mesma sessão, outra troca (05/11, ordem do dono: *"mesmo conectado
     ela não aparece no menu. devia ficar no lugar do link da rádio"*):
     logado, o item da rádio leva à ÁREA DO OUVINTE (/radio-pro); sem
     sessão, a rádio pública (/site/radio.html) fica como está — o gate
     do /radio-pro já manda anônimo para o login, mas o menu não deve
     oferecer um link que só redireciona. O item é trocado nos DOIS menus
     (⋮ e barra lateral); rótulo e ícone não mudam. */
  function acessoRadio(dados) {
    if (!dados) return;                 // sem sessão: rádio pública
    var barra = document.getElementById('odLateral');
    var caixas = [document.getElementById('navPanel')];
    if (barra && barra.querySelector) {
      caixas.push(barra.querySelector('.od-lateral-links'));
    }
    for (var i = 0; i < caixas.length; i++) {
      var link = caixas[i] && caixas[i].querySelector
        ? caixas[i].querySelector('a[href="/site/radio.html"]') : null;
      if (!link) continue;
      link.setAttribute('href', '/radio-pro');
      var ico = link.querySelector ? link.querySelector('.od-ico') : null;
      if (ico) ico.textContent = iconeDe('/radio-pro');
    }
  }

  function acessoSessao(dados) {
    acessoAdmin(dados);
    acessoRadio(dados);
  }

  /* --- 6. PLAYER DA RÁDIO NO MENU LATERAL (29/10, pedido do dono) ------
     "Toda vez que mudo de página a rádio para. O player deveria ficar no
     menu lateral, assim iria permanecer tocando enquanto navego do site."

     O site é MULTIPÁGINA: navegar recarrega o documento e mata o
     <audio> — só mudar o lugar do elemento não faria nada continuar.
     O que atravessa a troca é o ESTADO, no localStorage (`od_radio`):
     quem estava ouvindo tem a PRÓXIMA página religando o stream assim
     que a barra monta, e a pausa também sobrevive. O custo é o próprio
     carregamento da página, e o rótulo NUNCA mente: se o navegador
     bloquear o início automático (origem sem interação prévia), o
     controle vira "retomar" em vez de fingir que está no ar.

     Dois controles do MESMO estado: dentro da barra lateral (tela
     larga) e uma pílula flutuante que só aparece com som — abaixo de
     1024px a barra é `display:none` e sem a pílula não haveria como
     parar o áudio que a página nova religou. Um SÓ <audio> por página,
     filho do body e escondido: recolher a barra não pode encerrar a
     transmissão. Quem toca sozinho é a página da rádio (radio.html),
     que delega para window.odRadio em vez de ter um segundo player.
     -------------------------------------------------------------------- */
  var RADIO_CHAVE = 'od_radio';
  var RADIO_ESTADOS = {
    parado:  { ico: '▶', rot: 'Rádio',    aria: 'Tocar a rádio Nicky' },
    tocando: { ico: '⏸', rot: 'No ar',    aria: 'Pausar a rádio' },
    retomar: { ico: '▶', rot: 'Retomar',  aria: 'Retomar a rádio' },
    erro:    { ico: '⚠', rot: 'Sem sinal', aria: 'Tentar de novo a rádio' }
  };
  var radio = { audio: null, estado: 'parado', controles: [], ouvintes: [] };

  function radioFonte() {
    // Mesmo caminho que o botão da página da rádio usava: por https
    // (Funnel/tailnet) o stream sai da MESMA origem em /radio.mp3; por
    // http (rede local) vai direto no icecast da 8600 — fonte https
    // nunca carrega http (mixed content). Medido em 29/10: o icecast
    // ecoa o Origin em Access-Control-Allow-Origin, então o
    // crossorigin="anonymous" do elemento continua seguro.
    if (location.protocol === 'https:') return location.origin + '/radio.mp3';
    return 'http://' + location.hostname + ':8600/radio.mp3';
  }

  function radioQuerOuvir() {
    try { return localStorage.getItem(RADIO_CHAVE) === 'tocando'; }
    catch (erro) { return false; }
  }

  function radioGuardar(ligado) {
    try { localStorage.setItem(RADIO_CHAVE, ligado ? 'tocando' : 'parado'); }
    catch (erro) {}
  }

  function radioPintar() {
    var texto = RADIO_ESTADOS[radio.estado] || RADIO_ESTADOS.parado;
    for (var i = 0; i < radio.controles.length; i++) {
      var c = radio.controles[i];
      c.ico.textContent = texto.ico;
      c.rot.textContent = texto.rot;
      c.btn.setAttribute('aria-label', texto.aria);
      c.btn.title = texto.aria;
      c.caixa.classList.toggle('ativo', radio.estado !== 'parado');
    }
    for (var j = 0; j < radio.ouvintes.length; j++) {
      try { radio.ouvintes[j](radio.estado); } catch (erro) {}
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
    catch (erro) { radioEstado('erro'); return; }
    // O cache NÃO é apagado aqui: 'retomar'/'erro' continuam querendo
    // ouvir, e é isso que a próxima página religa. Só a pausa do
    // ouvinte (radioAlternar) grava 'parado'.
    if (promessa && typeof promessa.catch === 'function') {
      promessa.catch(function () { radioEstado('retomar'); });
    }
  }

  function radioAlternar() {
    if (!radio.audio) return;
    if (radio.estado === 'tocando') {
      radioGuardar(false);          // pausa EXPLícita: atravessa a troca
      radio.audio.pause();
      radioEstado('parado');
    } else {
      radioTocar();
    }
  }

  function radioControle(flutuante) {
    var caixa = document.createElement('div');
    caixa.id = flutuante ? 'odRadioFlut' : 'odRadio';
    caixa.className = flutuante ? 'od-radio od-radio-flut' : 'od-radio';
    var btn = document.createElement('button');
    btn.type = 'button';
    btn.className = 'od-radio-btn';
    var ico = document.createElement('span');
    ico.className = 'od-radio-ico';
    ico.setAttribute('aria-hidden', 'true');
    btn.appendChild(ico);
    var rot = document.createElement('span');
    rot.className = 'od-radio-rot';
    caixa.appendChild(btn);
    caixa.appendChild(rot);
    btn.addEventListener('click', function (evento) {
      if (evento && evento.stopPropagation) evento.stopPropagation();
      radioAlternar();
    });
    var controle = { caixa: caixa, btn: btn, ico: ico, rot: rot };
    radio.controles.push(controle);
    return controle;
  }

  function radioMontar() {
    // Só onde existe MENU (as 13 páginas): sem barra não há o que
    // ancorar — e o harness de teste (página sem navPanel) sai sem erro.
    var barra = document.getElementById('odLateral');
    if (!barra || !document.createElement || !document.body) return;

    var audio = document.createElement('audio');
    audio.className = 'od-radio-audio';
    audio.preload = 'none';
    audio.crossOrigin = 'anonymous';
    audio.controls = false;
    // O estado sai dos EVENTOS do elemento (prova real de que tocou),
    // nunca do resultado de uma chamada — e a pausa do ouvinte é quem
    // grava, para o navegador não apagar o pedido ao descarregar.
    audio.addEventListener('play', function () {
      radioGuardar(true);
      radioEstado('tocando');
    });
    audio.addEventListener('pause', function () { radioEstado('parado'); });
    audio.addEventListener('error', function () { radioEstado('erro'); });
    radio.audio = audio;
    document.body.appendChild(audio);

    var controle = radioControle(false);
    var links = barra.querySelector('.od-lateral-links');
    if (links && links.parentNode === barra) barra.insertBefore(controle.caixa, links);
    else barra.appendChild(controle.caixa);
    document.body.appendChild(radioControle(true).caixa);

    // O mais cedo possível: encurta a lacuna da troca de página.
    if (radioQuerOuvir()) radioTocar();
    else radioEstado('parado');
  }

  // Contrato para quem quiser o MESMO player (a página da rádio). O
  // elemento é único por página — dois players brigariam pelo estado.
  window.odRadio = {
    alternar: function () { radioAlternar(); },
    estado: function () { return radio.estado; },
    aoMudar: function (fn) { if (typeof fn === 'function') radio.ouvintes.push(fn); }
  };

  // Sessão do dono: busca /auth/me para Admin + troca de Rádio (sem tema)
  function sessaoIniciar() {
    var token = '';
    try { token = localStorage.getItem('od_session_token') || ''; }
    catch (erro) {}
    if (!token) { return; }
    fetch('/auth/me', { headers: { 'Authorization': 'Bearer ' + token } })
      .then(function (resp) { return resp.ok ? resp.json() : null; })
      .then(function (dados) {
        if (dados) { acessoSessao(dados); }
      }).catch(function () {});
  }

  acessoMontar();     // Painel no ⋮ ANTES do clonar (barra herda o item)
  lateralMontar();
  radioMontar();      // depois da barra: o player é filho dela
  sessaoIniciar();    // busca /auth/me para Admin/Rádio (sem tema)
})();
