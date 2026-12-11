"""Salva os dados no SQLite; o conteúdo das credenciais fica cifrado."""

import hashlib
import json
import os
import sqlite3
import sys
from contextlib import contextmanager
from datetime import datetime, timezone
from functools import wraps
from pathlib import Path

from core import cripto


FRASE_VERIFICACAO = b"cifra:vault:v1"
AAD_VERIFICADOR = b"verificador"
VERSAO_COM_REFERENCIA = 2
_BASES_PROTEGIDAS = ("main", "estado_cifra")

# Dados públicos da conta ficam separados do conteúdo cifrado das credenciais.
SCHEMA = """
CREATE TABLE IF NOT EXISTS usuario (
    id          INTEGER PRIMARY KEY,
    nome        TEXT    NOT NULL,
    email       TEXT    NOT NULL UNIQUE,
    salt        BLOB    NOT NULL,
    iteracoes   INTEGER NOT NULL,
    verificador BLOB    NOT NULL
);

CREATE TABLE IF NOT EXISTS credencial (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    id_usuario INTEGER NOT NULL,
    blob       BLOB    NOT NULL,
    FOREIGN KEY (id_usuario) REFERENCES usuario(id) ON DELETE CASCADE
);
"""


class ErroDeBanco(Exception):
    """Representa um erro de acesso ao banco ou de formato dos dados armazenados."""


class ContaJaCadastrada(ErroDeBanco):
    """Indica que outro cadastro já preencheu a conta principal."""

    def __init__(self):
        super().__init__("Já existe uma conta principal neste dispositivo.")


class ConflitoDeEdicao(ErroDeBanco):
    """O registro mudou desde a leitura que originou a operação."""


class CofreDivergente(ErroDeBanco):
    """O banco não corresponde ao último estado gravado nesta instalação."""


class ReferenciaCofreAusente(ErroDeBanco):
    """O banco inscrito não pode ser validado sem sua referência externa."""


class CredenciaisDanificadas(ErroDeBanco):
    """A listagem contém registros íntegros e identificadores que foram rejeitados."""

    def __init__(self, credenciais, ids):
        super().__init__("Algumas credenciais não puderam ser autenticadas ou lidas.")
        self.credenciais = credenciais
        self.ids = ids


def _preparar_esquema(conexao):
    """Migra atomicamente sem alterar os identificadores autenticados dos blobs."""
    for comando in SCHEMA.split(";"):
        if comando.strip():
            conexao.execute(comando)
    if conexao.execute("SELECT COUNT(*) FROM usuario").fetchone()[0] > 1:
        raise ErroDeBanco(
            "O banco contém mais de uma conta principal. "
            "Preserve uma cópia e revise o banco antes de continuar."
        )
    conexao.execute("CREATE UNIQUE INDEX IF NOT EXISTS usuario_conta_unica ON usuario ((1))")
    esquema = conexao.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' AND name='credencial'"
    ).fetchone()[0]
    if "AUTOINCREMENT" not in esquema.upper():
        conexao.execute("ALTER TABLE credencial RENAME TO credencial_anterior")
        conexao.execute(SCHEMA.split(";")[1])
        conexao.execute(
            "INSERT INTO credencial (id, id_usuario, blob) "
            "SELECT id, id_usuario, blob FROM credencial_anterior"
        )
        conexao.execute("DROP TABLE credencial_anterior")
    conexao.execute("PRAGMA main.user_version = 1")


def _pasta_de_dados_portatil():
    """Identifica a distribuição portátil pelo marcador junto ao executável."""
    if os.name == "nt" and getattr(sys, "frozen", False):
        pasta = Path(sys.executable).resolve().parent
        if (pasta / "Cifra.portatil").is_file():
            return pasta / "dados"
    return None


_PASTA_PORTATIL = _pasta_de_dados_portatil()


