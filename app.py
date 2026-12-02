import os
from functools import wraps
from flask import Flask, request, redirect, url_for, render_template, flash, session, jsonify
from dotenv import load_dotenv
from supabase import create_client, Client
import cloudinary
import cloudinary.uploader

# Configuração do Supabase
load_dotenv()
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
SUPABASE_SERVICE_KEY = os.getenv("SUPABASE_SERVICE_KEY")

if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError("Configure SUPABASE_URL e SUPABASE_KEY no arquivo .env")

if not SUPABASE_SERVICE_KEY:
    raise RuntimeError("Configure SUPABASE_SERVICE_KEY no arquivo .env")

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)
supabase_admin: Client = create_client(SUPABASE_URL, SUPABASE_SERVICE_KEY)

# Configuração do Cloudinary

cloudinary.config(
    cloud_name=os.getenv("CLOUDINARY_CLOUD_NAME"),
    api_key=os.getenv("CLOUDINARY_API_KEY"),
    api_secret=os.getenv("CLOUDINARY_API_SECRET")
)

app = Flask(__name__)
app.secret_key = os.getenv("FLASK_SECRET_KEY") or "chave_secreta_super_segura_aqui"



def _quer_json():
    return "text/html" not in request.headers.get("Accept", "")


def login_obrigatorio(rota):
    @wraps(rota)
    def verificar(*args, **kwargs):
        if "user_id" not in session:
            if _quer_json():
                return jsonify({"erro": "Não autorizado"}), 401
            return redirect(url_for("login"))
        return rota(*args, **kwargs)
    return verificar


def somente_consultora(rota):
    @wraps(rota)
    @login_obrigatorio
    def verificar(*args, **kwargs):
        if not session.get("is_consultora"):
            if _quer_json():
                return jsonify({"erro": "Acesso permitido só para a consultora"}), 403
            return redirect(url_for("feed"))
        return rota(*args, **kwargs)
    return verificar

# Rota inicial redireciona para a tela de login
@app.route("/")
def index():
    return redirect(url_for("login"))

# Rota de Login
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        email = request.form.get("email", "").strip()
        senha = request.form.get("senha", "")

        if not email or not senha:
            flash("Informe email e senha.")
            return render_template("login.html"), 400

        
        try:
            resposta_auth = supabase.auth.sign_in_with_password({
                "email": email, 
                "password": senha
            })
            usuario_id = resposta_auth.user.id

            resposta_banco = (supabase_admin.table("usuario")
                              .select("id_usuario, email, nome, is_consultora")
                              .eq("email", email)
                              .execute())

            if not resposta_banco.data:
                flash("Usuário não tem perfil configurado no banco.")
                return render_template("login.html"), 403

            dados_usuario = resposta_banco.data[0]
            is_consultora = dados_usuario.get("is_consultora", False)

            session["user_id"] = usuario_id
            session["is_consultora"] = is_consultora
            if is_consultora:
                return redirect(url_for("gerenciamento"))
            return redirect(url_for("feed"))
                
        except Exception as e:
            app.logger.exception("Falha ao autenticar usuário")
            mensagem = str(e).lower()
            if "email not confirmed" in mensagem:
                flash("Confirme seu email no Supabase antes de entrar.")
            else:
                flash("Email ou senha incorretos.")
            return render_template("login.html"), 401

    return render_template("login.html")


@app.route("/gerenciamento")
@somente_consultora
def gerenciamento():
    try:
        resposta = supabase_admin.table("usuario") \
            .select("id_usuario, nome, email, foto_perfil, data") \
            .eq("is_consultora", False) \
            .order("nome") \
            .execute()
        clientes = resposta.data or []
    except Exception:
        app.logger.exception("Erro ao buscar clientes")
        clientes = []
    resumo = {c["id_usuario"]: {"qtd_pecas": 0, "qtd_looks": 0, "qtd_favoritos": 0} for c in clientes}
    try:
        for peca in supabase_admin.table("pecas").select("id_cliente").execute().data or []:
            if peca["id_cliente"] in resumo:
                resumo[peca["id_cliente"]]["qtd_pecas"] += 1
        for look in supabase_admin.table("looks").select("id_cliente, is_favorito").execute().data or []:
            if look["id_cliente"] in resumo:
                resumo[look["id_cliente"]]["qtd_looks"] += 1
                if look.get("is_favorito"):
                    resumo[look["id_cliente"]]["qtd_favoritos"] += 1
    except Exception:
        app.logger.exception("Erro ao montar o resumo dos clientes")

    for cliente in clientes:
        cliente.update(resumo[cliente["id_usuario"]])

    return render_template("gerenciamento.html", clientes=clientes)


