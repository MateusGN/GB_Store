"""Populador de dados fictícios para TESTE do Gestor de Estoque.

Por segurança ele NÃO mexe no banco da loja. Ele trabalha numa pasta de teste separada:
    Documentos\\GestorDeEstoque_Teste
Na primeira execução copia para lá o banco real (estoque.db), as fotos e as fichas explodidas, para que os produtos e
peças que você já cadastrou também sejam usados. Depois cria clientes, produtos, peças, ordens de serviço e
ordens de venda dos últimos meses (2 a 5 atendimentos por dia).

Uso:
    python popular_teste.py              -> recria a pasta de teste a partir do banco real e popula
    python popular_teste.py --vazio      -> começa de um banco de teste vazio (sem copiar o real)
    python popular_teste.py --dias 120   -> quantos dias para trás gerar (padrão 365)

Para abrir o programa usando a pasta de teste: testar_com_dados_ficticios.bat
"""

import argparse
import os
import random
import shutil
import sqlite3
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

PASTA_REAL = Path(os.environ.get("GESTOR_DADOS") or (Path.home() / "Documents" / "GestorDeEstoque_Dados"))
PASTA_TESTE = Path.home() / "Documents" / "GestorDeEstoque_Teste"

# --------------------------------------------------------------- catálogo
# Peças: código -> (nome, tipo, especificação, unidade, custo, venda, estoque inicial, mínimo)
PECAS = {
    "CAR-BP050": ("Carcaça bomba periférica 1/2 CV", "Carcaça", 'Ferro fundido, sucção 1"', "un", 85, 160, 3, 1),
    "IMP-050": ("Impulsor periférico latão", "Rotor / Impulsor (bomba)", "Ø 68 mm, eixo 12 mm", "un", 24, 48, 8, 2),
    "IMP-C100": ("Impulsor centrífugo noryl 1 CV", "Rotor / Impulsor (bomba)", "Ø 120 mm", "un", 38, 75, 6, 2),
    "SEL-12": ('Selo mecânico 1/2"', "Selo mecânico", "Eixo 12 mm, grafite/cerâmica", "un", 14, 32, 20, 5),
    "SEL-16": ('Selo mecânico 5/8"', "Selo mecânico", "Eixo 16 mm, grafite/cerâmica", "un", 18, 38, 15, 5),
    "ROL-6202": ("Rolamento 6202-2RS", "Rolamento", "15 x 35 x 11 mm, blindado", "un", 9, 18, 30, 6),
    "ROL-6201": ("Rolamento 6201-2RS", "Rolamento", "12 x 32 x 10 mm, blindado", "un", 8, 16, 25, 6),
    "ROL-6203": ("Rolamento 6203-2RS", "Rolamento", "17 x 40 x 12 mm, blindado", "un", 11, 22, 20, 6),
    "ROT-050": ("Rotor do motor 1/2 CV", "Rotor do motor", "Eixo 12 mm", "un", 95, 180, 3, 1),
    "ROT-100": ("Rotor do motor 1 CV", "Rotor do motor", "Eixo 16 mm", "un", 130, 240, 2, 1),
    "EST-050": ("Estator 1/2 CV bivolt", "Estator / Campo", "2 polos, 127/220 V", "un", 160, 310, 2, 1),
    "EST-100": ("Estator 1 CV bivolt", "Estator / Campo", "2 polos, 127/220 V", "un", 210, 390, 2, 1),
    "TAM-050": ("Tampa traseira 1/2 CV", "Carcaça", "Alumínio", "un", 22, 45, 5, 2),
    "TAM-100": ("Tampa traseira 1 CV", "Carcaça", "Alumínio", "un", 28, 55, 4, 2),
    "VEN-050": ("Ventoinha motor 1/2 CV", "Ventoinha", "Plástico, furo 12 mm", "un", 6, 15, 12, 3),
    "VEN-100": ("Ventoinha motor 1 CV", "Ventoinha", "Plástico, furo 16 mm", "un", 8, 18, 10, 3),
    "CAP-12": ("Capacitor 12 µF 400 V", "Capacitor", "Permanente", "un", 11, 25, 20, 4),
    "CAP-20": ("Capacitor 20 µF 400 V", "Capacitor", "Permanente", "un", 14, 30, 15, 4),
    "CAP-P150": ("Capacitor de partida 150 µF", "Capacitor", "Eletrolítico 110 V", "un", 18, 38, 10, 3),
    "ORI-SET": ("Jogo de o-rings bomba", "Vedação / O-ring", "Kit 6 peças NBR", "jogo", 5, 14, 25, 5),
    "FIO-21": ("Fio de cobre esmaltado 21 AWG", "Fio de cobre", "Classe H 200 °C", "kg", 68, 120, 15, 4),
    "FIO-23": ("Fio de cobre esmaltado 23 AWG", "Fio de cobre", "Classe H 200 °C", "kg", 70, 125, 12, 4),
    "ESC-05": ("Escova de carvão 5x8 mm", "Escova de carvão", "Par", "par", 5, 12, 20, 6),
    "ESC-06": ("Escova de carvão 6x10 mm", "Escova de carvão", "Par", "par", 6, 14, 16, 6),
    "IND-650": ("Induzido furadeira 650 W", "Induzido", "127 V", "un", 65, 135, 4, 1),
    "IND-ESM": ('Induzido esmerilhadeira 4.1/2"', "Induzido", "127 V", "un", 70, 145, 3, 1),
    "INT-FUR": ("Interruptor furadeira com reversão", "Interruptor / Chave", "6 A", "un", 15, 35, 8, 2),
    "ENG-ESM": ("Jogo de engrenagens esmerilhadeira", "Engrenagem", "Coroa + pinhão", "jogo", 22, 48, 5, 2),
    "CAB-PP": ("Cabo PP 2x1,5 mm com plugue", "Cabo / Plugue", "2 metros", "un", 9, 22, 15, 4),
    "PLA-VT": ("Placa controle ventilador de teto", "Placa eletrônica", "3 velocidades", "un", 28, 60, 5, 2),
    "CAP-VT": ("Capacitor ventilador 4 µF", "Capacitor", "250 V", "un", 5, 14, 15, 4),
    "BUC-VT": ("Bucha de bronze ventilador", "Rolamento", "Eixo 8 mm", "un", 4, 10, 20, 4),
    "VAL-CMP": ("Válvula de retenção compressor", "Outro", '1/4"', "un", 18, 40, 6, 2),
    "REP-LAV": ("Kit reparo câmbio máquina de lavar", "Engrenagem", "Universal", "jogo", 45, 95, 4, 1),
}

