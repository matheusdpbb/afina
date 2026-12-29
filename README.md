# Afina

Equalizador de bandeja para Windows 11. O Afina é a interface; quem processa o som é o
[Equalizer APO](https://sourceforge.net/projects/equalizerapo/), gratuito.

| Equalizador | Mixer |
|---|---|
| ![Equalizador](docs/equalizador.png) | ![Mixer](docs/mixer.png) |

## O que faz

**Mixer**
- Mesa de canais para saídas, programas e microfones: volume, medidor e mudo de cada um.
  Clique num canal para ver os ajustes; duplo clique numa saída a torna a padrão.
- Trocar a saída padrão, ou mandar só um programa para outra saída.
- Modo e correção de fone próprios para cada saída.

**Som**
- Modos prontos (Neutro, Música, Filme, Jogo, Voz), 10 bandas, graves, voz, agudos e modo noite.
- Intensidade de 0 a 150%, para enfraquecer ou reforçar o modo sem alterá-lo.
- Volume extra de até +12 dB (pode distorcer sons altos).
- Gráfico da curva que está sendo aplicada.
- Surround virtual para fone, com o HeSuVi (opcional): salas como "Estilo Atmos", força, diálogo,
  ambiente e um teste para escolher a sala de ouvido.
- Cenas de um clique: Filme, Jogo e Música.
- Som ao vivo desenhado atrás da curva.
- Equilíbrio entre os lados, mono e som de caixa no fone.
- **Correção por modelo de fone:** escolha o seu numa lista com mais de 6.000 modelos do projeto
  AutoEq, sem baixar nada. Há também filtros paramétricos.
- Avisa quando houver versão nova.

**No dia a dia**
- Cada aparelho de saída lembra o próprio som. Um aparelho novo começa em Neutro.
- Em **Ferramentas**, **Troca por programa**: escolha o modo e o surround de cada programa. Mudar o som à mão vale até
  você trocar de programa.
- Aviso quando o fone Bluetooth cai para a qualidade de chamada, e após 1 hora em volume alto.
- Aviso no canto da tela quando algo muda por atalho ou automaticamente.
- Fica na bandeja; fechar a janela não encerra.

**Conferir o resultado**
- **Montar meu som:** você só escolhe entre A e B, seis vezes, e o Afina cria o modo.
- Segurar um botão para ouvir o som original (o surround também é desligado enquanto segura).
- Comparar dois modos às cegas, no mesmo volume.
- Teste de audição que monta um modo para o seu ouvido (não é exame médico).

**Microfone**
- Modos de voz: Reunião, Jogo e Gravação.
- Mutar por atalho.
- Gravar 5 segundos e ouvir.
- Aperte para falar: o microfone só abre enquanto a tecla está apertada.
- Selo "No ar" no alto da tela quando algum programa está usando o microfone.

**Foco e sono**
- Sons de chuva, ondas, ruído marrom e ruído rosa, gerados no próprio computador.
- Modo dormir: o volume desce aos poucos, o som para e fica mudo.

## Instalar

Não precisa de Git nem de Python.

1. Instale o [Equalizer APO](https://sourceforge.net/projects/equalizerapo/) (64 bits). Na tela
   de aparelhos, marque as saídas e o microfone que quiser usar, e reinicie o computador.
2. Na página de [versões](https://github.com/matheusdpbb/afina/releases/latest), baixe o arquivo
   `AfinaSetup-....exe` e abra. Não pede senha de administrador.
3. O instalador não é assinado, então o Windows pode mostrar "O Windows protegeu o computador".
   Clique em **Mais informações** e em **Executar assim mesmo**.
4. Opcional, para o surround: instale o [HeSuVi](https://sourceforge.net/projects/hesuvi/) e
   aceite descompactar na pasta de configuração do Equalizer APO.

Não use o Peace ao mesmo tempo: os dois efeitos se somam.

### Rodar pelo código

Com o Python 3.12 ou mais novo, na pasta do projeto:

```
python -m pip install -r requirements.txt
pythonw afina.pyw
```

Para gerar o instalador (precisa do PyInstaller e do Inno Setup 6):

```
python -m pip install pyinstaller
powershell -File installer\build.ps1
```

## Atalhos

| Atalho | Ação |
|---|---|
| Alt+Q | Abrir e esconder a janela |
| Alt+W | Ir direto ao mixer (e esconder) |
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

- A saída por programa usa uma interface do Windows sem documentação, que uma atualização do
  sistema pode mudar.
- O surround vale só para a saída padrão.
- O surround é virtual, a partir do que o programa entrega. Fones comuns se apresentam como
  estéreo, então o jogo não envia 7.1 canais.
- O aperte para falar pode não perceber a tecla quando o programa em foco roda como
  administrador. Se o Afina for encerrado à força, o microfone continua mudo.
- O selo "No ar" usa o registro de privacidade do Windows; um programa que fica sempre ouvindo
  deixa o selo sempre aceso.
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
| `afina/mixer.py`, `channel.py`, `audio.py`, `routing.py` | Mixer e saída por programa |
| `afina/headphones.py`, `tools/build_headphones.py` | Correção dos fones |

## Licença

[MIT](LICENSE). Os dados de correção dos fones vêm do
[AutoEq](https://github.com/jaakkopasanen/AutoEq), de Jaakko Pasanen, também sob licença MIT
([texto](afina/data/LICENSE-AutoEq.txt)), e reúnem medições de várias fontes, indicadas em cada
modelo da lista.

## Próximas etapas

Nivelar o volume e destacar diálogos, com complementos de áudio (VST).