@app.route("/feed")
@login_obrigatorio
def feed():
    #pega a foto do cliente para o perfil ou pega uma aleatória
    try:
        perfil = supabase_admin.table("usuario").select("nome", "foto_perfil").eq("auth_user_id", session["user_id"]).single().execute()
        cliente = perfil.data
    except Exception:
        cliente = {"nome": "", "foto_perfil": None}

    return render_template("feed.html", cliente=cliente)

@app.route("/logout")
def logout():
    session.clear()
    try:
        supabase.auth.sign_out()
    except Exception:
        # se o Supabase estiver fora do ar, a pessoa sai do sistema mesmo assim
        app.logger.exception("Erro ao sair do Supabase")
    return redirect(url_for("login"))

@app.route("/perfil")
@login_obrigatorio
def perfil():
    try:
        resposta = supabase_admin.table("usuario").select("*").eq("auth_user_id", session["user_id"]).single().execute()
        cliente = resposta.data
    except Exception:
        cliente= None
    return render_template("perfil.html", cliente=cliente)


# cadastro do cliente

@app.route("/cadastrar", methods=["POST"])
@somente_consultora
def cadastrar():
    nome = request.form.get("nome", "").strip()
    email = request.form.get("email", "").strip()
    senha = request.form.get("senha", "")
    is_consultora = request.form.get("is_consultora") == "true"

    if not email or not senha or not nome:
        flash("Preencha todos os campos.")
        return redirect(url_for("gerenciamento"))

    try:
        resposta = supabase_admin.auth.admin.create_user({
            "email": email,
            "password": senha,
            "email_confirm": True,
            "user_metadata": {"nome": nome}
        })

        usuario_id = resposta.user.id

        supabase_admin.table("usuario").insert({
            "auth_user_id":usuario_id,
            "email":email,
            "nome": nome,
            "is_consultora": is_consultora
        }).execute()

        flash("Cliente cadastrado com sucesso!", "cadastro")
    except Exception as e:
        app.logger.exception("Erro ao cadastrar cliente")
        flash("Erro ao cadastrar. Verifique os dados inseridos.", "cadastro_erro")

    return redirect(url_for("gerenciamento"))

@app.route("/excluir_cliente/<int:id_cliente>", methods=["POST"])
@somente_consultora
def excluir_cliente(id_cliente):
    try:
        resposta = supabase_admin.table("usuario") \
            .select("auth_user_id") \
            .eq("id_usuario", id_cliente) \
            .single() \
            .execute()

        auth_user_id = resposta.data["auth_user_id"]

        supabase_admin.table("usuario") \
            .delete() \
            .eq("id_usuario", id_cliente) \
            .execute()
        supabase_admin.auth.admin.delete_user(auth_user_id)
        return "", 200
    
    except Exception:
        app.logger.exception("Erro ao excluir cliente")
        return "", 500


def buscar_pecas_do_cliente(id_cliente):
    resposta = supabase_admin.table("pecas").select(
        "id_peca, titulo, imagem, estacao, ocasiao, observacoes, is_favorito, data, "
        "categoria(id_categoria, nome, parte_corpo)"
    ).eq("id_cliente", id_cliente).order("data", desc=True).execute()

    resultado = []
    for peca in resposta.data:
        categoria = peca.get("categoria") or {}
        resultado.append({
            "id_peca": peca["id_peca"],
            "titulo": peca["titulo"],
            "imagem": peca["imagem"],
            "estacao": peca["estacao"],
            "ocasiao": peca["ocasiao"],
            "is_favorito": peca["is_favorito"],
            "observacoes": peca.get("observacoes") or "",
            "data": peca.get("data"),
            "id_categoria": categoria.get("id_categoria"),
            "categoria_nome": categoria.get("nome") or "Sem categoria",
            # usado para saber em qual parte do manequim a peça encaixa
            "parte_corpo": categoria.get("parte_corpo")
        })
    return resultado