# Produtos: código -> (nome, categoria, marca, modelo, potência, tensão, custo, venda, estoque, [(peça, qtd, obs)])
# A lista de peças segue a ficha explodida: 1 carcaça, 2 impulsor, 3 selo, 4 rolamentos (2x), 5 rotor, 6 estator,
# 7 tampa traseira — mais capacitor, ventoinha e o-rings.
PRODUTOS = {
    "BP-050": (
        "Bomba periférica 1/2 CV",
        "Bomba d'água",
        "Marca A",
        "BP-50",
        "1/2 CV",
        "Bivolt",
        180,
        289.90,
        6,
        [
            ("CAR-BP050", 1, "Item 1 da ficha"),
            ("IMP-050", 1, "Item 2 da ficha"),
            ("SEL-12", 1, "Item 3 da ficha"),
            ("ROL-6202", 2, "Item 4 da ficha"),
            ("ROT-050", 1, "Item 5 da ficha"),
            ("EST-050", 1, "Item 6 da ficha"),
            ("TAM-050", 1, "Item 7 da ficha"),
            ("CAP-12", 1, ""),
            ("VEN-050", 1, ""),
            ("ORI-SET", 1, ""),
        ],
    ),
    "BC-100": (
        "Bomba centrífuga 1 CV",
        "Bomba d'água",
        "Marca B",
        "BC-100",
        "1 CV",
        "Bivolt",
        410,
        649.00,
        4,
        [
            ("IMP-C100", 1, "Item 2 da ficha"),
            ("SEL-16", 1, "Item 3 da ficha"),
            ("ROL-6203", 1, "Item 4 (lado bomba)"),
            ("ROL-6202", 1, "Item 4 (lado ventoinha)"),
            ("ROT-100", 1, "Item 5 da ficha"),
            ("EST-100", 1, "Item 6 da ficha"),
            ("TAM-100", 1, "Item 7 da ficha"),
            ("CAP-20", 1, ""),
            ("VEN-100", 1, ""),
            ("ORI-SET", 1, ""),
        ],
    ),
    "BC-050": (
        "Bomba centrífuga 1/2 CV",
        "Bomba d'água",
        "Marca B",
        "BC-50",
        "1/2 CV",
        "Bivolt",
        260,
        429.00,
        5,
        [
            ("IMP-C100", 1, "Item 2 da ficha"),
            ("SEL-12", 1, "Item 3 da ficha"),
            ("ROL-6202", 2, "Item 4 da ficha"),
            ("ROT-050", 1, "Item 5 da ficha"),
            ("EST-050", 1, "Item 6 da ficha"),
            ("TAM-050", 1, "Item 7 da ficha"),
            ("CAP-12", 1, ""),
            ("VEN-050", 1, ""),
        ],
    ),
    "BS-075": (
        "Bomba submersa 3/4 CV",
        "Bomba d'água",
        "Marca E",
        "SUB-75",
        "3/4 CV",
        "220 V",
        520,
        890.00,
        2,
        [("SEL-16", 1, ""), ("ROL-6201", 2, ""), ("CAP-20", 1, ""), ("CAB-PP", 1, ""), ("ORI-SET", 1, "")],
    ),
    "FU-650": (
        "Furadeira de impacto 650 W",
        "Furadeira",
        "Marca C",
        "FI-650",
        "650 W",
        "127 V",
        130,
        219.00,
        5,
        [("IND-650", 1, ""), ("ESC-05", 1, ""), ("INT-FUR", 1, ""), ("ROL-6201", 1, ""), ("CAB-PP", 1, "")],
    ),
    "ES-450": (
        'Esmerilhadeira angular 4.1/2"',
        "Esmerilhadeira",
        "Marca C",
        "EA-450",
        "720 W",
        "127 V",
        150,
        259.00,
        4,
        [("IND-ESM", 1, ""), ("ESC-06", 1, ""), ("ENG-ESM", 1, ""), ("ROL-6201", 1, ""), ("CAB-PP", 1, "")],
    ),
    "VT-030": (
        "Ventilador de teto 3 pás",
        "Ventilador",
        "Marca D",
        "VT-3",
        "130 W",
        "127 V",
        110,
        189.00,
        3,
        [("CAP-VT", 1, ""), ("PLA-VT", 1, ""), ("BUC-VT", 2, "")],
    ),
    "ME-100": (
        "Motor elétrico monofásico 1 CV",
        "Motor elétrico",
        "Marca F",
        "MM-1",
        "1 CV",
        "Bivolt",
        380,
        620.00,
        3,
        [
            ("ROT-100", 1, ""),
            ("EST-100", 1, ""),
            ("ROL-6203", 1, ""),
            ("ROL-6202", 1, ""),
            ("CAP-P150", 1, ""),
            ("VEN-100", 1, ""),
            ("TAM-100", 1, ""),
        ],
    ),
    "CP-025": (
        "Compressor de ar 25 L",
        "Compressor",
        "Marca G",
        "CA-25",
        "2 HP",
        "127 V",
        560,
        899.00,
        2,
        [("VAL-CMP", 1, ""), ("CAP-P150", 1, ""), ("CAB-PP", 1, "")],
    ),
    "ML-012": (
        "Máquina de lavar 12 kg (recondicionada)",
        "Máquina de lavar",
        "Marca H",
        "LV-12",
        "",
        "127 V",
        700,
        1150.00,
        1,
        [("REP-LAV", 1, ""), ("CAP-20", 1, "")],
    ),
}

