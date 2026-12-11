"""Testa força da senha, cadastro, login, bloqueio por tentativas e encerramento da sessão."""

import pytest

from core import auth, cripto, db

NOME = "Fulaninho"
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
def conta(conexao):
    """Cria uma conta de teste e fecha a sessão inicial para testar o próximo login."""
    auth.cadastrar(conexao, NOME, EMAIL, SENHA, iteracoes=RAPIDO).fechar()
    return conexao

class RelogioFalso:
    """Permite avançar o relógio nos testes sem esperar o tempo real passar."""
    def __init__(self):
        """Inicia o relógio simulado no instante zero."""
        self.agora = 0.0

    def __call__(self):
        """Devolve o instante controlado pelo teste."""
        return self.agora

    def avancar(self, segundos):
        """Avança o relógio simulado pelo número de segundos informado."""
        self.agora += segundos


def test_senha_vazia_e_fraca():
    """Confere a classificação e a pontuação de uma senha vazia."""
    forca = auth.avaliar_forca("")
    assert forca.nivel == auth.FRACA
    assert forca.pontos == 0
    assert forca.proporcao == 0.0

def test_senha_longa_so_de_minusculas_e_fraca():
    """Confere a classificação atual para uma senha sem variedade de caracteres."""
    forca = auth.avaliar_forca("abcdefghijklmno")
    assert forca.nivel == auth.FRACA
    assert forca.criterios["comprimento"] is True
    assert forca.criterios["simbolo"] is False

def test_senha_media_falta_criterio():
    """Confere a classificação média quando falta um dos critérios."""
    forca = auth.avaliar_forca("Abcdefghijkl1")
    assert forca.nivel == auth.MEDIA
    assert forca.criterios["simbolo"] is False

def test_senha_completa_e_forte():
    """Confere a classificação forte quando todos os critérios são atendidos."""
    forca = auth.avaliar_forca("Abcdefgh1234!@")
    assert forca.nivel == auth.FORTE
    assert forca.pontos == 5
    assert forca.proporcao == 1.0
    assert forca.dica == ""

def test_senha_curta_nunca_e_forte():
    """Confere que uma senha muito curta permanece fraca apesar da variedade."""
    forca = auth.avaliar_forca("Ab1!cd")
    assert forca.nivel == auth.FRACA

def test_dica_aparece_quando_nao_esta_forte():
    """Confere a presença de uma dica para melhorar a senha."""
    assert auth.avaliar_forca("abc").dica == auth.DICA_PADRAO


def test_cadastro_abre_sessao(conexao):
    """Confere que o cadastro entrega uma sessão aberta e uma chave válida."""
    sessao = auth.cadastrar(conexao, NOME, EMAIL, SENHA, iteracoes=RAPIDO)
    assert sessao.aberta is True
    assert len(sessao.chave) == cripto.TAMANHO_CHAVE
    assert db.obter_usuario(conexao)["email"] == EMAIL


def test_cadastro_recusa_senha_vazia(conexao):
    """Confere que não é possível cadastrar uma senha mestra vazia."""
    with pytest.raises(ValueError):
        auth.cadastrar(conexao, NOME, EMAIL, "", iteracoes=RAPIDO)


def test_cadastro_recusa_nome_vazio(conexao):
    """Confere a obrigatoriedade do nome no cadastro."""
    with pytest.raises(ValueError):
        auth.cadastrar(conexao, "   ", EMAIL, SENHA, iteracoes=RAPIDO)


def test_cadastro_recusa_email_vazio(conexao):
    """Confere a obrigatoriedade do e-mail no cadastro."""
    with pytest.raises(ValueError):
        auth.cadastrar(conexao, NOME, "   ", SENHA, iteracoes=RAPIDO)


@pytest.mark.parametrize("email", ["@", "@exemplo.com", "fulano@", "fulano@@exemplo.com", "fu lano@exemplo.com"])
def test_cadastro_recusa_email_incompleto_ou_malformado(conexao, email):
    with pytest.raises(ValueError, match="e-mail válido"):
        auth.cadastrar(conexao, NOME, email, SENHA, iteracoes=RAPIDO)
    assert not db.existe_usuario(conexao)


def test_login_preserva_acesso_a_conta_antiga_com_email_incompleto(conexao):
    db.criar_usuario(conexao, NOME, "@", SENHA, iteracoes=RAPIDO)
    assert auth.autenticar(conexao, SENHA).aberta


def test_senha_fraca_cadastra_normalmente(conexao):
    """Confere a decisão de informar a força sem impedir o cadastro de senha fraca."""
    sessao = auth.cadastrar(conexao, NOME, EMAIL, "123", iteracoes=RAPIDO)
    assert sessao.aberta is True