@app.route("/pecas/<int:id_cliente>")
@somente_consultora
def pecas(id_cliente):
    try:
        return jsonify(buscar_pecas_do_cliente(id_cliente)), 200
    except Exception:
        app.logger.exception("Erro ao buscar pecas")
        return jsonify([]), 500


@app.route("/minhas_pecas")
@login_obrigatorio
def minhas_pecas():
    try:
        return jsonify(buscar_pecas_do_cliente(id_usuario_logado())), 200
    except Exception:
        app.logger.exception("Erro ao buscar as peças da cliente")
        return jsonify([]), 500

@app.route("/categorias")
@login_obrigatorio
def categorias():
    try:
        resposta = supabase_admin.table("categoria").select("id_categoria, nome, parte_corpo").order("nome").execute()
        return jsonify(resposta.data), 200
    except Exception:
        app.logger.exception("Erro ao buscar categorias")
        return jsonify([]), 500

PARTES_CORPO = {1: "Cabeça", 2: "Tronco", 3: "Cintura", 4: "Pés", 5: "Acessório"}

@app.route("/adicionar_categoria", methods=["POST"])
@somente_consultora
def adicionar_categoria():

    dados = request.get_json(silent=True) or {}
    nome = (dados.get("nome") or "").strip()
    parte_corpo = dados.get("parte_corpo")

    if not nome:
        return jsonify({"erro": "Informe o nome da categoria."}), 400
    try:
        parte_corpo = int(parte_corpo)
    except (TypeError, ValueError):
        parte_corpo = None
    if parte_corpo not in PARTES_CORPO:
        return jsonify({"erro": "Escolha a parte do corpo."}), 400

    try:
        resposta = supabase_admin.table("categoria").insert({
            "nome": nome,
            "parte_corpo": parte_corpo
        }).execute()
        return jsonify(resposta.data[0]), 201
    except Exception as e:
        app.logger.exception("Erro ao adicionar categoria")
        if "duplicate" in str(e).lower():
            return jsonify({"erro": "Essa categoria já existe."}), 409
        return jsonify({"erro": "Erro ao adicionar categoria."}), 500

@app.route("/categorias_look")
@login_obrigatorio
def categorias_look():
    try:
        resposta = supabase_admin.table("categoria_look").select("id_categoria_look, nome").order("nome").execute()
        return jsonify(resposta.data), 200
    except Exception:
        app.logger.exception("Erro ao buscar categorias de look")
        return jsonify([]), 500

@app.route("/adicionar_categoria_look", methods=["POST"])
@somente_consultora
def adicionar_categoria_look():
    dados = request.get_json(silent=True) or {}
    nome = (dados.get("nome") or "").strip()
    if not nome:
        return jsonify({"erro": "Informe o nome da categoria."}), 400
    try:
        resposta = supabase_admin.table("categoria_look").insert({"nome": nome}).execute()
        return jsonify(resposta.data[0]), 201
    except Exception as e:
        app.logger.exception("Erro ao adicionar categoria de look")
        if "duplicate" in str(e).lower():
            return jsonify({"erro": "Essa categoria já existe."}), 409
        return jsonify({"erro": "Erro ao adicionar categoria."}), 500



