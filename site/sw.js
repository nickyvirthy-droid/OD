/* OMEGA DRAKON — Service Worker do PWA (pendência nº 1, PWA offline)
 *
 * Escopo: só /site/ (o SW mora em /site/sw.js). Registrado por od-nav.js
 * APENAS em contexto seguro (HTTPS do Tailscale Funnel,
 * https://nicky-server.tail1b1f51.ts.net/site) — em HTTP da LAN o
 * navegador nem deixa registrar (regra: IP da LAN fora de JS público).
 *
 * Política:
 *   - shell estático (css/js/ícones/manifest): cache-first, com atualização
 *     em segundo plano (stale-while-revalidate);
 *   - navegações: network-first com fallback para o cache — sem internet a
 *     última página visitada abre;
 *   - fora do escopo (API, /auth, /ws…): passa direto, nunca cacheia dado
 *     privado.
 *
 * Assinatura: OD // CORE
 */
const CACHE = "od-pwa-v1";
const SHELL = [
  "/site/",
  "/site/index.html",
  "/site/od.css",
  "/site/od-nav.js",
  "/site/manifest.json",
  "/site/icon-192.png",
  "/site/icon-512.png",
  "/site/favicon.png",
];

self.addEventListener("install", (evento) => {
  evento.waitUntil(
    caches
      .open(CACHE)
      .then((cache) => cache.addAll(SHELL))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener("activate", (evento) => {
  evento.waitUntil(
    caches
      .keys()
      .then((chaves) =>
        Promise.all(
          chaves.filter((c) => c !== CACHE).map((c) => caches.delete(c))
        )
      )
      .then(() => self.clients.claim())
  );
});

/** Só GET e mesma origem; o resto (POST da API, /auth…) passa intacto. */
function podeTratar(requisicao) {
  if (requisicao.method !== "GET") return false;
  const url = new URL(requisicao.url);
  return url.origin === self.location.origin;
}

/** Navegação (troca de página): rede primeiro, cache como refúgio. */
async function pagina(requisicao) {
  try {
    const resposta = await fetch(requisicao);
    if (resposta && resposta.ok) {
      const cache = await caches.open(CACHE);
      cache.put(requisicao, resposta.clone());
    }
    return resposta;
  } catch (erro) {
    const salva = await caches.match(requisicao);
    if (salva) return salva;
    const raiz = await caches.match("/site/");
    if (raiz) return raiz;
    throw erro;
  }
}

/** Asset estático: cache primeiro, rede atualiza em seguida. */
async function asset(requisicao) {
  const salva = await caches.match(requisicao);
  const atualizando = fetch(requisicao)
    .then((resposta) => {
      if (resposta && resposta.ok) {
        caches.open(CACHE).then((cache) => cache.put(requisicao, resposta));
      }
      return resposta;
    })
    .catch(() => null);
  return salva || (await atualizando) || Response.error();
}

self.addEventListener("fetch", (evento) => {
  if (!podeTratar(evento.request)) return;
  const url = new URL(evento.request.url);
  const eNavegacao = evento.request.mode === "navigate" || url.pathname === "/site";
  evento.respondWith(eNavegacao ? pagina(evento.request) : asset(evento.request));
});
