"""Testa a persistência e a leitura das credenciais usando bancos descartáveis."""

import pytest

from core import cripto, db

NOME = "Fulano de Tal"
EMAIL = "fulano@exemplo.com"
SENHA = "senha-mestra-de-teste"

# Iterações menores deixam os testes rápidos; o custo real é medido em medir.py.
RAPIDO = 1_000

@pytest.fixture

def conexao(tmp_path):
    """Abre um banco temporário para o teste e fecha a conexão ao terminar."""
    con = db.conectar(tmp_path / "teste.db")
    yield con
    con.close()

@pytest.fixture

def vault(conexao):
    """Cria uma conta de teste e devolve conexão, identificador e chave."""
    id_usuario, chave = db.criar_usuario(
        conexao, NOME, EMAIL, SENHA, iteracoes=RAPIDO
    )
    return conexao, id_usuario, chave


def test_banco_novo_nao_tem_conta(conexao):
    """Confere que um banco recém-criado ainda não possui conta."""
    assert db.existe_usuario(conexao) is False

def test_criar_conta(conexao):
    """Confere o cadastro, o tamanho da chave e os dados públicos salvos."""
    id_usuario, chave = db.criar_usuario(
        conexao, NOME, EMAIL, SENHA, iteracoes=RAPIDO
    )
    assert db.existe_usuario(conexao) is True
    assert len(chave) == cripto.TAMANHO_CHAVE
    assert db.obter_usuario(conexao) == {
        "id": id_usuario, "nome": NOME, "email": EMAIL
    }

def test_segunda_conta_e_recusada(vault):
    """Confere a regra de uma única conta por banco local."""
    conexao, _, _ = vault
    with pytest.raises(db.ErroDeBanco):
        db.criar_usuario(conexao, "Outro", "outro@x.com", "outra", iteracoes=RAPIDO)

def test_senha_mestra_nunca_vai_para_o_banco(vault):
    """Confere que a senha mestra em claro não aparece nos campos da conta."""
    conexao, _, _ = vault
    linha = conexao.execute(
        "SELECT nome, email, salt, iteracoes, verificador FROM usuario"
    ).fetchone()
    bruto = repr(tuple(linha)).encode("utf-8")
    assert SENHA.encode("utf-8") not in bruto


def test_login_com_senha_certa(vault):
    """Confere que a senha correta abre o cofre."""
    conexao, id_usuario, chave = vault
    assert db.abrir_vault(conexao, SENHA) == (id_usuario, chave)

def test_login_com_senha_errada(vault):
    """Confere que uma senha incorreta não abre o cofre."""
    conexao, _, _ = vault
    with pytest.raises(cripto.FalhaDeAutenticacao):
        db.abrir_vault(conexao, "senha-errada")

def test_login_usa_as_iteracoes_do_banco_e_sem_constante(vault, monkeypatch):
    """Confere que mudar o padrão do código não impede abrir contas antigas."""
    conexao, id_usuario, chave = vault
    monkeypatch.setattr(cripto, "ITERACOES", RAPIDO * 7)
    assert db.abrir_vault(conexao, SENHA) == (id_usuario, chave)


def test_adicionar_e_ler_de_volta(vault):
    """Confere se uma credencial salva pode ser lida com os mesmos dados."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao, chave, id_usuario, "github.com", "jonathan", "H4$kQ!z9"
    )
    lida = db.obter_credencial(conexao, chave, id_cred)

    assert lida["id"] == id_cred
    assert lida["site"] == "github.com"
    assert lida["usuario"] == "jonathan"
    assert lida["senha"] == "H4$kQ!z9"
    assert lida["hibp_ocorrencias"] is None
    assert lida["hibp_verificado_em"] is None
    assert lida["modificado_em"] is not None

def test_caracteres_quebrariam_um_separador(vault):
    """Confere que aspas, barras e quebras de linha sobrevivem à gravação."""
    conexao, id_usuario, chave = vault
    senha = 'a|b"c\'d{e}f\\g\nh'
    id_cred = db.adicionar_credencial(
        conexao, chave, id_usuario, "site|estranho", "usu|ario", senha
    )
    assert db.obter_credencial(conexao, chave, id_cred)["senha"] == senha

def test_acentos_sobrevivem_ao_ciclo(vault):
    """Confere que o banco preserva os caracteres acentuados."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao, chave, id_usuario, "empresa.com.br", "joão", "çãôü-senha"
    )
    assert db.obter_credencial(conexao, chave, id_cred)["usuario"] == "joão"