def buscar_looks_do_cliente(id_cliente):
    resposta = supabase_admin.table("looks").select(
        "id_look, titulo, is_favorito, data, "
        "look_pecas(pecas(id_peca, titulo, imagem, categoria(nome, parte_corpo))), "
        "look_categoria(categoria_look(id_categoria_look, nome))"
    ).eq("id_cliente", id_cliente).order("data", desc=True).execute()


    resultado = []
    for look in resposta.data:
        pecas = []
        for ligacao in look.get("look_pecas") or []:
            peca = ligacao.get("pecas")
            if not peca:
                continue
            categoria = peca.get("categoria") or {}
            pecas.append({
                "id_peca": peca["id_peca"],
                "titulo": peca["titulo"],
                "imagem": peca["imagem"],
                "categoria_nome": categoria.get("nome") or "Sem categoria",
                "parte_corpo": categoria.get("parte_corpo")
            })

        categorias = [
            ligacao["categoria_look"]
            for ligacao in look.get("look_categoria") or []
            if ligacao.get("categoria_look")
        ]

        resultado.append({
            "id_look": look["id_look"],
            "titulo": look["titulo"],
            "is_favorito": look["is_favorito"],
            "data": look["data"],
            "pecas": pecas,
            "categorias": categorias
        })
    return resultado

@app.route("/looks/<int:id_cliente>")
@somente_consultora
def looks(id_cliente):
    try:
        return jsonify(buscar_looks_do_cliente(id_cliente)), 200
    except Exception:
        app.logger.exception("Erro ao buscar looks")
        return jsonify([]), 500

@app.route("/meus_looks")
def meus_looks():
    if "user_id" not in session:
        return jsonify([]), 401

    try:
        return jsonify(buscar_looks_do_cliente(id_usuario_logado())), 200
    except Exception:
        app.logger.exception("Erro ao buscar os looks do cliente")
        return jsonify([]), 500

@app.route("/favoritar_look/<int:id_look>", methods=["POST"])
def favoritar_look(id_look):
    if "user_id" not in session:
        return jsonify({"erro": "Não autorizado"}), 401

    try:
        resposta = supabase_admin.table("looks").select("id_cliente, is_favorito") \
            .eq("id_look", id_look).single().execute()
        look = resposta.data

        if not session.get("is_consultora") and look["id_cliente"] != id_usuario_logado():
            return jsonify({"erro": "Não autorizado"}), 403

        novo_valor = not look["is_favorito"]
        supabase_admin.table("looks").update({"is_favorito": novo_valor}).eq("id_look", id_look).execute()
        return jsonify({"is_favorito": novo_valor}), 200
    except Exception:
        app.logger.exception("Erro ao favoritar look")
        return jsonify({"erro": "Erro ao favoritar o look."}), 500

@app.route("/salvar_look", methods=["POST"])
@somente_consultora
def salvar_look():
    dados = request.get_json(silent=True) or {}
    id_cliente = dados.get("id_cliente")
    titulo = (dados.get("titulo") or "").strip()
    try:
        ids_pecas = list({int(i) for i in dados.get("pecas") or []})
        ids_categorias = list({int(i) for i in dados.get("categorias") or []})
        id_cliente = int(id_cliente) if id_cliente else None
    except (TypeError, ValueError):
        return jsonify({"erro": "Dados do look inválidos."}), 400

    if not id_cliente or not titulo:
        return jsonify({"erro": "Informe o nome do look."}), 400
    if not ids_pecas:
        return jsonify({"erro": "Adicione pelo menos uma peça ao look."}), 400

    try:
        resposta_pecas = supabase_admin.table("pecas").select("id_peca") \
            .eq("id_cliente", id_cliente).in_("id_peca", ids_pecas).execute()
        if len(resposta_pecas.data) != len(ids_pecas):
            return jsonify({"erro": "Alguma peça não pertence a este cliente."}), 400
        
        resposta_look = supabase_admin.table("looks").insert({
            "id_cliente": int(id_cliente),
            "titulo": titulo,
            "is_favorito": False
        }).execute()
        id_look = resposta_look.data[0]["id_look"]

        try:
            supabase_admin.table("look_pecas").insert([
                {"id_look": id_look, "id_peca": id_peca} for id_peca in ids_pecas
            ]).execute()

            if ids_categorias:
                supabase_admin.table("look_categoria").insert([
                    {"id_look": id_look, "id_categoria_look": id_cat} for id_cat in ids_categorias
                ]).execute()
        except Exception:
            supabase_admin.table("looks").delete().eq("id_look", id_look).execute()
            raise
        try:
            supabase_admin.table("notificacao").insert({
                "id_usuario": int(id_cliente),
                "id_look": id_look,
                "mensagem": f'Sua consultora criou um novo look para você: "{titulo}"'
            }).execute()
        except Exception:
            app.logger.exception("Erro ao criar notificação do look")

        return jsonify({"id_look": id_look}), 201
    except Exception:
        app.logger.exception("Erro ao salvar look")
        return jsonify({"erro": "Erro ao salvar o look."}), 500

