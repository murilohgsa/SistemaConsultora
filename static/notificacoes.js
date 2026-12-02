const btnNotificacoes = document.getElementById('btnNotificacoes');
const painelNotificacoes = document.getElementById('painelNotificacoes');
const listaNotificacoes = document.getElementById('listaNotificacoes');
const contadorNotificacoes = document.getElementById('contadorNotificacoes');
const avisoNovoLook = document.getElementById('avisoNovoLook');

var naoLidas = 0;                 // quantas notificações ainda não foram vistas
var timerAviso = null;            // controla o sumiço automático do aviso
const INTERVALO_BUSCA = 60000;    

function escaparTexto(texto) {
  const div = document.createElement('div');
  div.textContent = texto == null ? '' : texto;
  return div.innerHTML;
}

function tempoRelativo(dataIso) {
  const minutos = Math.floor((Date.now() - new Date(dataIso).getTime()) / 60000);
  if (minutos < 1) return 'agora';
  if (minutos < 60) return `há ${minutos} min`;
  const horas = Math.floor(minutos / 60);
  if (horas < 24) return `há ${horas} h`;
  if (horas < 48) return 'ontem';
  return new Date(dataIso).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit' });
}

//atualiza o número de notificações
function atualizarContador() {
  contadorNotificacoes.textContent = naoLidas > 9 ? '9+' : naoLidas;
  contadorNotificacoes.hidden = naoLidas === 0;
  btnNotificacoes.setAttribute('aria-label',
    naoLidas ? `Notificações, ${naoLidas} ${naoLidas === 1 ? 'nova' : 'novas'}` : 'Notificações');
}

//monta a lista dentro das notificações
function renderizarNotificacoes(notificacoes) {
  if (notificacoes.length === 0) {
    listaNotificacoes.innerHTML = '<li class="semNotificacoes">Nenhuma notificação por enquanto.</li>';
    return;
  }

  listaNotificacoes.innerHTML = notificacoes.map(notif => {

    const fotos = notif.imagens.slice(0, 4);
    const sobra = notif.imagens.length - fotos.length;

    return `
      <li>
        <a class="itemNotificacao ${notif.lida ? '' : 'naoLida'}"
           href="/feed?look=${notif.id_look}" data-look="${notif.id_look}">
          <span class="fotosNotificacao" aria-hidden="true">
            ${fotos.map(src => `<img src="${escaparTexto(src)}" alt="" loading="lazy">`).join('')}
            ${sobra > 0 ? `<span class="maisFotos">+${sobra}</span>` : ''}
          </span>
          <span class="textoNotificacao">
            <span class="mensagemNotificacao">${escaparTexto(notif.mensagem)}</span>
            ${notif.categorias.length ? `
              <span class="tagsNotificacao">
                ${notif.categorias.map(c => `<span>${escaparTexto(c)}</span>`).join('')}
              </span>` : ''}
            <time datetime="${escaparTexto(notif.data)}">${tempoRelativo(notif.data)}</time>
          </span>
        </a>
      </li>
    `;
  }).join('');
  listaNotificacoes.querySelectorAll('.itemNotificacao').forEach(link => {
    link.addEventListener('click', (e) => {
      if (typeof window.abrirLookCliente !== 'function') return;
      e.preventDefault();
      fecharPainelNotificacoes();
      window.abrirLookCliente(Number(link.dataset.look));
    });
  });
}

//mostra o aviso no canto da tela
function mostrarAvisoNovoLook(notif) {
  avisoNovoLook.innerHTML = `
    <strong>Novo look para você!</strong>
    <span>${escaparTexto(notif.titulo_look || notif.mensagem)}</span>
  `;
  avisoNovoLook.hidden = false;
  clearTimeout(timerAviso);
  timerAviso = setTimeout(() => { avisoNovoLook.hidden = true; }, 6000);
}

//busca as notificações
function carregarNotificacoes() {
  fetch('/notificacoes')
    .then(res => res.json())
    .then(dados => {
      const notificacoes = dados.notificacoes || [];
      naoLidas = dados.nao_lidas || 0;
      atualizarContador();
      renderizarNotificacoes(notificacoes);
      const maisNova = notificacoes.find(n => !n.lida);
      if (!maisNova) return;
      let ultimaAvisada = null;
      try { ultimaAvisada = sessionStorage.getItem('ultimaNotificacaoAvisada'); } catch {}
      if (String(maisNova.id_notificacao) !== ultimaAvisada) {
        mostrarAvisoNovoLook(maisNova);
        try { sessionStorage.setItem('ultimaNotificacaoAvisada', maisNova.id_notificacao); } catch {}
      }
    })
    .catch(() => console.log('Erro ao carregar notificações'));
}

function abrirPainelNotificacoes() {
  painelNotificacoes.classList.add('aberto');
  btnNotificacoes.setAttribute('aria-expanded', 'true');
  avisoNovoLook.hidden = true;

  if (naoLidas > 0) {
    fetch('/notificacoes/lidas', { method: 'POST' })
      .then(res => {
        if (!res.ok) return;
        naoLidas = 0;
        atualizarContador();
      })
      .catch(() => console.log('Erro ao marcar notificações como lidas'));
  }
}

function fecharPainelNotificacoes() {
  if (!painelNotificacoes.classList.contains('aberto')) return;
  painelNotificacoes.classList.remove('aberto');
  btnNotificacoes.setAttribute('aria-expanded', 'false');
  // tira o destaque de "não lida" dos itens que acabaram de ser vistos
  listaNotificacoes.querySelectorAll('.naoLida').forEach(item => item.classList.remove('naoLida'));
}

function iniciarNotificacoes() {
  if (!btnNotificacoes || !painelNotificacoes) return;

  btnNotificacoes.addEventListener('click', (e) => {
    e.stopPropagation();
    painelNotificacoes.classList.contains('aberto') ? fecharPainelNotificacoes() : abrirPainelNotificacoes();
  });
  avisoNovoLook.addEventListener('click', (e) => {
    e.stopPropagation();
    abrirPainelNotificacoes();
  });
  avisoNovoLook.setAttribute('tabindex', '0');
  painelNotificacoes.addEventListener('click', (e) => e.stopPropagation());
  document.addEventListener('click', fecharPainelNotificacoes);
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') fecharPainelNotificacoes();
  });

  carregarNotificacoes();
  setInterval(carregarNotificacoes, INTERVALO_BUSCA);
}

iniciarNotificacoes();
