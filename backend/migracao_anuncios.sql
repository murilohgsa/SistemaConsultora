create table if not exists public.anuncio (
    id_anuncio  serial primary key,
    titulo      varchar(120) not null,
    loja        varchar(80),
    preco       numeric(10, 2),
    link        text,                     -- página da peça na loja
    imagem      text not null,            -- URL (Cloudinary ou link da loja)
    descricao   text,
    parte_corpo smallint references public.parte_corpo (id_parte),
    id_cliente  integer references public.usuario (id_usuario) on delete cascade,
    ativo       boolean not null default true,
    data        timestamptz default current_timestamp
);

create index if not exists anuncio_ativo_cliente_idx on public.anuncio (ativo, id_cliente);

alter table public.anuncio enable row level security;