@app.route("/excluir_look/<int:id_look>", methods=["POST"])
@somente_consultora
def excluir_look(id_look):
    try:
        supabase_admin.table("looks").delete().eq("id_look", id_look).execute()
        return "", 200
    except Exception:
        app.logger.exception("Erro ao excluir look")
        return "", 500


# Notificações do Cliente

def id_usuario_logado():
    resposta = supabase_admin.table("usuario").select("id_usuario") \
        .eq("auth_user_id", session["user_id"]).single().execute()
    return resposta.data["id_usuario"]

@app.route("/notificacoes")
def notificacoes():
    if "user_id" not in session:
        return jsonify({"nao_lidas": 0, "notificacoes": []}), 401

    try:
        resposta = supabase_admin.table("notificacao").select(
            "id_notificacao, mensagem, lida, data, "
            "looks(id_look, titulo, "
            "look_pecas(pecas(imagem, titulo, categoria(parte_corpo))), "
            "look_categoria(categoria_look(nome)))"
        ).eq("id_usuario", id_usuario_logado()).order("data", desc=True).limit(20).execute()

        resultado = []
        for notif in resposta.data:
            look = notif.get("looks") or {}
            pecas = [ligacao["pecas"] for ligacao in look.get("look_pecas") or [] if ligacao.get("pecas")]
            pecas.sort(key=lambda p: (p.get("categoria") or {}).get("parte_corpo") or 9)
            resultado.append({
                "id_notificacao": notif["id_notificacao"],
                # usado para abrir o look no feed ao clicar na notificação
                "id_look": look.get("id_look"),
                "mensagem": notif["mensagem"],
                "lida": notif["lida"],
                "data": notif["data"],
                "titulo_look": look.get("titulo"),
                "imagens": [p["imagem"] for p in pecas if p.get("imagem")],
                "categorias": [
                    ligacao["categoria_look"]["nome"]
                    for ligacao in look.get("look_categoria") or []
                    if ligacao.get("categoria_look")
                ]
            })

        nao_lidas = sum(1 for n in resultado if not n["lida"])
        return jsonify({"nao_lidas": nao_lidas, "notificacoes": resultado}), 200
    except Exception:
        app.logger.exception("Erro ao buscar notificações")
        return jsonify({"nao_lidas": 0, "notificacoes": []}), 500

@app.route("/notificacoes/lidas", methods=["POST"])
def marcar_notificacoes_lidas():
    if "user_id" not in session:
        return "", 401

    try:
        supabase_admin.table("notificacao").update({"lida": True}) \
            .eq("id_usuario", id_usuario_logado()).eq("lida", False).execute()
        return "", 200
    except Exception:
        app.logger.exception("Erro ao marcar notificações como lidas")
        return "", 500

@app.route("/adicionar_peca", methods=["POST"])
@login_obrigatorio
def adicionar_peca():
    is_consultora = session.get("is_consultora", False)
    destino = "gerenciamento" if is_consultora else "adicionarPecaCliente"

    id_cliente = request.form.get("id_cliente")
    titulo = request.form.get("titulo", "").strip()
    id_categoria = request.form.get("id_categoria")
    estacao = request.form.get("estacao")
    ocasiao = request.form.get("ocasiao")
    observacoes = request.form.get("observacoes", "").strip()
    imagem = request.files.get("imagem")

    if not is_consultora:
        try:
            id_cliente = id_usuario_logado()
        except Exception:
            id_cliente = None

    if not all([id_cliente, titulo, id_categoria, estacao, ocasiao]) or not imagem or not imagem.filename:
        flash("Preencha todos os campos.", "erro")
        return redirect(url_for(destino))

    if not (imagem.mimetype or "").startswith("image/"):
        flash("Envie um arquivo de imagem (JPG, PNG ou WEBP).", "erro")
        return redirect(url_for(destino))
    
    try:
        resultado = cloudinary.uploader.upload(
            imagem, 
            folder="pecas",
            transformation=[{"width": 600, "crop": "limit"}]
        )
        url_imagem = resultado["secure_url"]

        #salva no banco

        supabase_admin.table("pecas").insert({
            "id_cliente": int(id_cliente),
            "titulo": titulo,
            "id_categoria": int(id_categoria),
            "estacao": estacao,
            "ocasiao": ocasiao,
            "observacoes": observacoes,
            "imagem": url_imagem,
            "is_favorito": False
        }).execute()

        flash("Peça adicionada com sucesso!", "sucesso")
    except Exception:
        app.logger.exception("Erro ao adicionar peça")
        flash("Erro ao adicionar peça", "erro")
    return redirect(url_for(destino))