# Serviços: (descrição, categoria do equipamento, mão de obra mín/max, peças prováveis [(código, qtd)])
SERVICOS_POR_CATEGORIA = {
    "Bomba d'água": [
        ("Troca de selo mecânico e rolamentos", (80, 140), [("SEL-12", 1), ("ROL-6202", 2), ("ORI-SET", 1)]),
        ("Rebobinamento do motor da bomba", (220, 380), [("FIO-21", 1.2), ("ROL-6202", 2), ("CAP-12", 1)]),
        ("Troca de capacitor", (40, 70), [("CAP-12", 1)]),
        ("Troca de impulsor e selo", (90, 150), [("IMP-050", 1), ("SEL-12", 1)]),
        ("Revisão geral com troca de rolamentos", (100, 160), [("ROL-6202", 2), ("VEN-050", 1), ("ORI-SET", 1)]),
    ],
    "Motor elétrico": [
        ("Rebobinamento completo do motor", (280, 450), [("FIO-23", 1.5), ("ROL-6203", 1), ("ROL-6202", 1)]),
        ("Troca de capacitor de partida", (50, 80), [("CAP-P150", 1)]),
        ("Troca de rolamentos e ventoinha", (90, 140), [("ROL-6203", 1), ("ROL-6202", 1), ("VEN-100", 1)]),
    ],
    "Furadeira": [
        ("Troca de escovas de carvão", (35, 60), [("ESC-05", 1)]),
        ("Troca de induzido", (70, 110), [("IND-650", 1), ("ESC-05", 1)]),
        ("Troca de interruptor", (40, 60), [("INT-FUR", 1)]),
    ],
    "Esmerilhadeira": [
        ("Troca de engrenagens", (60, 100), [("ENG-ESM", 1)]),
        ("Troca de induzido e escovas", (80, 120), [("IND-ESM", 1), ("ESC-06", 1)]),
    ],
    "Ventilador": [
        ("Troca de capacitor do ventilador", (35, 60), [("CAP-VT", 1)]),
        ("Troca de buchas e lubrificação", (50, 80), [("BUC-VT", 2)]),
        ("Troca da placa de controle", (60, 90), [("PLA-VT", 1)]),
    ],
    "Compressor": [("Troca da válvula de retenção", (70, 110), [("VAL-CMP", 1)])],
    "Máquina de lavar": [("Reparo do câmbio", (120, 200), [("REP-LAV", 1)])],
}