def _caminho_padrao():
    """Escolhe o banco padrão para a distribuição ou a execução pelo código."""
    if _PASTA_PORTATIL is not None:
        return _PASTA_PORTATIL / "cifra.db"

    if getattr(sys, "frozen", False):
        if os.name == "nt":
            base = os.environ.get("LOCALAPPDATA")
            pasta_base = (
                Path(base)
                if base
                else Path.home() / "AppData" / "Local"
            )
            return pasta_base / "Cifra" / "cifra.db"

        return Path.home() / ".cifra" / "cifra.db"

    return Path(__file__).resolve().parents[1] / "cifra.db"


CAMINHO_PADRAO = _caminho_padrao()
_MODIFICADO_AGORA = object()


class _ConexaoCifra(sqlite3.Connection):
    identidade_cofre = None


def _identidade_caminho(caminho):
    # Mantém a mesma identidade se o arquivo nesse caminho for substituído.
    return os.path.normcase(os.path.abspath(caminho))


def caminho_referencia(caminho=None):
    """Indica o arquivo da referência externa correspondente ao caminho do cofre."""
    identidade = _identidade_caminho(CAMINHO_PADRAO if caminho is None else caminho)
    if _PASTA_PORTATIL is not None and identidade == _identidade_caminho(CAMINHO_PADRAO):
        return _PASTA_PORTATIL / "referencia.sqlite3"

    if os.name == "nt":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "Cifra"
    else:
        base = Path.home() / ".cifra"
    nome = hashlib.sha256(identidade.encode("utf-8")).hexdigest()
    return base / "referencias" / f"{nome}.sqlite3"


def _versao(conexao):
    return conexao.execute("PRAGMA main.user_version").fetchone()[0]


def _resumo_cofre(conexao):
    """Resume o esquema e os valores lógicos, independentemente da paginação do SQLite."""
    resumo = hashlib.sha256(b"Cifra:referencia:v1\0")
    consultas = (
        "SELECT type, name, tbl_name, sql FROM main.sqlite_schema ORDER BY type, name",
        "SELECT id, nome, email, salt, iteracoes, verificador FROM main.usuario ORDER BY id",
        "SELECT id, id_usuario, blob FROM main.credencial ORDER BY id",
        "SELECT name, seq FROM main.sqlite_sequence ORDER BY name, seq",
    )
    for consulta in consultas:
        resumo.update(b"T")
        for linha in conexao.execute(consulta):
            resumo.update(b"L")
            for valor in linha:
                dado = b"B" + valor if isinstance(valor, bytes) else json.dumps(valor).encode("ascii")
                resumo.update(len(dado).to_bytes(8, "big"))
                resumo.update(dado)
    return resumo.digest()


def _referencia_ausente():
    return ReferenciaCofreAusente(
        "A referência local de integridade deste cofre está ausente ou inválida. "
        "Preserve o banco e recoloque a referência correspondente."
    )


def _conferir_referencia(conexao, versao, referencia):
    if referencia is None or referencia["caminho"] != conexao.identidade_cofre:
        raise _referencia_ausente()
    if versao != VERSAO_COM_REFERENCIA or _resumo_cofre(conexao) != referencia["resumo"]:
        raise CofreDivergente(
            "O banco não corresponde à última versão registrada neste dispositivo. "
            "Ele pode ter sido substituído por uma cópia antiga ou alterado fora do Cifra. "
            "Preserve os arquivos e recoloque a versão atual."
        )


def _ler_referencia(conexao):
    return conexao.execute(
        "SELECT caminho, resumo FROM estado_cifra.referencia WHERE id = 1"
    ).fetchone()


def _anexar_referencia(conexao, caminho_estado):
    if _versao(conexao) == VERSAO_COM_REFERENCIA and not caminho_estado.is_file():
        raise _referencia_ausente()
    caminho_estado.parent.mkdir(parents=True, exist_ok=True)
    conexao.execute("ATTACH DATABASE ? AS estado_cifra", (str(caminho_estado),))
    # A confirmação de duas bases em disco requer rollback journal nas duas.
    for base in _BASES_PROTEGIDAS:
        modo = conexao.execute(f"PRAGMA {base}.journal_mode = DELETE").fetchone()[0]
        if modo != "delete":
            raise ErroDeBanco("Não foi possível ativar a gravação conjunta do cofre e da referência.")
        conexao.execute(f"PRAGMA {base}.synchronous = EXTRA")