@app.route("/excluir_peca/<int:id_peca>", methods=["POST"])
@somente_consultora
def excluir_peca(id_peca):
    try:
        # busca a URL da imagem para deletar do Cloudinary
        resposta = supabase_admin.table("pecas") \
            .select("imagem") \
            .eq("id_peca", id_peca) \
            .single() \
            .execute()

        url_imagem = resposta.data.get("imagem")

        # exclui do banco
        supabase_admin.table("pecas") \
            .delete() \
            .eq("id_peca", id_peca) \
            .execute()

        # exclui do Cloudinary
        if url_imagem:
            try:
                public_id = "pecas/" + url_imagem.split("/")[-1].split(".")[0]
                cloudinary.uploader.destroy(public_id)
            except Exception:
                app.logger.exception("Erro ao apagar a imagem no Cloudinary")

        return "", 200

    except Exception:
        app.logger.exception("Erro ao excluir peça")
        return "", 500

@app.route("/favoritar_peca/<int:id_peca>", methods=["POST"])
@somente_consultora
def favoritar_peca(id_peca):
    try:
        resposta = supabase_admin.table("pecas").select("is_favorito") \
            .eq("id_peca", id_peca).single().execute()
        novo_valor = not resposta.data["is_favorito"]
        supabase_admin.table("pecas").update({"is_favorito": novo_valor}).eq("id_peca", id_peca).execute()
        return jsonify({"is_favorito": novo_valor}), 200
    except Exception:
        app.logger.exception("Erro ao favoritar peça")
        return jsonify({"erro": "Erro ao favoritar a peça."}), 500


# cadastro de pecas do cliente

@app.route("/adicionar")
@login_obrigatorio
def adicionarPecaCliente():
    try:
        resp_categorias = supabase_admin.table("categoria").select("id_categoria, nome").execute()
        categorias = resp_categorias.data
        resp_usuario=supabase_admin.table("usuario").select("id_usuario").eq("auth_user_id", session["user_id"]).single().execute()
        id_cliente = resp_usuario.data["id_usuario"]
    except Exception:
        app.logger.exception("Erro ao carregar página de adicionar peça")
        categorias = []
        id_cliente = None

    return render_template("adicionarPeca.html", categorias=categorias, id_cliente=id_cliente)





def _formatar_anuncio(anuncio):
    # deixa o anúncio no formato usado pelo JS
    cliente = anuncio.pop("usuario", None) or {}
    anuncio["preco"] = float(anuncio["preco"]) if anuncio.get("preco") is not None else None
    anuncio["cliente_nome"] = cliente.get("nome")
    return anuncio


@app.route("/anuncios")
@login_obrigatorio
def anuncios():
    try:
        consulta = supabase_admin.table("anuncio").select(
            "id_anuncio, titulo, loja, preco, link, imagem, descricao, parte_corpo, "
            "id_cliente, ativo, data, usuario(nome)"
        ).order("data", desc=True)

        if not session.get("is_consultora"):
            consulta = consulta.eq("ativo", True).or_(
                f"id_cliente.is.null,id_cliente.eq.{id_usuario_logado()}"
            )

        return jsonify([_formatar_anuncio(a) for a in consulta.execute().data]), 200
    except Exception:
        app.logger.exception("Erro ao buscar anúncios")
        return jsonify([]), 500


