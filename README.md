# Cifra

Gerenciador local de senhas. O alvo é Windows. Use Python 3.12 com Tkinter.

## Distribuições para Windows x64

- **Portátil para a apresentação.** Extraia `Cifra-1.0.6-Portatil-Windows-x64.zip` por inteiro para uma pasta gravável no pendrive. Abra `Cifra.exe` dentro da pasta extraída. O marcador `Cifra.portatil` ativa esse modo. O cofre e a referência ficam em `dados/cifra.db` e `dados/referencia.sqlite3`. Para atualizar uma cópia com dados, feche o Cifra e copie a pasta `dados` inteira da edição anterior para a nova pasta extraída antes de abri-la. Use dados fictícios para a apresentação.
- **Instalável histórico do TCC.** A versão 1.0.0 foi validada com instalação por usuário e atalho no menu Iniciar. O banco fica em `%LOCALAPPDATA%\Cifra\cifra.db` e a referência em `%LOCALAPPDATA%\Cifra\referencias`, como previsto no TCC. A desinstalação preserva esses arquivos. [Registro de distribuição](../Preparacao-Cifra-TCC.md#distribuição-windows-do-cifra-100)

Os dois pacotes incluem o ambiente necessário para rodar o Cifra. Para levar um cofre portátil a outro computador, mantenha os dois arquivos de `dados/` juntos na pasta do aplicativo. A versão instalável e a portátil usam cofres próprios.

## Executar no Windows

Abra o terminal na pasta do projeto:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe app.py
```

Na execução pelo código, `cifra.db` é criado nesta pasta. O pacote não contém
banco pessoal nem dados de demonstração. A senha mestra não pode ser recuperada.
O indicador de força é informativo; o cadastro aceita uma senha não vazia.

## Usar um banco existente

Para a primeira abertura de um banco de uma versão sem verificação de integridade,
feche as instâncias antigas, guarde uma cópia de `cifra.db` e coloque o banco no
caminho usado pelo Cifra. A versão atual registra uma referência do estado recebido.

A abertura migra o esquema em uma transação. Os IDs e blobs existentes são
preservados. Novos IDs não reutilizam os IDs excluídos depois da migração.
Um banco com várias contas principais é recusado sem excluir dados.

## Integridade e cópias de segurança

No Windows, na edição instalável e na execução pelo código, a referência fica
em `%LOCALAPPDATA%\Cifra\referencias`, em um arquivo SQLite vinculado ao caminho
do cofre. A edição portátil mantém a referência em `dados/` e reconhece o par
de arquivos mesmo quando a pasta ou a letra da unidade muda. Para localizar a
referência da execução pelo código, rode na pasta do projeto:

```powershell
.venv\Scripts\python.exe -c "from core import db; print(db.caminho_referencia())"
```

O Cifra compara o resumo do banco com a referência e recusa um arquivo antigo ou
alterado. Um cofre registrado também exige sua referência. Para guardar o estado
atual, feche todas as instâncias e preserve juntos `cifra.db` e a referência
correspondente. Na edição instalável, preserve os caminhos originais. Na portátil,
preserve o conteúdo e a estrutura da pasta `dados/`. Se aparecer um aviso de
divergência, preserve os arquivos e recoloque o banco correspondente à referência atual.

A detecção começa no primeiro registro da referência. Ela depende de preservar a
referência mais recente. Uma troca simultânea dos dois arquivos por um par antigo
coerente fica fora desse controle.

## Uso do cofre

O botão **Editar** no detalhe abre o mesmo formulário de **Nova credencial** com os dados preenchidos. O gerador usa o comprimento escolhido e atualiza o rascunho. **Salvar alterações** grava no registro existente e **Cancelar** volta ao detalhe.

Edições, exclusões e verificações HIBP conferem a versão lida pela tela antes
de gravar. Em caso de conflito, copie suas alterações ainda não salvas, saia
da tela e reabra a credencial antes de tentar novamente.

Registros ilegíveis são identificados por um aviso. Os demais continuam
disponíveis. O programa não exclui nem repara automaticamente registros rejeitados.

## Testar

```powershell
.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.venv\Scripts\python.exe -m pytest -q
```

A suíte usa bancos temporários e rede simulada. A integração real é separada:

```powershell
.venv\Scripts\python.exe -m pytest -q testes/integracao_hibp.py
```

Esse último comando consulta a senha pública de teste `password` e depende
da conexão e do serviço HIBP. A consulta não envia a senha completa.

## Gerar as distribuições

Use Python 3.12 para Windows x64 com Tcl/Tk, instale `requirements-build.txt`
no ambiente de build e disponibilize o `ISCC.exe` do Inno Setup 7.1.1.
A partir da pasta do código, rode o script a seguir com os caminhos locais do
Python e do compilador. Os dois arquivos saem em `dist/`.

```powershell
& .\empacotamento\Gerar-Distribuicao.ps1 `
    -Python .\.venv\Scripts\python.exe `
    -CompiladorInno 'C:\caminho\para\ISCC.exe'
```

Para gerar só o ZIP portátil, use o mesmo script com `-SomentePortatil` e o número da versão. Essa opção usa apenas o PyInstaller.

```powershell
& .\empacotamento\Gerar-Distribuicao.ps1 `
    -Python .\.venv\Scripts\python.exe `
    -Versao 1.0.6 -SomentePortatil
```

## Limites

- A aplicação aceita parâmetros PBKDF2 de 1 a 10.000.000 iterações para leitura.
  Novas contas usam 2.400.000. Valores reduzidos são usados nos testes.
- A limpeza do clipboard é agendada para 30 segundos. Em caso de falha,
  são feitas até 15 tentativas, com intervalo de um segundo. O controle
  continua após o logout. Se as tentativas falharem, o programa avisa.
- A comparação preserva texto diferente da senha copiada. Ela não distingue
  outro programa que copie exatamente a mesma sequência nem limpa históricos.
- O limite de rede de cinco segundos não é um prazo total da transferência.
- A validação com usuários e o retorno da suspensão são cenários separados
  dos testes automatizados da suíte padrão.