def test_login_com_senha_certa(conta):
    """Confere que a senha correta abre o cofre."""
    sessao = auth.autenticar(conta, SENHA)
    assert sessao.aberta is True
    assert len(sessao.chave) == cripto.TAMANHO_CHAVE

def test_login_com_senha_errada(conta):
    """Confere que uma senha incorreta não abre o cofre."""
    with pytest.raises(cripto.FalhaDeAutenticacao):
        auth.autenticar(conta, "errada")

def test_chave_da_sessao_abre_as_credenciais(conta):
    """Confere que a chave de uma nova sessão abre os dados salvos anteriormente."""
    sessao = auth.autenticar(conta, SENHA)
    id_cred = db.adicionar_credencial(
        conta, sessao.chave, sessao.id_usuario, "banco.com", "fulano", "s3nh4"
    )
    outra = auth.autenticar(conta, SENHA)
    assert db.obter_credencial(conta, outra.chave, id_cred)["senha"] == "s3nh4"


def test_fechar_zera_chave(conta):
    """Confere que encerrar a sessão zera sua cópia da chave."""
    sessao = auth.autenticar(conta, SENHA)
    copia = sessao.chave
    sessao.fechar()
    assert copia == bytearray(cripto.TAMANHO_CHAVE)

def test_sessao_fechada_recusa_chave(conta):
    """Confere que uma sessão encerrada não entrega mais a chave."""
    sessao = auth.autenticar(conta, SENHA)
    sessao.fechar()
    with pytest.raises(auth.SessaoFechada):
        sessao.chave

def test_fechar_duas_vezes_nao_quebra(conta):
    """Confere que encerrar novamente a mesma sessão não causa erro."""
    sessao = auth.autenticar(conta, SENHA)
    sessao.fechar()
    sessao.fechar()
    assert sessao.aberta is False

def test_chave_nao_aparece_repr(conta):
    """Confere que a representação textual da sessão não mostra a chave."""
    sessao = auth.autenticar(conta, SENHA)
    assert "bytearray" not in repr(sessao)


def test_duas_falhas_nao_bloqueiam(conta):
    """Confere que o bloqueio não começa antes da terceira tentativa incorreta."""
    controle = auth.ControleDeTentativas()
    for _ in range(2):
        with pytest.raises(cripto.FalhaDeAutenticacao):
            auth.autenticar(conta, "errada", controle)
    assert controle.esta_bloqueado() is False

def test_terceira_falha_bloqueia(conta):
    """Confere que a terceira falha inicia o tempo de espera."""
    controle = auth.ControleDeTentativas()
    for _ in range(2):
        with pytest.raises(cripto.FalhaDeAutenticacao):
            auth.autenticar(conta, "errada", controle)

    with pytest.raises(auth.ContaBloqueada) as erro:
        auth.autenticar(conta, "errada", controle)
    assert erro.value.segundos_restantes == auth.SEGUNDOS_BLOQUEIO

def test_bloqueio_recusa_ate_senha_correta(conta):
    """Confere que a espera é obrigatória mesmo ao informar a senha correta."""
    controle = auth.ControleDeTentativas()
    for _ in range(3):
        with pytest.raises((cripto.FalhaDeAutenticacao, auth.ContaBloqueada)):
            auth.autenticar(conta, "errada", controle)

    with pytest.raises(auth.ContaBloqueada):
        auth.autenticar(conta, SENHA, controle)

def test_bloqueio_expira(conta):
    """Avança o relógio simulado e confere a liberação do login."""
    relogio = RelogioFalso()
    controle = auth.ControleDeTentativas(relogio=relogio)
    for _ in range(3):
        with pytest.raises((cripto.FalhaDeAutenticacao, auth.ContaBloqueada)):
            auth.autenticar(conta, "errada", controle)

    relogio.avancar(auth.SEGUNDOS_BLOQUEIO)
    assert controle.esta_bloqueado() is False
    assert auth.autenticar(conta, SENHA, controle).aberta is True


def test_bloqueio_nao_reaparece_apos_expirar_fracionado(conta):
    """Confere que frações de segundo não fazem um bloqueio expirado reaparecer."""
    relogio = RelogioFalso()
    controle = auth.ControleDeTentativas(relogio=relogio)

    for _ in range(3):
        with pytest.raises((cripto.FalhaDeAutenticacao, auth.ContaBloqueada)):
            auth.autenticar(conta, "errada", controle)

    relogio.avancar(auth.SEGUNDOS_BLOQUEIO + 0.1)
    assert controle.segundos_restantes() == 0
    assert controle.esta_bloqueado() is False

def test_senha_sem_numero_nao_e_forte():
    """Confere que a ausência de números reduz a classificação da senha."""
    forca = auth.avaliar_forca("Abcdefghijkl!@")
    assert forca.nivel == auth.MEDIA
    assert forca.criterios["numero"] is False