@app.route("/adicionar_anuncio", methods=["POST"])
@somente_consultora
def adicionar_anuncio():
    titulo = request.form.get("titulo", "").strip()
    loja = request.form.get("loja", "").strip()
    link = request.form.get("link", "").strip()
    descricao = request.form.get("descricao", "").strip()
    link_imagem = request.form.get("link_imagem", "").strip()
    imagem = request.files.get("imagem")

    if not titulo:
        return jsonify({"erro": "Dê um nome para o anúncio."}), 400
    
    for valor in (link, link_imagem):
        if valor and not valor.lower().startswith(("http://", "https://")):
            return jsonify({"erro": "Os links precisam começar com http:// ou https://"}), 400

    preco = request.form.get("preco", "").strip().replace("R$", "").replace(" ", "")
    try:
        preco = float(preco.replace(".", "").replace(",", ".")) if "," in preco else (float(preco) if preco else None)
    except ValueError:
        return jsonify({"erro": "Preço inválido. Use, por exemplo, 129,90."}), 400

    try:
        parte_corpo = int(request.form["parte_corpo"]) if request.form.get("parte_corpo") else None
        id_cliente = int(request.form["id_cliente"]) if request.form.get("id_cliente") else None
    except ValueError:
        return jsonify({"erro": "Dados inválidos."}), 400

    try:
        if imagem and imagem.filename:
            if not (imagem.mimetype or "").startswith("image/"):
                return jsonify({"erro": "Envie um arquivo de imagem (JPG, PNG ou WEBP)."}), 400
            resultado = cloudinary.uploader.upload(
                imagem, folder="anuncios", transformation=[{"width": 800, "crop": "limit"}]
            )
            url_imagem = resultado["secure_url"]
        elif link_imagem:
            url_imagem = link_imagem
        else:
            return jsonify({"erro": "Escolha uma foto ou cole o link da imagem."}), 400

        novo = supabase_admin.table("anuncio").insert({
            "titulo": titulo,
            "loja": loja or None,
            "preco": preco,
            "link": link or None,
            "imagem": url_imagem,
            "descricao": descricao or None,
            "parte_corpo": parte_corpo,
            "id_cliente": id_cliente,
            "ativo": True
        }).execute()
        return jsonify(novo.data[0]), 201
    except Exception:
        app.logger.exception("Erro ao adicionar anúncio")
        return jsonify({"erro": "Erro ao salvar o anúncio."}), 500


@app.route("/alternar_anuncio/<int:id_anuncio>", methods=["POST"])
@somente_consultora
def alternar_anuncio(id_anuncio):
    try:
        resposta = supabase_admin.table("anuncio").select("ativo").eq("id_anuncio", id_anuncio).single().execute()
        novo_valor = not resposta.data["ativo"]
        supabase_admin.table("anuncio").update({"ativo": novo_valor}).eq("id_anuncio", id_anuncio).execute()
        return jsonify({"ativo": novo_valor}), 200
    except Exception:
        app.logger.exception("Erro ao pausar/ativar anúncio")
        return jsonify({"erro": "Erro ao atualizar o anúncio."}), 500


@app.route("/excluir_anuncio/<int:id_anuncio>", methods=["POST"])
@somente_consultora
def excluir_anuncio(id_anuncio):
    try:
        resposta = supabase_admin.table("anuncio").select("imagem").eq("id_anuncio", id_anuncio).single().execute()
        url_imagem = resposta.data.get("imagem") or ""
        supabase_admin.table("anuncio").delete().eq("id_anuncio", id_anuncio).execute()
        if "/anuncios/" in url_imagem:
            try:
                cloudinary.uploader.destroy("anuncios/" + url_imagem.split("/")[-1].split(".")[0])
            except Exception:
                app.logger.exception("Erro ao apagar a imagem do anúncio no Cloudinary")
        return "", 200
    except Exception:
        app.logger.exception("Erro ao excluir anúncio")
        return "", 500


if __name__ == "__main__":
    app.run(debug=True)