DEFEITOS = {
    "Bomba d'água": [
        "Vazando água pelo eixo",
        "Motor não liga",
        "Faz barulho alto ao funcionar",
        "Não puxa água",
        "Desarma o disjuntor",
        "Esquenta muito e desliga",
    ],
    "Motor elétrico": ["Não parte, só zumbe", "Cheiro de queimado", "Esquentando demais", "Barulho no rolamento"],
    "Furadeira": ["Soltando faísca", "Não liga", "Gira fraco", "Botão travado"],
    "Esmerilhadeira": ["Barulho na cabeça", "Não liga", "Faísca excessiva"],
    "Ventilador": ["Gira devagar", "Não liga", "Fazendo barulho", "Não troca a velocidade"],
    "Compressor": ["Não segura pressão", "Liga e desarma"],
    "Máquina de lavar": ["Não centrifuga", "Barulho ao bater roupa"],
}

CLIENTES = [
    # nome, documento, telefone, whatsapp, email, endereço, bairro, cidade, cep, ie
    (
        "Ana Paula Ferreira",
        "123.456.789-09",
        "(21) 2633-1020",
        "(21) 98812-3344",
        "ana.ferreira@exemplo.com",
        "Rua das Flores, 120",
        "Piabetá",
        "Magé",
        "25.931-000",
        "",
    ),
    (
        "Carlos Eduardo Souza",
        "987.654.321-00",
        "",
        "(21) 97701-5566",
        "",
        "Av. Santos Dumont, 455",
        "Vila Inhomirim",
        "Magé",
        "25.931-514",
        "",
    ),
    (
        "José Barbosa de Farias",
        "321.654.987-11",
        "(21) 2633-7788",
        "(21) 99654-1122",
        "",
        "Rua Projetada 3, 18",
        "Fragoso",
        "Magé",
        "25.932-100",
        "",
    ),
    (
        "José Luiz Barreto",
        "456.123.789-22",
        "",
        "(21) 98123-4455",
        "jlbarreto@exemplo.com",
        "Rua Sete, 77",
        "Santo Aleixo",
        "Magé",
        "25.935-000",
        "",
    ),
    (
        "Mariana Costa Lima",
        "741.852.963-33",
        "",
        "(21) 99876-1200",
        "mari.lima@exemplo.com",
        "Rua do Comércio, 300",
        "Centro",
        "Magé",
        "25.900-000",
        "",
    ),
    (
        "Roberto Almeida",
        "852.963.741-44",
        "(21) 2630-4455",
        "(21) 98555-0101",
        "",
        "Estrada do Contorno, 1500",
        "Imbariê",
        "Duque de Caxias",
        "25.270-000",
        "",
    ),
    (
        "Fernanda Ribeiro",
        "963.741.852-55",
        "",
        "(21) 97444-2323",
        "",
        "Rua Dez, 42",
        "Parada Angélica",
        "Duque de Caxias",
        "25.275-000",
        "",
    ),
    (
        "Paulo Henrique Martins",
        "159.357.258-66",
        "",
        "(21) 99111-8787",
        "phmartins@exemplo.com",
        "Rua Itália, 9",
        "Guapimirim",
        "Guapimirim",
        "25.940-000",
        "",
    ),
    (
        "Luciana Nogueira",
        "258.147.369-77",
        "(21) 2632-9090",
        "",
        "",
        "Rua Ceará, 210",
        "Piabetá",
        "Magé",
        "25.931-200",
        "",
    ),
    (
        "Condomínio Jardim das Águas",
        "12.345.678/0001-90",
        "(21) 2633-5000",
        "(21) 99000-5000",
        "sindico@jardimdasaguas.exemplo.com",
        "Rua Principal, 1000",
        "Piabetá",
        "Magé",
        "25.931-300",
        "Isento",
    ),
    (
        "Hidro Fácil Instalações LTDA",
        "23.456.789/0001-01",
        "(21) 2631-2020",
        "(21) 98200-2020",
        "compras@hidrofacil.exemplo.com",
        "Av. Automóvel Clube, 3200",
        "Imbariê",
        "Duque de Caxias",
        "25.265-000",
        "81.234.567",
    ),
    (
        "Sítio Boa Esperança Agropecuária",
        "34.567.890/0001-12",
        "",
        "(21) 97300-3030",
        "",
        "Estrada da Conceição, km 4",
        "Santo Aleixo",
        "Magé",
        "25.935-500",
        "82.345.678",
    ),
    (
        "Padaria Pão Quente ME",
        "45.678.901/0001-23",
        "(21) 2633-4040",
        "(21) 98400-4040",
        "padaria.paoquente@exemplo.com",
        "Rua da Estação, 55",
        "Vila Inhomirim",
        "Magé",
        "25.931-514",
        "83.456.789",
    ),
    (
        "Lava Jato Brilho Total",
        "56.789.012/0001-34",
        "",
        "(21) 99500-5050",
        "",
        "Av. Pedro Alves, 800",
        "Fragoso",
        "Magé",
        "25.932-000",
        "Isento",
    ),
    (
        "Construtora Serra Verde LTDA",
        "67.890.123/0001-45",
        "(21) 2640-6060",
        "(21) 98600-6060",
        "obras@serraverde.exemplo.com",
        "Rod. BR-116, km 115",
        "Parada Modelo",
        "Guapimirim",
        "25.943-000",
        "84.567.890",
    ),
]

