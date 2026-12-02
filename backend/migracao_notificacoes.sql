CREATE TABLE IF NOT EXISTS notificacao (
    id_notificacao SERIAL PRIMARY KEY,
    -- quem recebe a notificação (o cliente)
    id_usuario INT NOT NULL REFERENCES usuario(id_usuario) ON DELETE CASCADE,
    -- o look que gerou a notificação; se o look for apagado, a notificação some junto
    id_look INT REFERENCES looks(id_look) ON DELETE CASCADE,
    mensagem TEXT NOT NULL,
    -- FALSE = ainda não vista (conta no número vermelho do sininho)
    lida BOOLEAN NOT NULL DEFAULT FALSE,
    data TIMESTAMPTZ DEFAULT CURRENT_TIMESTAMP
);

-- deixa rápida a busca das notificações mais recentes
CREATE INDEX IF NOT EXISTS notificacao_usuario_data_idx ON notificacao (id_usuario, data DESC);

-- RLS ligado
ALTER TABLE notificacao ENABLE ROW LEVEL SECURITY;
