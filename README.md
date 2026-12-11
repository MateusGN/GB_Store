# Gestor de Estoque e Ordens de Serviço — CBR Motores

Aplicativo de computador (Windows) para lojas de bombas d'água e oficinas de rebobinamento de motores. Reúne o estoque de produtos e peças, o cadastro de clientes, as ordens de serviço e de venda, a geração de orçamentos em PDF, o envio do orçamento por e-mail ou WhatsApp, a emissão de nota fiscal de serviço (NFS-e Nacional) e estatísticas mensais e anuais da loja.

Funciona sem internet: os dados ficam em um banco SQLite no próprio computador. A internet só é usada para enviar e-mails, emitir notas fiscais e, no executável, para se atualizar sozinho ao abrir.

![Tela inicial com o resumo da loja](docs/img/inicio.png)

> Os clientes, produtos, preços e dados de contato mostrados nas imagens são fictícios, gerados pelo `popular_teste.py`.

## Índice

- [Funcionalidades](#funcionalidades)
- [Como instalar e abrir](#como-instalar-e-abrir)
- [Primeiros passos](#primeiros-passos)
- [Testar com dados fictícios](#testar-com-dados-fictícios)
- [Gerar o executável](#gerar-o-executável)
- [Atualização automática](#atualização-automática)
- [Onde ficam os dados](#onde-ficam-os-dados)
- [Backup e restauração](#backup-e-restauração)
- [Logo da empresa](#logo-da-empresa)
- [Tecnologias](#tecnologias)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Solução de problemas](#solução-de-problemas)

## Funcionalidades

### Ordens de serviço

As ordens ficam em um quadro com uma coluna para cada status. Para mudar o status, arraste o cartão para outra coluna. Dois cliques abrem a OS, e o botão direito mostra mais opções.

![Quadro de ordens de serviço](docs/img/ordens-de-servico.png)

Os status são: Orçamento, Aguardando aprovação, Aprovada, Em execução, Aguardando peça, Concluída, Entregue e Cancelada.

Em cada OS você pode:

- escolher um cliente cadastrado ou cadastrar um novo na hora;
- vincular um produto do catálogo e abrir a ficha explodida dele;
- registrar o defeito relatado, o serviço a executar e a previsão de entrega;
- lançar peças do estoque, com o preço de venda preenchido automaticamente, e serviços avulsos;
- definir mão de obra, desconto, validade, garantia e condições comerciais;
- consultar o histórico de mudanças de status.

Ao selecionar um cartão, os botões de baixo abrem a OS, geram o PDF do orçamento, enviam o orçamento por **E-mail** ou **WhatsApp** e emitem a **Nota fiscal**.

Previsões de entrega vencidas aparecem em vermelho no cartão. Ao concluir ou entregar uma OS, o programa pergunta se deve dar baixa das peças no estoque. Cada peça lançada guarda o preço de custo do dia, usado no cálculo do lucro nas estatísticas.

OS **entregues ou canceladas há mais de 3 meses** são arquivadas: saem do quadro, mas continuam nas estatísticas. Marque **Mostrar arquivadas** para vê-las. A busca por número, cliente ou equipamento também procura nas arquivadas.

![Peças, valores e condições de uma OS](docs/img/os-pecas-e-valores.png)

### Envio do orçamento por e-mail e WhatsApp

Na OS, os botões **E-mail** e **WhatsApp** geram o PDF do orçamento na hora e já trazem a mensagem pronta, com o nome do cliente, o equipamento, os itens, o total e a validade. Dá para mudar o texto antes de enviar.

<p align="center">
  <img src="docs/img/envio-email.png" alt="Envio do orçamento por e-mail" width="420">
  <img src="docs/img/envio-whatsapp.png" alt="Envio do orçamento pelo WhatsApp" width="394">
</p>

- **E-mail**: o PDF vai anexado, enviado pela conta configurada em **Configurações > Configurar e-mail e mensagens**. Com Gmail, use uma [senha de app](https://myaccount.google.com/apppasswords) (a senha normal não funciona). Contas pessoais do Outlook.com/Hotmail não aceitam mais esse tipo de envio. A senha fica guardada protegida pelo Windows, só neste computador.
- **WhatsApp**: abre a conversa com o número do cadastro do cliente (no aplicativo do WhatsApp ou no WhatsApp Web), com a mensagem escrita. O PDF é copiado para a área de transferência: na conversa, aperte **Ctrl+V** para anexar.

Os textos padrão das mensagens também ficam em **Configurações**.

### Nota fiscal de serviço (NFS-e)

O botão **Nota fiscal** da OS emite a NFS-e pelo padrão nacional (Sistema Nacional NFS-e, Sefin Nacional), sem precisar entrar no site do governo. Os dados do cliente, a descrição do serviço e o valor já vêm preenchidos pela OS e podem ser ajustados antes de emitir.

<p align="center">
  <img src="docs/img/nfse-emitir.png" alt="Emissão da NFS-e a partir da OS" width="520">
</p>

- **Configuração** (uma vez só, em **Configurações > Configurar nota fiscal**): o certificado digital A1 da empresa, que pode ser um arquivo `.pfx` ou o certificado já instalado no Windows, e os dados fiscais passados pelo contador (CNPJ, município, código de tributação, regime do Simples Nacional, alíquotas). Há botões para verificar o certificado e testar a conexão com o governo.
- **Homologação e produção**: comece em homologação, que gera notas de teste sem valor fiscal. A faixa no topo da janela mostra em qual ambiente a nota será emitida.
- **Depois de emitida**: o programa guarda o XML oficial e gera o PDF da nota (DANFSe). A nota pode ser aberta de novo pela OS, enviada por e-mail ou WhatsApp e cancelada.
- O certificado e a senha nunca saem do computador.

### Ordens de venda

Para vender bombas, motores e peças sem equipamento para consertar. Cada venda tem cliente (opcional, para venda de balcão), data, forma de pagamento, itens e desconto.

![Lista de ordens de venda](docs/img/ordens-de-venda.png)

Os itens podem ser produtos do catálogo, peças do estoque ou itens avulsos. O preço de venda é preenchido automaticamente e pode ser alterado com dois cliques na célula.

![Ordem de venda](docs/img/venda.png)

Os status são Orçamento, Concluída e Cancelada. Ao concluir uma venda, o programa pergunta se deve dar baixa dos itens no estoque. Se ela for cancelada ou excluída depois, pergunta se deve devolver os itens.

### Estatísticas

Números da loja por mês ou por ano, com filtro por cliente:

- **Ordens de serviço**: quantas foram criadas, concluídas e canceladas no período.
- **Ganhos em reais**: valor bruto (faturamento), custo das peças e produtos e valor líquido, separando OS e vendas.
- **Uso de peças**: quanto de cada peça foi usado em OS e vendido. Clicando numa peça aparece o uso mês a mês no ano.
- **Vendas**: número de vendas, produtos e peças vendidos e os itens mais vendidos.
- **Mês a mês**: tabela com os 12 meses do ano e o total.

![Estatísticas](docs/img/estatisticas.png)

Contam as OS concluídas (pela data de conclusão) e as vendas concluídas (pela data da venda). O custo usa o preço de custo das peças e produtos; mão de obra e itens avulsos entram sem custo. Despesas fixas, impostos e taxas não estão incluídos.

### Orçamento em PDF

O orçamento sai pronto para enviar ao cliente, com logo, dados da loja, itens, total, condições comerciais e campos de assinatura.

<p align="center">
  <img src="docs/img/orcamento-pdf.png" alt="Exemplo de orçamento em PDF" width="520">
</p>

### Produtos

Cadastro de bombas, furadeiras, ventiladores, máquinas de lavar e outros equipamentos, com busca, filtro por categoria, preço de custo e de venda, estoque e fotos.

![Estoque de produtos](docs/img/produtos.png)

Cada produto tem a lista de peças que o compõem. A mesma peça pode ser usada em vários produtos, como um induzido que serve em dois modelos de bomba.

![Componentes de um produto](docs/img/produto-componentes.png)

A ficha explodida (manual de peças) pode ser uma imagem ou um PDF. As imagens abrem no próprio programa, com zoom.

![Ficha explodida aberta no visualizador](docs/img/ficha-explodida.png)

### Componentes e peças

Controle de estoque de cada peça, com especificação, custo, preço de venda, localização, entrada e saída. Peças no estoque mínimo ou abaixo dele ficam em vermelho e aparecem na tela inicial. O painel ao lado mostra quais produtos usam a peça selecionada.

![Componentes e peças](docs/img/componentes.png)

### Clientes

Cadastro de clientes recorrentes, com contatos, endereço e histórico de ordens de serviço. Dá para abrir uma nova OS direto do cliente selecionado.

![Clientes](docs/img/clientes.png)

### Configurações

Dados da loja e logotipo que saem no PDF, validade, garantia e condições comerciais padrão, a conta de e-mail e os textos das mensagens, a configuração da nota fiscal e o backup.

![Configurações](docs/img/configuracoes.png)

## Como instalar e abrir

Você precisa do Windows e do [Python](https://www.python.org/downloads/) 3.11 ou mais novo. Ao instalar o Python, marque **Add Python to PATH**.

1. Baixe o projeto em **Code > Download ZIP** e extraia, ou use o Git:

   ```powershell
   git clone https://github.com/MateusGN/GB_Store.git
   ```

2. Na pasta do projeto, dê dois cliques em `instalar.bat`. Ele cria o ambiente e baixa as dependências. Só é preciso fazer isso uma vez, com internet.
3. Dê dois cliques em `executar.bat` para abrir o programa.

Se preferir o terminal, rode estes comandos na pasta do projeto:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe main.py
```

Para usar em um computador sem Python, [gere o executável](#gerar-o-executável).

## Primeiros passos

1. Em **Configurações**, confira os dados da loja e o logotipo, porque eles saem no PDF.
2. Em **Componentes / peças**, cadastre as peças com o estoque atual e o estoque mínimo.
3. Em **Produtos**, cadastre os equipamentos, ligue as peças e anexe fotos e fichas explodidas.
4. Em **Ordens de serviço**, crie uma OS, lance as peças e os serviços e clique em **Salvar e gerar PDF**. Para mandar o orçamento ao cliente, use os botões **E-mail** ou **WhatsApp**.
5. Em **Ordens de venda**, registre as vendas de produtos e peças. Preencha o preço de custo dos produtos para que o lucro apareça certo nas **Estatísticas**.
6. Para enviar e-mails e emitir notas fiscais, configure a conta de e-mail e a nota fiscal em **Configurações**.

## Testar com dados fictícios

Dê dois cliques em `testar_com_dados_ficticios.bat`. Ele cria a pasta `Documents\GestorDeEstoque_Teste`, copia para ela o banco real (com fotos e fichas), acrescenta dados fictícios e abre o programa usando essa pasta. **O banco real da loja não é alterado.**

Os dados fictícios incluem 15 clientes (pessoas físicas e empresas), produtos e peças com a lista de componentes de cada produto, e um ano de movimento com 2 a 5 ordens de serviço ou vendas por dia.

Cada execução recria a pasta de teste do zero. Opções do `popular_teste.py` (também aceitas pelo `.bat`):

| Opção | Efeito |
| --- | --- |
| `--vazio` | Não copia o banco real; usa só os dados fictícios |
| `--dias 120` | Quantos dias para trás gerar (padrão 365) |

## Gerar o executável

1. Rode o `instalar.bat`, se ainda não rodou.
2. Dê dois cliques em `gerar_exe.bat` e aguarde alguns minutos.
3. O programa fica em `dist\GestorDeEstoque\GestorDeEstoque.exe`.

Para instalar em outro computador, copie a pasta `dist\GestorDeEstoque` inteira. O `.exe` depende dos arquivos que estão ao lado dele. O computador de destino não precisa ter Python.

A pasta `dist` não faz parte do repositório.

## Atualização automática

Quem usa o programa só precisa abrir o `GestorDeEstoque.exe`. A cada abertura, ele procura a versão mais nova na branch `main` deste repositório, instala e abre o programa. O computador não precisa ter Git nem Python.

| Situação | O que acontece |
| --- | --- |
| Há uma versão nova | Ela é baixada e aberta na hora |
| Sem internet ou GitHub fora do ar | Abre a versão que já está instalada |
| Internet lenta | O botão **Abrir sem atualizar** abre o programa direto |
| A versão nova não consegue iniciar | Volta sozinho para a última versão que funcionou |

A atualização troca só o código do programa, que fica em `%LOCALAPPDATA%\GestorDeEstoque`. Os [dados da loja](#onde-ficam-os-dados) ficam em outra pasta.

Para quem desenvolve:

- Todo commit enviado para a `main` chega ao computador da loja na próxima abertura. Teste antes e use outra branch para mudanças em andamento.
- O repositório precisa continuar público, porque o executável baixa o código sem login.
- Gere o executável de novo e copie a pasta outra vez apenas se mudar o `iniciar.py`, o `GestorDeEstoque.spec` ou as bibliotecas usadas. Uma biblioteca nova também precisa entrar na lista do `GestorDeEstoque.spec`.
- A nota fiscal usa as bibliotecas `cryptography` e `lxml`. Um executável gerado antes delas abre normalmente, mas só consegue emitir notas depois de gerado de novo.
- A atualização automática vale para o `.exe`. Quem abre pelo `executar.bat` atualiza com `git pull`.

## Onde ficam os dados

Os dados ficam fora da pasta do programa, em `Documents\GestorDeEstoque_Dados`, dentro da sua pasta de usuário:

| Item | Conteúdo |
| --- | --- |
| `estoque.db` | Banco com produtos, peças, clientes, ordens de serviço e de venda, notas fiscais e configurações |
| `fotos\` | Fotos dos produtos |
| `fichas_explodidas\` | Fichas explodidas e manuais |
| `orcamentos\` | PDFs gerados |
| `notas_fiscais\` | XML e PDF das notas fiscais emitidas |
| `logo\` | Logotipo escolhido em Configurações |
| `erros.log` | Detalhes de erros inesperados, quando houver |

Para usar outra pasta, defina a variável de ambiente `GESTOR_DADOS` antes de abrir o programa. Isso também serve para testar sem mexer nos dados reais:

```powershell
$env:GESTOR_DADOS = "C:\Temp\gestor_teste"; .venv\Scripts\python.exe main.py
```

> Não envie essa pasta para o repositório, porque ela contém dados de clientes.

## Backup e restauração

Para fazer o backup, use **Configurações > Fazer backup (.zip)** e guarde o arquivo em um pendrive ou na nuvem.

Para restaurar, feche o programa, guarde uma cópia da pasta `GestorDeEstoque_Dados` atual e extraia o conteúdo do `.zip` no lugar dela. O arquivo `estoque.db` deve ficar direto dentro de `GestorDeEstoque_Dados`, sem uma subpasta no meio.

## Logo da empresa

O programa procura o logo nesta ordem:

1. a imagem escolhida em **Configurações > Logotipo**;
2. o arquivo `logo_cbr.png` (ou `.jpg`) na pasta do programa;
3. o logo padrão que vem com o programa.

## Tecnologias

| Tecnologia | Uso |
| --- | --- |
| [Python](https://www.python.org/) | Linguagem do aplicativo |
| [PySide6 (Qt)](https://doc.qt.io/qtforpython-6/) | Interface |
| [SQLite](https://www.sqlite.org/) | Banco de dados local |
| [ReportLab](https://docs.reportlab.com/) | Geração do orçamento em PDF |
| [Pillow](https://pillow.readthedocs.io/) | Suporte a imagens no PDF |
| [cryptography](https://cryptography.io/) | Certificado digital A1 da nota fiscal |
| [lxml](https://lxml.de/) | XML assinado da nota fiscal |
| [Ruff](https://docs.astral.sh/ruff/) | Formatação e verificação do código (configurado no `pyproject.toml`) |
| [PyInstaller](https://pyinstaller.org/) | Geração do executável |

## Estrutura do projeto

```text
GB_Store/
├── main.py                     Ponto de entrada
├── iniciar.py                  Abertura do executável e atualização automática
├── GestorDeEstoque.spec        Configuração do executável
├── requirements.txt            Dependências
├── pyproject.toml              Configuração do Ruff (formatação do código)
├── instalar.bat                Cria o ambiente e instala as dependências
├── executar.bat                Abre o programa
├── gerar_exe.bat               Gera o executável
├── popular_teste.py            Gera dados fictícios numa pasta de teste
├── testar_com_dados_ficticios.bat  Gera os dados fictícios e abre o programa com eles
├── LEIA-ME.md                  Guia rápido de uso
├── assets/                     Ícones e logo padrão
├── docs/img/                   Imagens deste README
└── gestor/
    ├── db.py                   Banco de dados, status, estatísticas e configurações padrão
    ├── paths.py                Pastas do programa e dos dados
    ├── pdf_orcamento.py        Orçamento em PDF
    ├── envio.py                Envio por e-mail (SMTP) e link do WhatsApp
    ├── nfse.py                 NFS-e Nacional: monta, assina e envia a nota
    ├── pdf_nfse.py             PDF da nota fiscal (DANFSe)
    ├── cert_windows.py         Certificado digital instalado no Windows
    └── ui/
        ├── janela.py           Janela principal e menu lateral
        ├── pagina_inicio.py    Resumo da loja
        ├── pagina_os.py        Quadro e edição das ordens de serviço
        ├── pagina_vendas.py    Lista e edição das ordens de venda
        ├── pagina_estatisticas.py  Estatísticas mensais e anuais
        ├── pagina_produtos.py  Produtos, fotos e fichas explodidas
        ├── pagina_componentes.py  Peças e movimentação de estoque
        ├── pagina_clientes.py  Clientes e histórico
        ├── pagina_config.py    Dados da loja, logo, e-mail, nota fiscal e backup
        ├── envio_orcamento.py  Janelas de envio por e-mail e WhatsApp
        ├── nfse_ui.py          Janelas de configuração, emissão e cancelamento da NFS-e
        ├── theme.py            Cores e estilo
        ├── icones.py           Ícones
        └── widgets.py          Componentes visuais reutilizados
```

## Solução de problemas

| Problema | O que fazer |
| --- | --- |
| "Python nao encontrado" | Instale o Python de novo, marcando **Add Python to PATH**, e rode o `instalar.bat` outra vez |
| "Execute primeiro o instalar.bat" | Rode o `instalar.bat` antes do `executar.bat` ou do `gerar_exe.bat` |
| O PDF não salva | Feche o arquivo, se ele estiver aberto em outro programa, e gere de novo |
| O `.exe` não abre em outro computador | Confira se a pasta `dist\GestorDeEstoque` foi copiada inteira |
| O `.exe` não atualiza | Confira a internet e veja o motivo em `%LOCALAPPDATA%\GestorDeEstoque\atualizacao.log` |
| O e-mail não sai (erro de login) | No Gmail, ative a verificação em duas etapas e use uma senha de app. Outlook.com/Hotmail pessoal não funciona |
| O WhatsApp não abre a conversa | Confira se o cliente tem WhatsApp cadastrado, com DDD |
| A nota fiscal foi recusada | A janela mostra o motivo enviado pelo governo. Confira os dados fiscais com o contador e teste em homologação |
| "Falta instalar o pacote cryptography" (ou lxml) | Rode o `instalar.bat` de novo ou gere o executável outra vez |
| Apareceu "Erro inesperado" | Veja os detalhes em `erros.log`, na pasta de dados |
