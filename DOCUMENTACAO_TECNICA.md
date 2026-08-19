# CapTura — Documentação Técnica

## Visão geral

O CapTura é uma aplicação desktop Windows em Python/PySide6 para captura e anotação de imagens da tela. A aplicação permanece na bandeja do sistema e pode ser acionada pelo atalho global `Ctrl + Shift + S`.

## Tecnologias

- Python 3
- PySide6 / Qt
- `mss` para captura nativa de pixels
- APIs nativas do Windows via `ctypes`
- PyInstaller para geração do `.exe`
- Inno Setup para geração do instalador

## DPI e múltiplos monitores

O CapTura usa `Per-Monitor DPI Aware V2` antes do carregamento do Qt. No executável, essa configuração também é declarada em `CapTura.manifest`.

Cada monitor recebe um overlay independente. A captura da imagem é realizada em pixels físicos com `mss`, enquanto o overlay é apenas uma camada translúcida sobre o desktop real. Assim, o screenshot não é redimensionado para exibição durante a seleção.

Na seleção, a relação entre a área lógica do QWidget e a captura física é calculada dinamicamente pela dimensão real da imagem dividida pela dimensão atual do overlay. Isso permite trabalhar com monitores em 100%, 125%, 150%, 175%, 200% ou combinações diferentes entre eles.

## Estrutura principal

```text
CapTura/
├── assets/
│   ├── captura.ico
│   ├── captura_icon.png
│   ├── captura_icon.svg
│   ├── captura_brand.png
│   └── captura_brand.svg
├── installer/
│   └── CapTura.iss
├── CapTura.manifest
├── main.py
├── requirements.txt
├── run_local.bat
├── build_exe.bat
├── build_installer.bat
├── TERMOS_DE_USO.txt
├── MANUAL_USUARIO.md
└── DOCUMENTACAO_TECNICA.md
```

## Execução local

```bash
python -m pip install -r requirements.txt
python main.py
```

## Build do executável

Execute `build_exe.bat`. O resultado será criado em:

```text
dist\CapTura.exe
```

O build utiliza o manifesto `PerMonitorV2` e incorpora os assets do projeto.

## Build do instalador

Com o Inno Setup instalado, execute `build_installer.bat`. O instalador será gerado em:

```text
dist_installer\CapTura-Setup.exe
```

## Atalho global

O atalho `Ctrl + Shift + S` é registrado com a API `RegisterHotKey` do Windows. Isso evita bibliotecas de monitoramento global do teclado.

## Fluxo de captura

1. O usuário aciona `Ctrl + Shift + S`.
2. O CapTura identifica todos os monitores ativos e seus limites físicos.
3. Cada tela é capturada em resolução nativa.
4. Um overlay transparente é posicionado exatamente sobre cada monitor.
5. O usuário seleciona uma área.
6. A seleção lógica é convertida para os pixels físicos da captura original.
7. O recorte é aberto no editor.
