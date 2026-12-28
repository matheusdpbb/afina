# Afina

Equalizador de bandeja para Windows 11. O Afina é a interface; quem processa o som é o
[Equalizer APO](https://sourceforge.net/projects/equalizerapo/), gratuito.

![Tela principal do Afina](docs/equalizador.png)

## O que faz

**Som**
- Modos prontos (Neutro, Música, Filme, Jogo, Voz), 10 bandas, graves, voz, agudos e modo noite.
- Intensidade de 0 a 150%, para enfraquecer ou reforçar o modo sem alterá-lo.
- Volume extra de até +12 dB (pode distorcer sons altos).
- Gráfico da curva que está sendo aplicada.
- Surround virtual para fone, com o HeSuVi (opcional): salas como "Estilo Atmos", força, diálogo,
  ambiente e um teste para escolher a sala de ouvido.
- Cenas de um clique: Filme, Jogo e Música.
- Equilíbrio entre os lados, mono e som de caixa no fone.
- Correção por modelo de fone (arquivos do projeto AutoEq) e filtros paramétricos.

**No dia a dia**
- Cada aparelho de saída lembra o próprio som. Um aparelho novo começa em Neutro.
- Modo e surround por programa: por exemplo, ligado no jogo e desligado no tocador de música.
- Aviso quando o fone Bluetooth cai para a qualidade de chamada, e após 1 hora em volume alto.
- Aviso no canto da tela quando algo muda por atalho ou automaticamente.
- Fica na bandeja; fechar a janela não encerra.

**Conferir o resultado**
- Segurar um botão para ouvir o som original (o surround também é desligado enquanto segura).
- Comparar dois modos às cegas, no mesmo volume.
- Teste de audição que monta um modo para o seu ouvido (não é exame médico).

**Microfone**
- Modos de voz: Reunião, Jogo e Gravação.
- Mutar por atalho.
- Gravar 5 segundos e ouvir.

## Instalar

1. Instale o Equalizer APO (64 bits). Na tela de aparelhos, marque as saídas e o microfone que
   quiser usar, e reinicie o computador.
2. Instale o [Python](https://www.python.org/downloads/) 3.12 ou mais novo.
3. Na pasta do projeto:
   ```
   python -m pip install -r requirements.txt
   pythonw afina.pyw
   ```
4. Opcional, para o surround: instale o [HeSuVi](https://sourceforge.net/projects/hesuvi/) e
   aceite descompactar na pasta de configuração do Equalizer APO.

Não use o Peace ao mesmo tempo: os dois efeitos se somam.

Para gerar um instalador que dispensa o Python (precisa do PyInstaller e do Inno Setup 6):

```
python -m pip install pyinstaller
powershell -File installer\build.ps1
```

## Atalhos

| Atalho | Ação |
|---|---|
| Alt+Q | Abrir e esconder a janela |
| Ctrl+Alt+Shift+E | Ligar e desligar |
| Ctrl+Alt+Shift+N | Próximo modo |
| Ctrl+Alt+Shift+S | Ligar e desligar o surround |
| Ctrl+Alt+Shift+M | Mutar o microfone |

Todos podem ser trocados na aba **Ajustes**, onde também ficam "Iniciar com o Windows",
exportar e importar modos e restaurar o padrão. Para sair: ícone na bandeja, **Sair**.

## Como funciona

- Ajustar um modo não grava nele: a mudança vai para **Personalizado**, e o botão
  **Salvar como modo** aparece. Modos criados por você têm uma lixeira na lista.
- O Afina assume o `config.txt` do Equalizer APO. O conteúdo anterior fica comentado e uma
  cópia é guardada em `config.txt.antes-do-afina`.
- O volume é reduzido automaticamente quando há reforço, para não distorcer.
- O surround é controlado pelo Afina, por aparelho; não use o On/Off do HeSuVi. O Afina roda uma
  cópia dele na etapa *pre-mix*, porque em fones Bluetooth a etapa original pode não agir.
- As configurações ficam em `%APPDATA%\Afina`.

Para desfazer: saia do Afina e copie `config.txt.antes-do-afina` por cima de `config.txt`.

## Limites

- **Não é Dolby Atmos nem DTS.** As salas "Estilo ..." são gravações, distribuídas com o HeSuVi,
  de como esses produtos fazem as caixas virtuais soarem. Não há som por objeto nem altura, e com
  áudio estéreo o efeito é simulado.
- O modo noite muda o timbre, mas não nivela o volume.
- Alguns aparelhos têm aprimoramentos do próprio Windows que alteram o resultado. Desligue-os
  nas propriedades do aparelho.

## Desenvolvimento

```
python -m unittest discover -s tests
```

| Arquivo | Responsabilidade |
|---|---|
| `afina/profiles.py` | Modos, memória por aparelho e gravação em disco |
| `afina/apo.py` | Geração da configuração do Equalizer APO |
| `afina/dsp.py` | Matemática dos filtros |
| `afina/app.py`, `actions.py` | Comportamento da janela e da bandeja |
| `afina/pages.py`, `view.py` | Interface |

## Próximas etapas

Nivelar o volume e destacar diálogos, com complementos de áudio (VST).