def _iniciar_banco(conexao):
    with conexao:
        conexao.execute("BEGIN IMMEDIATE")
        versao = _versao(conexao)
        if versao > VERSAO_COM_REFERENCIA:
            raise ErroDeBanco("Este banco requer uma versão mais recente do Cifra.")
        if conexao.identidade_cofre is None:
            if versao == VERSAO_COM_REFERENCIA:
                raise _referencia_ausente()
            _preparar_esquema(conexao)
            return

        conexao.execute(
            "CREATE TABLE IF NOT EXISTS estado_cifra.referencia ("
            "id INTEGER PRIMARY KEY CHECK (id = 1), caminho TEXT NOT NULL, resumo BLOB NOT NULL)"
        )
        referencia = _ler_referencia(conexao)
        if referencia is not None or versao == VERSAO_COM_REFERENCIA:
            _conferir_referencia(conexao, versao, referencia)
            return

        _preparar_esquema(conexao)
        conexao.execute(f"PRAGMA main.user_version = {VERSAO_COM_REFERENCIA}")
        conexao.execute(
            "INSERT INTO estado_cifra.referencia (id, caminho, resumo) VALUES (1, ?, ?)",
            (conexao.identidade_cofre, _resumo_cofre(conexao)),
        )


@contextmanager
def _transacao_cofre(conexao, *, escrita=False):
    protegida = getattr(conexao, "identidade_cofre", None) is not None
    if not protegida and not escrita:
        yield
        return

    with conexao:
        if protegida:
            conexao.execute("BEGIN IMMEDIATE" if escrita else "BEGIN")
            if escrita and any(
                conexao.execute(f"PRAGMA {base}.journal_mode").fetchone()[0] != "delete"
                for base in _BASES_PROTEGIDAS
            ):
                raise ErroDeBanco("O modo de gravação do cofre ou da referência foi alterado.")
            # A leitura de main primeiro mantém a ordem dos bloqueios das duas bases.
            _conferir_referencia(conexao, _versao(conexao), _ler_referencia(conexao))
        yield
        if protegida and escrita:
            conexao.execute(
                "UPDATE estado_cifra.referencia SET resumo = ? WHERE id = 1",
                (_resumo_cofre(conexao),),
            )


def _traduzir_erros_sqlite(funcao):
    """Converte erros do SQLite no tipo de erro que as telas sabem tratar."""
    @wraps(funcao)
    def wrapper(*args, **kwargs):
        """Executa a operação original e traduz apenas as falhas do SQLite."""
        try:
            return funcao(*args, **kwargs)
        except ErroDeBanco:
            raise
        except sqlite3.Error as erro:
            raise ErroDeBanco(
                "Falha ao acessar o banco de dados local."
            ) from erro

    return wrapper


