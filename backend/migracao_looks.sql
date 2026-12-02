
CREATE TABLE IF NOT EXISTS parte_corpo (
    id_parte SMALLINT PRIMARY KEY,
    nome VARCHAR(50) NOT NULL UNIQUE
);

INSERT INTO parte_corpo (id_parte, nome) VALUES
    (1, 'Cabeça'),
    (2, 'Tronco'),
    (3, 'Cintura'),
    (4, 'Pés'),
    (5, 'Acessório')
ON CONFLICT (id_parte) DO NOTHING;


ALTER TABLE categoria
    ADD COLUMN IF NOT EXISTS parte_corpo SMALLINT
    REFERENCES parte_corpo(id_parte) ON DELETE SET NULL;


UPDATE categoria SET parte_corpo = 2 WHERE nome IN ('Vestido', 'Camisa', 'Blazer', 'Moletom') AND parte_corpo IS NULL;
UPDATE categoria SET parte_corpo = 3 WHERE nome IN ('Calça', 'Saia') AND parte_corpo IS NULL;

SELECT setval(pg_get_serial_sequence('categoria', 'id_categoria'), (SELECT MAX(id_categoria) FROM categoria));


INSERT INTO categoria (nome, parte_corpo) VALUES
    ('Chapéu', 1),
    ('Boné', 1),
    ('Blusa', 2),
    ('Short', 3),
    ('Sapato', 4),
    ('Tênis', 4),
    ('Sandália', 4),
    ('Bolsa', 5),
    ('Colar', 5),
    ('Óculos', 5),
    ('Cinto', 5)
ON CONFLICT (nome) DO NOTHING;

CREATE TABLE IF NOT EXISTS categoria_look (
    id_categoria_look SERIAL PRIMARY KEY,
    nome VARCHAR(100) NOT NULL UNIQUE
);

INSERT INTO categoria_look (nome) VALUES
    ('Inverno'), ('Verão'), ('Outono'), ('Primavera'),
    ('Sair'), ('Festa'), ('Casamento'), ('Trabalho'), ('Casual')
ON CONFLICT (nome) DO NOTHING;


CREATE TABLE IF NOT EXISTS look_categoria (
    id_look INT NOT NULL REFERENCES looks(id_look) ON DELETE CASCADE,
    id_categoria_look INT NOT NULL REFERENCES categoria_look(id_categoria_look) ON DELETE CASCADE,
    PRIMARY KEY (id_look, id_categoria_look)
);


ALTER TABLE looks DROP CONSTRAINT IF EXISTS looks_id_cliente_fkey;
ALTER TABLE looks
    ADD CONSTRAINT looks_id_cliente_fkey
    FOREIGN KEY (id_cliente) REFERENCES usuario(id_usuario) ON DELETE CASCADE;

ALTER TABLE parte_corpo ENABLE ROW LEVEL SECURITY;
ALTER TABLE categoria_look ENABLE ROW LEVEL SECURITY;
ALTER TABLE look_categoria ENABLE ROW LEVEL SECURITY;
