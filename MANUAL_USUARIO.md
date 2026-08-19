# CapTura — Manual do Usuário

O **CapTura** permite capturar uma região da tela, adicionar setas, linhas, retângulos, círculos, texto e desenho livre, e depois copiar ou salvar a imagem.

## As 3 formas de usar

### 1. Instalado no Windows

Execute `CapTura-Setup.exe`, aceite os Termos de Uso e finalize a instalação. Depois, abra o CapTura pelo menu Iniciar ou pelo atalho criado.

### 2. Executável sem instalação

Abra diretamente `CapTura.exe`. O programa será iniciado sem precisar passar pelo instalador.

### 3. Python / VS Code

Abra a pasta do projeto no VS Code e execute:

```bash
python -m pip install -r requirements.txt
python main.py
```

Também é possível iniciar pelo arquivo `run_local.bat`.

## Como capturar

Depois que o CapTura estiver aberto, ele permanece na bandeja do Windows. Você não precisa abrir o programa novamente a cada print.

Pressione:

```text
Ctrl + Shift + S
```

Selecione a região desejada com o mouse. A captura será aberta automaticamente no editor.

## Múltiplos monitores

O CapTura funciona com um ou vários monitores e foi preparado para telas com escalas diferentes do Windows, como 100%, 125%, 150%, 175% e 200%.

## Atalhos principais

```text
Ctrl + Shift + S   Nova captura
Ctrl + C           Copiar a imagem
Ctrl + S           Salvar a imagem
Ctrl + Z           Desfazer
Ctrl + Y           Refazer
F6                 Nova captura dentro do editor
Esc                Cancelar a seleção
```

## Encerrar o CapTura

Fechar o editor não encerra necessariamente o programa. Para finalizar completamente, clique com o botão direito no ícone do CapTura na bandeja do Windows e escolha **Sair do CapTura**.