def _agora_utc():
    """Devolve a data e a hora atuais em UTC, no formato ISO."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def conectar(caminho=None, *, caminho_estado=None):
    """Abre o cofre padrão protegido ou uma base avulsa com referência explícita."""
    caminho = Path(CAMINHO_PADRAO if caminho is None else caminho)
    identidade = _identidade_caminho(caminho)
    cofre_padrao = identidade == _identidade_caminho(CAMINHO_PADRAO)
    if caminho_estado is None and cofre_padrao:
        caminho_estado = caminho_referencia(caminho)
    if cofre_padrao and _PASTA_PORTATIL is not None:
        # No pendrive, a identidade acompanha o par de arquivos quando o caminho muda.
        identidade = "cifra-portatil:dados/cifra.db"
    conexao = None

    try:
        if caminho_estado is not None:
            caminho_estado = Path(caminho_estado)
            if caminho_estado.exists() and not caminho.is_file():
                raise CofreDivergente("O banco local registrado está ausente. Recoloque a versão atual.")
        caminho.parent.mkdir(parents=True, exist_ok=True)
        conexao = sqlite3.connect(caminho, factory=_ConexaoCifra)
        conexao.row_factory = sqlite3.Row
        conexao.execute("PRAGMA foreign_keys = ON")
        conexao.execute("PRAGMA trusted_schema = OFF")
        if caminho_estado is not None:
            _anexar_referencia(conexao, caminho_estado)
            conexao.identidade_cofre = identidade
        _iniciar_banco(conexao)
        return conexao
    except ErroDeBanco:
        if conexao is not None:
            conexao.close()
        raise
    except (sqlite3.Error, OSError) as erro:
        if conexao is not None:
            conexao.close()
        raise ErroDeBanco(
            f"Não foi possível abrir o banco local em {caminho}."
        ) from erro


@_traduzir_erros_sqlite
def existe_usuario(conexao):
    """Verifica se a conta principal já foi cadastrada."""
    with _transacao_cofre(conexao):
        linha = conexao.execute("SELECT COUNT(*) AS total FROM usuario").fetchone()
    return linha["total"] > 0


@_traduzir_erros_sqlite
def criar_usuario(conexao, nome, email, senha_mestra, iteracoes=None):
    """Cria salt e chave, salva um verificador cifrado e cadastra a única conta local."""
    if existe_usuario(conexao):
        raise ContaJaCadastrada()

    if iteracoes is None:
        iteracoes = cripto.ITERACOES

    salt = cripto.gerar_salt()
    chave = cripto.derivar_chave(senha_mestra, salt, iteracoes)
    verificador = cripto.cifrar(chave, FRASE_VERIFICACAO, AAD_VERIFICADOR)

    with _transacao_cofre(conexao, escrita=True):
        cursor = conexao.execute(
            "INSERT INTO usuario (nome, email, salt, iteracoes, verificador) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT DO NOTHING",
            (nome, email, salt, iteracoes, verificador),
        )
        if cursor.rowcount == 0:
            raise ContaJaCadastrada()

    return cursor.lastrowid, chave


@_traduzir_erros_sqlite
def obter_usuario(conexao):
    """Lê o nome e o e-mail usados pela tela de login, sem abrir as credenciais."""
    with _transacao_cofre(conexao):
        linha = conexao.execute("SELECT id, nome, email FROM usuario LIMIT 1").fetchone()
    if linha is None:
        raise ErroDeBanco("Nenhuma conta principal cadastrada.")
    return dict(linha)


@_traduzir_erros_sqlite
def abrir_vault(conexao, senha_mestra):
    """Deriva a chave com os parâmetros salvos e valida o conteúdo do verificador."""
    with _transacao_cofre(conexao):
        linha = conexao.execute(
            "SELECT id, salt, iteracoes, verificador FROM usuario LIMIT 1"
        ).fetchone()
    if linha is None:
        raise ErroDeBanco("Nenhuma conta principal cadastrada.")

    if (
        not isinstance(linha["salt"], bytes)
        or len(linha["salt"]) != cripto.TAMANHO_SALT
        or type(linha["iteracoes"]) is not int
        or not 1 <= linha["iteracoes"] <= cripto.MAX_ITERACOES
    ):
        raise ErroDeBanco("Dados de autenticação inválidos no banco local.")
    chave = cripto.derivar_chave(
        senha_mestra, linha["salt"], linha["iteracoes"]
    )
    verificado = cripto.decifrar(chave, linha["verificador"], AAD_VERIFICADOR)
    if verificado != FRASE_VERIFICACAO:
        raise cripto.FalhaDeAutenticacao("Não foi possível abrir o cofre.")

    return linha["id"], chave


def _empacotar(
    site,
    usuario,
    senha,
    hibp_ocorrencias=None,
    hibp_verificado_em=None,
    modificado_em=None,
):
    """Valida e transforma os campos da credencial em JSON pronto para ser cifrado."""
    dados = {
        "site": site,
        "usuario": usuario,
        "senha": senha,
        "hibp_ocorrencias": hibp_ocorrencias,
        "hibp_verificado_em": hibp_verificado_em,
        "modificado_em": modificado_em,
    }
    _validar_dados(dados)
    return json.dumps(dados).encode("utf-8")


def _desempacotar(conteudo):
    """Lê o JSON decifrado, completa campos antigos e valida os tipos recebidos."""
    try:
        dados = json.loads(conteudo.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise ErroDeBanco("Conteúdo de credencial inválido.") from erro

    if not isinstance(dados, dict):
        raise ErroDeBanco("Conteúdo de credencial inválido.")

    obrigatorios = ("site", "usuario", "senha")
    if any(campo not in dados for campo in obrigatorios):
        raise ErroDeBanco("Conteúdo de credencial incompleto.")


    # Registros antigos continuam legíveis mesmo sem estes campos opcionais.
    dados.setdefault("hibp_ocorrencias", None)
    dados.setdefault("hibp_verificado_em", None)
    dados.setdefault("modificado_em", None)

    _validar_dados(dados)
    return dados


def _validar_dados(dados):
    """Recusa campos com tipos errados, datas inválidas e resultados HIBP incompletos."""
    for campo in ("site", "usuario", "senha"):
        if not isinstance(dados[campo], str):
            raise ErroDeBanco("Os campos da credencial devem conter texto.")
    ocorrencias = dados["hibp_ocorrencias"]
    if ocorrencias is not None and (type(ocorrencias) is not int or ocorrencias < 0):
        raise ErroDeBanco("Estado HIBP inválido na credencial.")
    for campo in ("hibp_verificado_em", "modificado_em"):
        valor = dados[campo]
        if valor is not None:
            try:
                if not isinstance(valor, str):
                    raise ValueError
                datetime.fromisoformat(valor)
            except ValueError as erro:
                raise ErroDeBanco("Data inválida na credencial.") from erro
    if (ocorrencias is None) != (dados["hibp_verificado_em"] is None):
        raise ErroDeBanco("A verificação HIBP precisa de resultado e data.")


def _aad(id_credencial):
    """Converte o identificador em bytes para vincular a cifra à credencial correta."""
    return str(id_credencial).encode("utf-8")


@_traduzir_erros_sqlite
def adicionar_credencial(
    conexao,
    chave,
    id_usuario,
    site,
    usuario,
    senha,
    hibp_ocorrencias=None,
    hibp_verificado_em=None,
    modificado_em=None,
):
    """Reserva o identificador, cifra os campos e salva tudo na mesma transação."""
    if modificado_em is None:
        modificado_em = _agora_utc()

    # Se a cifragem falhar, a transação desfaz também a reserva do identificador.
    with _transacao_cofre(conexao, escrita=True):
        cursor = conexao.execute(
            "INSERT INTO credencial (id_usuario, blob) VALUES (?, ?)",
            (id_usuario, b""),
        )
        id_credencial = cursor.lastrowid

        blob = cripto.cifrar(
            chave,
            _empacotar(
                site,
                usuario,
                senha,
                hibp_ocorrencias,
                hibp_verificado_em,
                modificado_em,
            ),
            _aad(id_credencial),
        )
        conexao.execute(
            "UPDATE credencial SET blob = ? WHERE id = ?",
            (blob, id_credencial),
        )

    return id_credencial


@_traduzir_erros_sqlite
def listar_credenciais(
    conexao,
    chave,
    id_usuario,
    incluir_senha=True,
    *,
    incluir_blob=False,
):
    """Lista as credenciais da conta e permite obter a versão cifrada de cada linha."""
    with _transacao_cofre(conexao):
        linhas = conexao.execute(
            "SELECT id, blob FROM credencial WHERE id_usuario = ? ORDER BY id",
            (id_usuario,),
        ).fetchall()

    credenciais = []
    danificadas = []
    for linha in linhas:
        try:
            conteudo = cripto.decifrar(chave, linha["blob"], _aad(linha["id"]))
            credencial = _desempacotar(conteudo)
        except (cripto.FalhaDeAutenticacao, ErroDeBanco):
            danificadas.append(linha["id"])
            continue
        credencial["id"] = linha["id"]
        if not incluir_senha:
            credencial.pop("senha", None)
        if incluir_blob:
            credencial["_blob"] = linha["blob"]
        credenciais.append(credencial)

    if danificadas:
        raise CredenciaisDanificadas(credenciais, danificadas)
    return credenciais


@_traduzir_erros_sqlite
def obter_credencial(conexao, chave, id_credencial, *, blob_esperado=None):
    """Decifra uma credencial, conferindo a versão solicitada quando fornecida."""
    with _transacao_cofre(conexao):
        linha = conexao.execute(
            "SELECT id, blob FROM credencial WHERE id = ?", (id_credencial,)
        ).fetchone()
    if blob_esperado is not None and (linha is None or linha["blob"] != blob_esperado):
        raise ConflitoDeEdicao("A credencial mudou ou foi excluída.")
    if linha is None:
        raise ErroDeBanco(f"Credencial {id_credencial} não encontrada.")

    credencial = _desempacotar(
        cripto.decifrar(chave, linha["blob"], _aad(linha["id"]))
    )
    credencial["id"] = linha["id"]
    credencial["_blob"] = linha["blob"]
    return credencial


@_traduzir_erros_sqlite
def atualizar_credencial(
    conexao,
    chave,
    id_credencial,
    site,
    usuario,
    senha,
    hibp_ocorrencias=None,
    hibp_verificado_em=None,
    modificado_em=_MODIFICADO_AGORA,
    *,
    blob_esperado=None,
):
    """Substitui os campos cifrados e a data; sem resultado informado, remove o estado HIBP antigo."""
    if modificado_em is _MODIFICADO_AGORA:
        modificado_em = _agora_utc()
    if blob_esperado is None:
        blob_esperado = obter_credencial(conexao, chave, id_credencial)["_blob"]

    blob = cripto.cifrar(
        chave,
        _empacotar(
            site,
            usuario,
            senha,
            hibp_ocorrencias,
            hibp_verificado_em,
            modificado_em,
        ),
        _aad(id_credencial),
    )
    with _transacao_cofre(conexao, escrita=True):
        cursor = conexao.execute(
            "UPDATE credencial SET blob = ? WHERE id = ? AND blob = ?",
            (blob, id_credencial, blob_esperado),
        )
        if cursor.rowcount == 0:
            raise ConflitoDeEdicao("A credencial mudou ou foi excluída. Reabra-a antes de salvar.")
    return blob


@_traduzir_erros_sqlite
def atualizar_estado_hibp(
    conexao,
    chave,
    id_credencial,
    ocorrencias,
    verificado_em,
    *,
    senha_esperada=None,
    blob_esperado=None,
):
    """Salva a verificação sem mudar a data de edição e pode conferir a senha consultada."""
    credencial = obter_credencial(conexao, chave, id_credencial)
    if blob_esperado is not None and credencial["_blob"] != blob_esperado:
        raise ConflitoDeEdicao("A credencial mudou. Reabra-a e verifique novamente.")
    # Uma consulta demorada não deve marcar como verificada uma senha diferente.
    if senha_esperada is not None and credencial["senha"] != senha_esperada:
        raise ErroDeBanco("A senha mudou durante a consulta. Verifique novamente.")

    return atualizar_credencial(
        conexao,
        chave,
        id_credencial,
        credencial["site"],
        credencial["usuario"],
        credencial["senha"],
        hibp_ocorrencias=ocorrencias,
        hibp_verificado_em=verificado_em,
        modificado_em=credencial["modificado_em"],
        blob_esperado=credencial["_blob"],
    )


@_traduzir_erros_sqlite
def excluir_credencial(conexao, id_credencial, *, blob_esperado=None):
    """Exclui o registro solicitado e avisa se ele já não existe."""
    with _transacao_cofre(conexao, escrita=True):
        if blob_esperado is None:
            linha = conexao.execute("SELECT blob FROM credencial WHERE id=?", (id_credencial,)).fetchone()
            if linha is None:
                raise ErroDeBanco(f"Credencial {id_credencial} não encontrada.")
            blob_esperado = linha[0]
        cursor = conexao.execute(
            "DELETE FROM credencial WHERE id = ? AND blob = ?", (id_credencial, blob_esperado)
        )
        if cursor.rowcount == 0:
            raise ConflitoDeEdicao("A credencial mudou ou foi excluída. Reabra-a antes de excluir.")