def test_listar_devolve_tudo_em_ordem(vault):
    """Confere se a listagem devolve todos os registros na ordem de criação."""
    conexao, id_usuario, chave = vault
    for site in ("a.com", "b.com", "c.com"):
        db.adicionar_credencial(conexao, chave, id_usuario, site, "u", "s")

    lista = db.listar_credenciais(conexao, chave, id_usuario)
    assert [c["site"] for c in lista] == ["a.com", "b.com", "c.com"]

def test_listar_pode_omitir_senha(vault):
    """Confere que a lista do painel pode ser carregada sem devolver senhas."""
    conexao, id_usuario, chave = vault
    db.adicionar_credencial(
        conexao, chave, id_usuario, "a.com", "u", "segredo"
    )

    lista = db.listar_credenciais(
        conexao, chave, id_usuario, incluir_senha=False
    )

    assert len(lista) == 1
    assert "senha" not in lista[0]
    assert lista[0]["site"] == "a.com"


def test_listar_em_vault_vazio(vault):
    """Confere que um cofre vazio devolve uma lista vazia."""
    conexao, id_usuario, chave = vault
    assert db.listar_credenciais(conexao, chave, id_usuario) == []

def test_credencial_inexistente(vault):
    """Confere o erro ao tentar ler um registro inexistente."""
    conexao, _, chave = vault
    with pytest.raises(db.ErroDeBanco):
        db.obter_credencial(conexao, chave, 999)


def test_site_e_usuario_nao_ficam_legiveis_no_banco(vault):
    """Confere que site e usuário não aparecem em claro no conteúdo salvo."""
    conexao, id_usuario, chave = vault
    db.adicionar_credencial(
        conexao, chave, id_usuario, "bancodobrasil.com.br", "jonathan", "s"
    )
    blob = conexao.execute("SELECT blob FROM credencial").fetchone()["blob"]
    assert b"bancodobrasil" not in blob
    assert b"jonathan" not in blob

def test_mover_blob_de_linha_nao_decifra(vault):
    """Confere que copiar a cifra para outra linha invalida a leitura."""
    conexao, id_usuario, chave = vault
    id_a = db.adicionar_credencial(conexao, chave, id_usuario, "a.com", "ua", "sa")
    id_b = db.adicionar_credencial(conexao, chave, id_usuario, "b.com", "ub", "sb")

    blob_a = conexao.execute(
        "SELECT blob FROM credencial WHERE id = ?", (id_a,)).fetchone()["blob"]
    with conexao:
        conexao.execute(
            "UPDATE credencial SET blob = ? WHERE id = ?", (blob_a, id_b)
        )

    with pytest.raises(cripto.FalhaDeAutenticacao):
        db.obter_credencial(conexao, chave, id_b)

def test_credencial_de_outro_vault_nao_abre(vault, tmp_path):
    """Confere que uma chave de outro cofre não abre os registros."""
    conexao, id_usuario, chave = vault
    db.adicionar_credencial(conexao, chave, id_usuario, "a.com", "u", "s")

    outra = db.conectar(tmp_path / "outro.db")
    _, chave_alheia = db.criar_usuario(
        outra, "Outro", "o@x.com", "outra-senha", iteracoes=RAPIDO
    )
    outra.close()

    with pytest.raises(db.CredenciaisDanificadas) as erro:
        db.listar_credenciais(conexao, chave_alheia, id_usuario)
    assert erro.value.credenciais == []