# bombas são o forte da loja: aparecem mais vezes
PESO_CATEGORIA = {"Bomba d'água": 6, "Motor elétrico": 3, "Furadeira": 2, "Esmerilhadeira": 2, "Ventilador": 2}

FORMAS = ["Dinheiro", "PIX", "PIX", "PIX", "Cartão de débito", "Cartão de crédito", "Boleto"]


def preparar_pasta(vazio: bool):
    if PASTA_TESTE.exists():
        shutil.rmtree(PASTA_TESTE)
    PASTA_TESTE.mkdir(parents=True)
    if not vazio and (PASTA_REAL / "estoque.db").exists():
        # cópia consistente do banco real (funciona mesmo com o programa aberto)
        origem = sqlite3.connect(PASTA_REAL / "estoque.db")
        destino = sqlite3.connect(PASTA_TESTE / "estoque.db")
        origem.backup(destino)
        destino.close()
        origem.close()
        for sub in ("fotos", "fichas_explodidas", "logo"):
            if (PASTA_REAL / sub).exists():
                shutil.copytree(PASTA_REAL / sub, PASTA_TESTE / sub)
        print(f"Banco real copiado de {PASTA_REAL}")
    else:
        print("Começando com um banco de teste vazio")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--vazio", action="store_true", help="não copia o banco real; começa do zero")
    ap.add_argument("--dias", type=int, default=365, help="quantos dias para trás gerar (padrão 365)")
    ap.add_argument("--semente", type=int, default=2026, help="semente aleatória (mesmos dados a cada execução)")
    args = ap.parse_args()

    if PASTA_TESTE.resolve() == PASTA_REAL.resolve():
        sys.exit("A pasta de teste não pode ser a mesma pasta de dados da loja.")
    preparar_pasta(args.vazio)
    os.environ["GESTOR_DADOS"] = str(PASTA_TESTE)  # antes de importar o gestor
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from gestor.db import Banco

    rnd = random.Random(args.semente)
    b = Banco()
    con = b.con

    # ------------------------------------------------ peças e produtos
    def por_codigo(tabela, codigo, nome):
        r = con.execute(f"SELECT id FROM {tabela} WHERE codigo=? OR nome=?", (codigo, nome)).fetchone()
        return r[0] if r else None

    pecas = {}
    for cod, (nome, tipo, esp, un, custo, venda, qtd, minimo) in PECAS.items():
        cid = por_codigo("componentes", cod, nome)
        if cid:
            atual = b.obter_componente(cid)
            if not atual["preco_custo"]:
                con.execute("UPDATE componentes SET preco_custo=? WHERE id=?", (custo, cid))
        else:
            cid = b.salvar_componente(
                dict(
                    codigo=cod,
                    nome=nome,
                    tipo=tipo,
                    especificacao=esp,
                    fabricante="",
                    unidade=un,
                    preco_custo=custo,
                    preco_venda=venda,
                    quantidade=qtd,
                    estoque_minimo=minimo,
                    localizacao=rnd.choice(["Gaveta A1", "Gaveta A2", "Prateleira B", "Armário C"]),
                )
            )
        pecas[cod] = cid

    produtos = {}
    for cod, (nome, cat, marca, modelo, pot, tensao, custo, venda, qtd, comp) in PRODUTOS.items():
        pid = por_codigo("produtos", cod, nome)
        if pid:
            if not b.obter_produto(pid)["preco_custo"]:
                con.execute("UPDATE produtos SET preco_custo=? WHERE id=?", (custo, pid))
        else:
            pid = b.salvar_produto(
                dict(
                    codigo=cod,
                    nome=nome,
                    categoria=cat,
                    marca=marca,
                    modelo=modelo,
                    potencia=pot,
                    tensao=tensao,
                    descricao="",
                    preco_custo=custo,
                    preco_venda=venda,
                    quantidade=qtd,
                    estoque_minimo=1,
                    localizacao="Vitrine",
                )
            )
        # só define a lista de peças se o produto ainda não tiver nenhuma (não estraga o que você cadastrou)
        if not b.componentes_do_produto(pid):
            b.definir_componentes_produto(pid, [(pecas[c], q, obs) for c, q, obs in comp])
        produtos[cod] = pid
    con.commit()

    # Produtos que já existiam no banco real e não estão no catálogo acima: ganham peças pela categoria
    for p in b.listar_produtos():
        if p["id"] not in produtos.values() and not b.componentes_do_produto(p["id"]):
            servs = SERVICOS_POR_CATEGORIA.get(p["categoria"] or "")
            if servs:
                usadas = {c for _, _, ps in servs for c, _ in ps}
                b.definir_componentes_produto(p["id"], [(pecas[c], 1, "") for c in sorted(usadas)])
        if not p["preco_custo"] and p["preco_venda"]:
            con.execute("UPDATE produtos SET preco_custo=? WHERE id=?", (round(p["preco_venda"] * 0.62, 2), p["id"]))
    con.commit()

    # ---------------------------------------------------------- clientes
    clientes = []
    for nome, doc, tel, zap, email, end, bairro, cidade, cep, ie in CLIENTES:
        r = con.execute("SELECT id FROM clientes WHERE nome=?", (nome,)).fetchone()
        clientes.append(
            r[0]
            if r
            else b.salvar_cliente(
                dict(
                    nome=nome,
                    documento=doc,
                    ie=ie,
                    telefone=tel,
                    whatsapp=zap,
                    email=email,
                    endereco=end,
                    bairro=bairro,
                    cidade=cidade,
                    cep=cep,
                    observacoes="Cliente fictício para teste",
                )
            )
        )
    # clientes empresa voltam mais vezes
    pesos = [3 if "/" in CLIENTES[i][1] else 1 for i in range(len(CLIENTES))]

    # ----------------------------------------------------- utilitários
    catalogo = [dict(r) for r in b.listar_produtos()]
    comps = {r["id"]: dict(r) for r in b.listar_componentes()}
    for x in catalogo + list(comps.values()):  # cadastros antigos podem ter campos vazios
        for k in ("quantidade", "preco_venda", "preco_custo", "estoque_minimo"):
            x[k] = x[k] or 0

    def baixar_componente(cid, qtd):
        c = comps[cid]
        if c["quantidade"] < qtd:  # repõe o estoque (compra do fornecedor)
            repor = max(qtd, (c["estoque_minimo"] or 2) * 3)
            c["quantidade"] += repor
        c["quantidade"] -= qtd

    def baixar_produto(pid, qtd):
        p = next(x for x in catalogo if x["id"] == pid)
        if p["quantidade"] < qtd:
            p["quantidade"] += qtd + 2
        p["quantidade"] -= qtd

    def momento(dia, hora_min=8, hora_max=17):
        return datetime(
            dia.year, dia.month, dia.day, rnd.randint(hora_min, hora_max), rnd.randint(0, 59), rnd.randint(0, 59)
        )

    def fmt(dt):
        return dt.strftime("%Y-%m-%d %H:%M:%S")

    hoje = date.today()
    inicio = hoje - timedelta(days=args.dias)
    n_os = n_vendas = 0

    def criar_os(dia):
        nonlocal n_os
        cli = rnd.choices(clientes, pesos)[0]
        prod = rnd.choices(catalogo, [PESO_CATEGORIA.get(x["categoria"], 1) for x in catalogo])[0]
        cat = prod["categoria"] if prod["categoria"] in SERVICOS_POR_CATEGORIA else "Bomba d'água"
        servico, (mo_min, mo_max), pecas_serv = rnd.choice(SERVICOS_POR_CATEGORIA[cat])
        # peças da ficha do produto têm preferência quando existirem
        da_ficha = {c["id"] for c in b.componentes_do_produto(prod["id"])}
        itens = []
        for cod, q in pecas_serv:
            cid = pecas[cod]
            if da_ficha and cid not in da_ficha and PECAS[cod][3] != "kg" and rnd.random() < 0.5:
                cid = rnd.choice(sorted(da_ficha))
                q = 1
            c = comps[cid]
            if any(i["componente_id"] == cid for i in itens):
                continue
            itens.append(
                dict(
                    componente_id=cid,
                    descricao=c["nome"] + (f" ({c['codigo']})" if c["codigo"] else ""),
                    quantidade=q,
                    unidade=c["unidade"] or "un",
                    valor_unitario=c["preco_venda"],
                    custo_unitario=c["preco_custo"],
                )
            )
        entrada = momento(dia)
        dias_atras = (hoje - dia).days
        # status final conforme a idade da OS
        sorte = rnd.random()
        if dias_atras > 20:
            final = "Cancelada" if sorte < 0.10 else ("Concluída" if sorte < 0.18 else "Entregue")
        elif dias_atras > 6:
            final = rnd.choice(
                [
                    "Em execução",
                    "Aguardando peça",
                    "Concluída",
                    "Concluída",
                    "Entregue",
                    "Entregue",
                    "Cancelada" if sorte < 0.15 else "Aprovada",
                ]
            )
        else:
            final = rnd.choice(["Orçamento", "Aguardando aprovação", "Aprovada", "Em execução", "Orçamento"])
        caminho = {
            "Orçamento": ["Orçamento"],
            "Aguardando aprovação": ["Orçamento", "Aguardando aprovação"],
            "Aprovada": ["Orçamento", "Aguardando aprovação", "Aprovada"],
            "Em execução": ["Orçamento", "Aprovada", "Em execução"],
            "Aguardando peça": ["Orçamento", "Aprovada", "Aguardando peça"],
            "Concluída": ["Orçamento", "Aprovada", "Em execução", "Concluída"],
            "Entregue": ["Orçamento", "Aprovada", "Em execução", "Concluída", "Entregue"],
            "Cancelada": ["Orçamento", "Aguardando aprovação", "Cancelada"],
        }[final]
        datas, t = [], entrada
        for _ in caminho:
            datas.append(t)
            t = min(t + timedelta(days=rnd.randint(0, 3), hours=rnd.randint(1, 6)), datetime.now())
        baixado = final in ("Concluída", "Entregue")
        cur = con.execute(
            """INSERT INTO ordens_servico(cliente_id, produto_id, equipamento, marca, modelo, numero_serie, acessorios,
               defeito, diagnostico, observacoes, status, data_entrada, data_previsao, data_saida, mao_de_obra,
               desconto, validade_dias, garantia_dias, estoque_baixado, criado_em, condicoes)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                cli,
                prod["id"],
                prod["categoria"] or prod["nome"],
                prod["marca"],
                prod["modelo"],
                f"SN{rnd.randint(100000, 999999)}",
                rnd.choice(["", "Com cabo", "Sem acessórios", "Com caixa"]),
                rnd.choice(DEFEITOS.get(cat, ["Não funciona"])),
                servico,
                "",
                final,
                entrada.strftime("%Y-%m-%d"),
                (entrada + timedelta(days=rnd.randint(3, 10))).strftime("%Y-%m-%d"),
                datas[-1].strftime("%Y-%m-%d") if final == "Entregue" else None,
                round(rnd.uniform(mo_min, mo_max) / 5) * 5,
                rnd.choice([0, 0, 0, 0, 10, 20]),
                15,
                90,
                int(baixado),
                fmt(entrada),
                "Pagamento: à vista, PIX ou cartão.",
            ),
        )
        oid = cur.lastrowid
        for it in itens:
            con.execute(
                "INSERT INTO os_itens(os_id, componente_id, descricao, quantidade, valor_unitario, unidade, "
                "custo_unitario) VALUES(?,?,?,?,?,?,?)",
                (
                    oid,
                    it["componente_id"],
                    it["descricao"],
                    it["quantidade"],
                    it["valor_unitario"],
                    it["unidade"],
                    it["custo_unitario"],
                ),
            )
        for i, (st, dt) in enumerate(zip(caminho, datas)):
            obs = "Ordem de serviço criada" if i == 0 else f"Status alterado de '{caminho[i - 1]}'"
            con.execute(
                "INSERT INTO os_historico(os_id, data, status, observacao) VALUES(?,?,?,?)", (oid, fmt(dt), st, obs)
            )
        if baixado:
            for it in itens:
                baixar_componente(it["componente_id"], it["quantidade"])
        n_os += 1

    def criar_venda(dia):
        nonlocal n_vendas
        balcao = rnd.random() < 0.35
        cli = None if balcao else rnd.choices(clientes, pesos)[0]
        itens = []
        if rnd.random() < 0.45:  # venda de produto (bomba, motor...)
            p = rnd.choices(catalogo, [PESO_CATEGORIA.get(x["categoria"], 1) for x in catalogo])[0]
            itens.append(
                dict(
                    produto_id=p["id"],
                    descricao=" ".join(x for x in (p["nome"], p["marca"], p["modelo"]) if x),
                    quantidade=1,
                    unidade="un",
                    valor_unitario=p["preco_venda"],
                    custo_unitario=p["preco_custo"] or 0,
                )
            )
        for _ in range(rnd.choice([0, 1, 1, 2, 3]) if itens else rnd.choice([1, 1, 2, 3])):
            c = rnd.choice(list(comps.values()))
            if any(i.get("componente_id") == c["id"] for i in itens):
                continue
            q = rnd.choice([1, 1, 1, 2, 2, 4]) if c["unidade"] != "kg" else rnd.choice([0.5, 1, 2])
            itens.append(
                dict(
                    componente_id=c["id"],
                    descricao=c["nome"] + (f" ({c['codigo']})" if c["codigo"] else ""),
                    quantidade=q,
                    unidade=c["unidade"] or "un",
                    valor_unitario=c["preco_venda"],
                    custo_unitario=c["preco_custo"],
                )
            )
        dt = momento(dia)
        dias_atras = (hoje - dia).days
        status = "Concluída"
        if rnd.random() < 0.06:
            status = "Cancelada"
        elif dias_atras < 5 and rnd.random() < 0.4:
            status = "Orçamento"
        baixado = status == "Concluída"
        cur = con.execute(
            """INSERT INTO vendas(cliente_id, data_venda, status, forma_pagamento, desconto, observacoes,
                             estoque_baixado, criado_em) VALUES(?,?,?,?,?,?,?,?)""",
            (
                cli,
                dt.strftime("%Y-%m-%d"),
                status,
                rnd.choice(FORMAS),
                rnd.choice([0, 0, 0, 0, 5, 10, 20]),
                "",
                int(baixado),
                fmt(dt),
            ),
        )
        vid = cur.lastrowid
        for it in itens:
            con.execute(
                """INSERT INTO venda_itens(venda_id, produto_id, componente_id, descricao, quantidade, unidade,
                           valor_unitario, custo_unitario) VALUES(?,?,?,?,?,?,?,?)""",
                (
                    vid,
                    it.get("produto_id"),
                    it.get("componente_id"),
                    it["descricao"],
                    it["quantidade"],
                    it["unidade"],
                    it["valor_unitario"],
                    it["custo_unitario"],
                ),
            )
            if baixado:
                if it.get("produto_id"):
                    baixar_produto(it["produto_id"], it["quantidade"])
                else:
                    baixar_componente(it["componente_id"], it["quantidade"])
        n_vendas += 1

    dia = inicio
    while dia <= hoje:
        if dia.weekday() != 6:  # domingo fechado
            n = rnd.randint(2, 5) if dia.weekday() < 5 else rnd.randint(1, 3)
            for _ in range(n):
                (criar_os if rnd.random() < 0.6 else criar_venda)(dia)
        dia += timedelta(days=1)

    # grava o estoque final (com reposições) e deixa algumas peças abaixo do mínimo para testar o alerta
    for cid, c in comps.items():
        con.execute("UPDATE componentes SET quantidade=? WHERE id=?", (round(c["quantidade"], 2), cid))
    for p in catalogo:
        con.execute("UPDATE produtos SET quantidade=? WHERE id=?", (p["quantidade"], p["id"]))
    con.commit()

    print(
        f"Pronto! {len(clientes)} clientes, {len(PRODUTOS)} produtos, {len(PECAS)} peças, "
        f"{n_os} ordens de serviço e {n_vendas} ordens de venda desde {inicio:%d/%m/%Y}."
    )
    print(f"Banco de teste: {PASTA_TESTE / 'estoque.db'}")


if __name__ == "__main__":
    main()
