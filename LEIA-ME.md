# CBR Motores — Gestor de Estoque e Ordens de Serviço

Aplicativo para o computador (Windows) feito para loja de bombas d'água e oficina de rebobinamento de motores.

## O que o programa faz

- **Início**: resumo da loja (OS em andamento, prontas para entregar, peças com estoque baixo) e atalhos rápidos.
- **Produtos**: cadastro de bombas, furadeiras, ventiladores, máquinas de lavar etc., com:
  - **Componentes** (induzido, rolamentos, selo mecânico, capacitor...). O mesmo componente pode ser usado em
    vários produtos: por exemplo, o mesmo induzido em dois modelos de bomba.
  - **Fotos** do produto.
  - **Ficha explodida / manual de peças** (imagem ou PDF), que abre em tamanho grande com zoom.
- **Componentes / peças**: estoque de cada peça, com especificação, preço, alerta de estoque mínimo, entrada e saída
  e a lista de produtos que usam cada peça.
- **Clientes**: cadastro de clientes recorrentes, com o histórico de OS de cada um.
- **Ordens de serviço**: quadro kanban com uma coluna por status (Orçamento, Aguardando aprovação, Aprovada,
  Em execução, Aguardando peça, Concluída, Entregue, Cancelada). Arraste o cartão para outra coluna para mudar o
  status; dois cliques abrem a OS; botão direito mostra mais opções. Na OS você lança peças do estoque e serviços,
  define validade, garantia e condições comerciais e **gera o PDF do orçamento** no modelo da CBR Motores. Ao
  concluir a OS, o programa pergunta se deve dar baixa das peças no estoque. OS entregues ou canceladas há mais de
  3 meses saem do quadro (marque **Mostrar arquivadas** para vê-las).
- **Ordens de venda**: venda de produtos e peças sem equipamento para consertar, com cliente opcional, forma de
  pagamento e desconto. Ao concluir, o programa pergunta se deve dar baixa dos itens no estoque.
- **Estatísticas**: por mês ou por ano, com filtro por cliente: OS criadas, concluídas e canceladas, uso de cada
  peça, vendas e ganhos (valor bruto, custo e líquido).
- **Configurações**: nome, telefone, endereço e logotipo da loja (aparecem no PDF), validade e garantia padrão
  e backup.

## Como usar

### Opção 1: executável pronto (mais fácil)

Abra `dist\GestorDeEstoque\GestorDeEstoque.exe`. Para facilitar, clique com o botão direito no arquivo,
escolha **Enviar para > Área de trabalho (criar atalho)**.

Ao abrir, o programa procura a versão mais nova na internet e se atualiza sozinho. Sem internet, ele abre a versão
que já está instalada.

### Opção 2: rodar pelo Python

1. Instale o Python 3.11 ou mais novo (https://www.python.org/downloads/), marcando **Add Python to PATH**.
2. Dê dois cliques em `instalar.bat` (só na primeira vez).
3. Dê dois cliques em `executar.bat` para abrir o programa.

## Onde ficam os dados

Tudo fica em `Documentos\GestorDeEstoque_Dados`:

- `estoque.db`: banco de dados (produtos, peças, clientes, OS e vendas)
- `fotos\` e `fichas_explodidas\`: cópias das imagens e PDFs anexados
- `orcamentos\`: PDFs gerados

Faça backup em **Configurações > Fazer backup (.zip)**, ou copie essa pasta para um pendrive ou para a nuvem.

## Logo da empresa

O programa procura o logo nesta ordem: a imagem escolhida em **Configurações > Logotipo**; o arquivo
`logo_cbr.png` colocado na pasta do programa; e, se nenhum existir, um logo CBR padrão. O logo aparece na barra
lateral e no PDF do orçamento.

## Dicas rápidas

- Primeiro preencha **Configurações** com os dados da loja, para o PDF sair completo.
- Cadastre as peças em **Componentes** e depois ligue as peças aos produtos na aba *Componentes* do produto.
- Na OS, escolha o **produto do catálogo** para abrir a ficha explodida direto da ordem de serviço.
- Clique com o botão direito numa OS da lista para trocar o status rapidamente.