def test_atualizar(vault):
    """Confere a alteração de usuário e senha de uma credencial."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao, chave, id_usuario, "a.com", "antigo", "antiga"
    )
    db.atualizar_credencial(conexao, chave, id_cred, "a.com", "novo", "nova")

    lida = db.obter_credencial(conexao, chave, id_cred)
    assert lida["usuario"] == "novo"
    assert lida["senha"] == "nova"

def test_atualizar_inexistente(vault):
    """Confere o erro ao editar uma credencial inexistente."""
    conexao, _, chave = vault
    with pytest.raises(db.ErroDeBanco):
        db.atualizar_credencial(conexao, chave, 999, "a.com", "u", "s")

def test_excluir(vault):
    """Confere que a exclusão remove a credencial da listagem."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(conexao, chave, id_usuario, "a.com", "u", "s")
    db.excluir_credencial(conexao, id_cred)
    assert db.listar_credenciais(conexao, chave, id_usuario) == []

def test_excluir_inexistente(vault):
    """Confere o erro ao excluir um registro inexistente."""
    conexao, _, _ = vault
    with pytest.raises(db.ErroDeBanco):
        db.excluir_credencial(conexao, 999)

def test_persistencia_entre_conexoes(vault, tmp_path):
    """Fecha e reabre o banco para conferir que os dados continuam disponíveis."""
    conexao, id_usuario, chave = vault
    caminho = tmp_path / "teste.db"
    db.adicionar_credencial(conexao, chave, id_usuario, "a.com", "u", "s")
    conexao.close()

    reaberta = db.conectar(caminho)
    _, chave_nova = db.abrir_vault(reaberta, SENHA)
    lista = db.listar_credenciais(reaberta, chave_nova, id_usuario)
    reaberta.close()

    assert [c["site"] for c in lista] == ["a.com"]


def test_adicionar_com_estado_hibp(vault):
    """Confere a gravação conjunta da credencial e do resultado HIBP."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao,
        chave,
        id_usuario,
        "a.com",
        "u",
        "s",
        hibp_ocorrencias=42,
        hibp_verificado_em="2026-09-18T18:00:00+00:00",
    )

    lida = db.obter_credencial(conexao, chave, id_cred)
    assert lida["hibp_ocorrencias"] == 42
    assert lida["hibp_verificado_em"] == "2026-09-18T18:00:00+00:00"


def test_atualizar_estado_hibp_sem_alterar_credencial(vault):
    """Confere que verificar vazamentos preserva site, usuário e senha."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao, chave, id_usuario, "a.com", "u", "senha-original"
    )

    db.atualizar_estado_hibp(
        conexao,
        chave,
        id_cred,
        0,
        "2026-09-18T18:01:00+00:00",
    )

    lida = db.obter_credencial(conexao, chave, id_cred)
    assert lida["site"] == "a.com"
    assert lida["usuario"] == "u"
    assert lida["senha"] == "senha-original"
    assert lida["hibp_ocorrencias"] == 0
    assert lida["hibp_verificado_em"] == "2026-09-18T18:01:00+00:00"


