# Afina

Equalizador de bandeja para Windows, sobre o [Equalizer APO](https://sourceforge.net/projects/equalizerapo/).

## Instalar
1. Instale o Equalizer APO (64 bits), marque as saídas (e o microfone, se quiser) e reinicie.
2. `python -m pip install -r requirements.txt`
3. Abra `afina.pyw`.

Não use o Peace ao mesmo tempo: os dois efeitos se somam.

## Uso
- Cada aparelho de saída lembra modo, intensidade, equilíbrio, mono e som de caixa. Um aparelho novo começa em Neutro.
- Aba Saída: equilíbrio entre os lados, mono e som de caixa no fone.
- Surround virtual: instale o HeSuVi e ligue na aba Saída. O Afina controla o HeSuVi por aparelho; não use o On/Off dele.
- Aba Microfone: mutar (Ctrl+Alt+Shift+M), modos Reunião, Jogo e Gravação, e gravar 5 segundos para se ouvir.
- Aba Ajustes: iniciar com o Windows, trocar atalhos, exportar e importar modos, restaurar o padrão.
- O X esconde a janela. Para sair: ícone na bandeja, Sair.
- Alt+Q abre a janela; Alt+Q de novo esconde.
- O mixer (Alt+V) do PrintAltS tem uma linha que abre o Afina, e o Afina tem um botão que abre o mixer.
- Ctrl+Alt+Shift+E liga/desliga; Ctrl+Alt+Shift+N passa para o próximo perfil.
- Escolher um modo à mão ou mexer num controle desliga o "Por programa".
- Ajustes vão para "Personalizado"; os modos salvos não mudam. O botão "Salvar como modo" aparece só nesse caso. Modos que você criou têm uma lixeira na lista.
- "Intensidade" enfraquece ou reforça o modo ativo (0 a 150%) sem alterá-lo. Acima de 100% o volume cai um pouco, para não distorcer.
- "Segure: som original" tira o efeito enquanto o botão está apertado.
- Um aviso no canto da tela mostra o modo quando a troca é automática ou por atalho.
- Na troca automática por programa, escolha um programa aberto na lista.
- Correção do fone: baixe o `ParametricEQ.txt` do seu modelo no projeto AutoEq e importe.

## Limites
- Não há Dolby Atmos.
- O modo noite só muda o timbre; não comprime o volume.

## Testes
`python -m unittest discover -s tests`

## Próximas etapas
Nivelar o volume e destacar diálogos (complementos VST).