def test_editar_invalida_hibp_por_padrao(vault):
    """Confere que editar uma senha descarta o resultado anterior por padrão."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao,
        chave,
        id_usuario,
        "a.com",
        "u",
        "senha-antiga",
        hibp_ocorrencias=12,
        hibp_verificado_em="2026-09-18T18:02:00+00:00",
    )

    db.atualizar_credencial(
        conexao,
        chave,
        id_cred,
        "a.com",
        "u",
        "senha-nova",
    )

    lida = db.obter_credencial(conexao, chave, id_cred)
    assert lida["hibp_ocorrencias"] is None
    assert lida["hibp_verificado_em"] is None


def test_editar_pode_preservar_estado_hibp_explicitamente(vault):
    """Confere que a edição pode manter a verificação da mesma senha."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao,
        chave,
        id_usuario,
        "a.com",
        "u",
        "senha",
        hibp_ocorrencias=0,
        hibp_verificado_em="2026-09-18T18:03:00+00:00",
    )

    db.atualizar_credencial(
        conexao,
        chave,
        id_cred,
        "novo-site.com",
        "novo-u",
        "senha",
        hibp_ocorrencias=0,
        hibp_verificado_em="2026-09-18T18:03:00+00:00",
    )

    lida = db.obter_credencial(conexao, chave, id_cred)
    assert lida["site"] == "novo-site.com"
    assert lida["hibp_ocorrencias"] == 0
    assert lida["hibp_verificado_em"] == "2026-09-18T18:03:00+00:00"


def test_blob_antigo_sem_campos_hibp_continua_compativel(vault):
    """Confere a leitura de registros antigos sem datas ou campos HIBP."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao, chave, id_usuario, "a.com", "u", "s"
    )

    conteudo_antigo = b'{"site": "a.com", "usuario": "u", "senha": "s"}'
    blob_antigo = cripto.cifrar(
        chave,
        conteudo_antigo,
        str(id_cred).encode("utf-8"),
    )

    with conexao:
        conexao.execute(
            "UPDATE credencial SET blob = ? WHERE id = ?",
            (blob_antigo, id_cred),
        )

    lida = db.obter_credencial(conexao, chave, id_cred)
    assert lida["hibp_ocorrencias"] is None
    assert lida["hibp_verificado_em"] is None
    assert lida["modificado_em"] is None


def test_atualizar_credencial_muda_data_de_modificacao(vault):
    """Confere que salvar uma edição atualiza a data de modificação."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao,
        chave,
        id_usuario,
        "a.com",
        "u",
        "s",
        modificado_em="2020-01-01T00:00:00+00:00",
    )

    db.atualizar_credencial(
        conexao, chave, id_cred, "b.com", "u2", "s2"
    )

    lida = db.obter_credencial(conexao, chave, id_cred)
    assert lida["modificado_em"] != "2020-01-01T00:00:00+00:00"


def test_atualizar_hibp_preserva_data_de_modificacao(vault):
    """Confere que uma consulta HIBP não muda a data de edição."""
    conexao, id_usuario, chave = vault
    modificado = "2020-01-01T00:00:00+00:00"
    id_cred = db.adicionar_credencial(
        conexao,
        chave,
        id_usuario,
        "a.com",
        "u",
        "s",
        modificado_em=modificado,
    )

    db.atualizar_estado_hibp(
        conexao,
        chave,
        id_cred,
        10,
        "2026-09-18T18:10:00+00:00",
    )

    lida = db.obter_credencial(conexao, chave, id_cred)
    assert lida["modificado_em"] == modificado


def test_erro_sqlite_e_convertido_em_erro_de_banco(tmp_path):
    """Confere o tratamento de uma operação feita em conexão fechada."""
    conexao = db.conectar(tmp_path / "fechado.db")
    conexao.close()

    with pytest.raises(db.ErroDeBanco):
        db.existe_usuario(conexao)


def test_blob_com_json_invalido_vira_erro_de_banco(vault):
    """Confere que conteúdo cifrado com JSON inválido produz erro tratável."""
    conexao, id_usuario, chave = vault
    id_cred = db.adicionar_credencial(
        conexao, chave, id_usuario, "a.com", "u", "s"
    )

    blob = cripto.cifrar(
        chave,
        b"isto-nao-e-json",
        str(id_cred).encode("utf-8"),
    )
    with conexao:
        conexao.execute(
            "UPDATE credencial SET blob = ? WHERE id = ?",
            (blob, id_cred),
        )

    with pytest.raises(db.ErroDeBanco):
        db.obter_credencial(conexao, chave, id_cred)
