"""Banco de dados SQLite local do Gestor de Estoque."""
import shutil
import sqlite3
import uuid
from datetime import datetime
from pathlib import Path

from . import paths

# Status da ordem de serviço e suas cores (usadas nas etiquetas da interface)
STATUS_OS = [
    ("Orçamento", "#6366f1"),
    ("Aguardando aprovação", "#f59e0b"),
    ("Aprovada", "#0ea5e9"),
    ("Em execução", "#2563eb"),
    ("Aguardando peça", "#f97316"),
    ("Concluída", "#16a34a"),
    ("Entregue", "#64748b"),
    ("Cancelada", "#dc2626"),
]
COR_STATUS = dict(STATUS_OS)
STATUS_EM_ANDAMENTO = ("Orçamento", "Aguardando aprovação", "Aprovada", "Em execução", "Aguardando peça")

CATEGORIAS_PRODUTO = [
    "Bomba d'água", "Furadeira", "Parafusadeira", "Esmerilhadeira", "Serra elétrica",
    "Ventilador", "Máquina de lavar", "Motor elétrico", "Compressor", "Outro",
]

TIPOS_COMPONENTE = [
    "Induzido", "Estator / Campo", "Rotor do motor", "Rolamento", "Selo mecânico",
    "Capacitor", "Escova de carvão", "Interruptor / Chave", "Rotor / Impulsor (bomba)",
    "Carcaça", "Fio de cobre", "Ventoinha", "Engrenagem", "Vedação / O-ring",
    "Placa eletrônica", "Cabo / Plugue", "Outro",
]

UNIDADES = ["un", "par", "jogo", "sv", "m", "kg", "g", "l"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS produtos(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT, nome TEXT NOT NULL, categoria TEXT, marca TEXT, modelo TEXT,
    potencia TEXT, tensao TEXT, descricao TEXT,
    preco_venda REAL DEFAULT 0, quantidade REAL DEFAULT 0, estoque_minimo REAL DEFAULT 0,
    localizacao TEXT, criado_em TEXT);
CREATE TABLE IF NOT EXISTS componentes(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo TEXT, nome TEXT NOT NULL, tipo TEXT, especificacao TEXT, fabricante TEXT,
    unidade TEXT DEFAULT 'un', preco_custo REAL DEFAULT 0, preco_venda REAL DEFAULT 0,
    quantidade REAL DEFAULT 0, estoque_minimo REAL DEFAULT 0, localizacao TEXT,
    criado_em TEXT);
CREATE TABLE IF NOT EXISTS produto_componentes(
    produto_id INTEGER NOT NULL REFERENCES produtos(id) ON DELETE CASCADE,
    componente_id INTEGER NOT NULL REFERENCES componentes(id) ON DELETE CASCADE,
    quantidade REAL DEFAULT 1, observacao TEXT,
    PRIMARY KEY(produto_id, componente_id));
CREATE TABLE IF NOT EXISTS produto_arquivos(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    produto_id INTEGER NOT NULL REFERENCES produtos(id) ON DELETE CASCADE,
    tipo TEXT NOT NULL,
    arquivo TEXT NOT NULL, legenda TEXT, ordem INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS clientes(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nome TEXT NOT NULL, documento TEXT, telefone TEXT, whatsapp TEXT, email TEXT,
    endereco TEXT, bairro TEXT, cidade TEXT, observacoes TEXT, criado_em TEXT);
CREATE TABLE IF NOT EXISTS ordens_servico(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id INTEGER REFERENCES clientes(id),
    produto_id INTEGER REFERENCES produtos(id) ON DELETE SET NULL,
    equipamento TEXT, marca TEXT, modelo TEXT, numero_serie TEXT, acessorios TEXT,
    defeito TEXT, diagnostico TEXT, observacoes TEXT,
    status TEXT NOT NULL DEFAULT 'Orçamento',
    data_entrada TEXT, data_previsao TEXT, data_saida TEXT,
    mao_de_obra REAL DEFAULT 0, desconto REAL DEFAULT 0,
    validade_dias INTEGER DEFAULT 15, garantia_dias INTEGER DEFAULT 90,
    estoque_baixado INTEGER DEFAULT 0, criado_em TEXT);
CREATE TABLE IF NOT EXISTS os_itens(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    os_id INTEGER NOT NULL REFERENCES ordens_servico(id) ON DELETE CASCADE,
    componente_id INTEGER REFERENCES componentes(id) ON DELETE SET NULL,
    descricao TEXT NOT NULL, quantidade REAL DEFAULT 1, valor_unitario REAL DEFAULT 0);
CREATE TABLE IF NOT EXISTS os_historico(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    os_id INTEGER NOT NULL REFERENCES ordens_servico(id) ON DELETE CASCADE,
    data TEXT, status TEXT, observacao TEXT);
CREATE TABLE IF NOT EXISTS config(chave TEXT PRIMARY KEY, valor TEXT);
"""

CONFIG_PADRAO = {
    "loja_nome": "CBR MOTORES",
    "loja_razao": "C. A. G. RAMOS - MOTORES",
    "loja_documento": "37.143.555/0001-00",
    "loja_telefone": "(21) 7195-1720",
    "loja_email": "cbrenrolamentodemotores@outlook.com",
    "loja_endereco": "R. Paulo Lavoier, 830 - Loja 2, Cidade Horácio (Vila Inhomirim) – Magé - RJ – CEP 25.931-514",
    "loja_logo": "",
    "validade_padrao": "15",
    "garantia_padrao": "90",
    "condicoes_padrao": "Pagamento: à vista, PIX ou cartão.\nPrazo de execução: a combinar após aprovação.",
    "texto_rodape": "Orçamento sujeito a alteração caso sejam encontrados outros defeitos durante o reparo. "
                    "Equipamentos não retirados em até 90 dias após a conclusão poderão ser descartados.",
}
# valores do primeiro modelo, substituídos automaticamente pelos dados da CBR
CONFIG_ANTIGA = {"loja_nome": "Minha Loja de Bombas"}

MIGRACOES = [
    ("clientes", "ie", "TEXT"), ("clientes", "cep", "TEXT"),
    ("ordens_servico", "condicoes", "TEXT"), ("os_itens", "unidade", "TEXT DEFAULT 'un'"),
]

CAMPOS_PRODUTO = ["codigo", "nome", "categoria", "marca", "modelo", "potencia", "tensao", "descricao",
                  "preco_venda", "quantidade", "estoque_minimo", "localizacao"]
CAMPOS_COMPONENTE = ["codigo", "nome", "tipo", "especificacao", "fabricante", "unidade", "preco_custo",
                     "preco_venda", "quantidade", "estoque_minimo", "localizacao"]
CAMPOS_CLIENTE = ["nome", "documento", "ie", "telefone", "whatsapp", "email", "endereco", "bairro", "cidade",
                  "cep", "observacoes"]
CAMPOS_OS = ["cliente_id", "produto_id", "equipamento", "marca", "modelo", "numero_serie", "acessorios",
             "defeito", "diagnostico", "observacoes", "status", "data_entrada", "data_previsao", "data_saida",
             "mao_de_obra", "desconto", "validade_dias", "garantia_dias", "condicoes"]


def agora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def hoje() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def numero_os(os_id: int) -> str:
    return f"{int(os_id):05d}"


def numero_orcamento(os_row) -> str:
    ano = (os_row["criado_em"] or agora())[:4]
    return f"ORC-{ano}-{int(os_row['id']):04d}"


class Banco:
    def __init__(self, caminho: Path | None = None):
        paths.garantir_pastas()
        self.caminho = Path(caminho or paths.BANCO)
        self.con = sqlite3.connect(self.caminho)
        self.con.row_factory = sqlite3.Row
        self.con.execute("PRAGMA foreign_keys = ON")
        self.con.executescript(SCHEMA)
        for tabela, coluna, tipo in MIGRACOES:
            cols = {r[1] for r in self.con.execute(f"PRAGMA table_info({tabela})")}
            if coluna not in cols:
                self.con.execute(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {tipo}")
        for k, v in CONFIG_PADRAO.items():
            self.con.execute("INSERT OR IGNORE INTO config(chave, valor) VALUES(?, ?)", (k, v))
        if self.con.execute("SELECT valor FROM config WHERE chave='loja_nome'").fetchone()[0] == CONFIG_ANTIGA["loja_nome"]:
            for k in ("loja_nome", "loja_razao", "loja_documento", "loja_telefone", "loja_email", "loja_endereco"):
                self.con.execute("UPDATE config SET valor=? WHERE chave=?", (CONFIG_PADRAO[k], k))
        self.con.commit()

    # ------------------------------------------------------------------ util
    def _q(self, sql, params=()):
        return self.con.execute(sql, params).fetchall()

    def _um(self, sql, params=()):
        return self.con.execute(sql, params).fetchone()

    def _salvar(self, tabela, campos, dados, id_=None) -> int:
        valores = [dados.get(c) for c in campos]
        if id_:
            sets = ", ".join(f"{c}=?" for c in campos)
            self.con.execute(f"UPDATE {tabela} SET {sets} WHERE id=?", (*valores, id_))
        else:
            cols = ", ".join(campos + ["criado_em"])
            marks = ", ".join("?" * (len(campos) + 1))
            cur = self.con.execute(f"INSERT INTO {tabela}({cols}) VALUES({marks})", (*valores, agora()))
            id_ = cur.lastrowid
        self.con.commit()
        return id_

    @staticmethod
    def _like(busca):
        return f"%{(busca or '').strip()}%"

    # ------------------------------------------------------------ arquivos
    @staticmethod
    def pasta_arquivo(tipo: str) -> Path:
        return paths.FOTOS if tipo == "foto" else paths.FICHAS

    def caminho_arquivo(self, tipo: str, arquivo: str) -> Path:
        return self.pasta_arquivo(tipo) / arquivo

    def importar_arquivo(self, origem: str, tipo: str) -> str:
        """Copia o arquivo para a pasta de dados e retorna o nome salvo."""
        origem = Path(origem)
        nome = f"{uuid.uuid4().hex[:12]}{origem.suffix.lower()}"
        shutil.copy2(origem, self.pasta_arquivo(tipo) / nome)
        return nome

    # ------------------------------------------------------------ produtos
    def listar_produtos(self, busca="", categoria=None):
        sql = """SELECT p.*, (SELECT COUNT(*) FROM produto_componentes pc WHERE pc.produto_id=p.id) AS n_componentes,
                        (SELECT arquivo FROM produto_arquivos a WHERE a.produto_id=p.id AND a.tipo='foto'
                         ORDER BY ordem, id LIMIT 1) AS foto
                 FROM produtos p
                 WHERE (p.nome LIKE ? OR IFNULL(p.codigo,'') LIKE ? OR IFNULL(p.marca,'') LIKE ?
                        OR IFNULL(p.modelo,'') LIKE ?)"""
        b = self._like(busca)
        params = [b, b, b, b]
        if categoria:
            sql += " AND p.categoria = ?"
            params.append(categoria)
        sql += " ORDER BY p.nome COLLATE NOCASE"
        return self._q(sql, params)

    def obter_produto(self, pid):
        return self._um("SELECT * FROM produtos WHERE id=?", (pid,))

    def salvar_produto(self, dados, pid=None) -> int:
        return self._salvar("produtos", CAMPOS_PRODUTO, dados, pid)

    def excluir_produto(self, pid):
        arquivos = self._q("SELECT tipo, arquivo FROM produto_arquivos WHERE produto_id=?", (pid,))
        self.con.execute("DELETE FROM produtos WHERE id=?", (pid,))
        self.con.commit()
        for a in arquivos:
            self._apagar_arquivo_se_livre(a["tipo"], a["arquivo"])

    def categorias_em_uso(self):
        usadas = [r[0] for r in self._q("SELECT DISTINCT categoria FROM produtos WHERE IFNULL(categoria,'')<>''")]
        return list(dict.fromkeys(CATEGORIAS_PRODUTO + sorted(usadas)))

    def componentes_do_produto(self, pid):
        return self._q("""SELECT c.*, pc.quantidade AS qtd_no_produto, pc.observacao,
                                 (SELECT COUNT(*) FROM produto_componentes x
                                  WHERE x.componente_id=c.id AND x.produto_id<>?) AS outros_produtos
                          FROM produto_componentes pc JOIN componentes c ON c.id=pc.componente_id
                          WHERE pc.produto_id=? ORDER BY c.tipo, c.nome""", (pid, pid))

    def definir_componentes_produto(self, pid, itens):
        """itens: lista de (componente_id, quantidade, observacao)."""
        self.con.execute("DELETE FROM produto_componentes WHERE produto_id=?", (pid,))
        for cid, qtd, obs in itens:
            self.con.execute("INSERT OR REPLACE INTO produto_componentes VALUES(?,?,?,?)", (pid, cid, qtd, obs))
        self.con.commit()

    def arquivos_do_produto(self, pid, tipo):
        return self._q("SELECT * FROM produto_arquivos WHERE produto_id=? AND tipo=? ORDER BY ordem, id",
                       (pid, tipo))

    def definir_arquivos_produto(self, pid, tipo, itens):
        """itens: lista de dicts {arquivo, legenda} ou {origem, legenda} (arquivo novo a importar)."""
        antigos = {r["arquivo"] for r in self.arquivos_do_produto(pid, tipo)}
        self.con.execute("DELETE FROM produto_arquivos WHERE produto_id=? AND tipo=?", (pid, tipo))
        mantidos = set()
        for ordem, it in enumerate(itens):
            nome = it.get("arquivo") or self.importar_arquivo(it["origem"], tipo)
            mantidos.add(nome)
            self.con.execute("INSERT INTO produto_arquivos(produto_id, tipo, arquivo, legenda, ordem) VALUES(?,?,?,?,?)",
                             (pid, tipo, nome, it.get("legenda", ""), ordem))
        self.con.commit()
        for nome in antigos - mantidos:
            self._apagar_arquivo_se_livre(tipo, nome)

    def _apagar_arquivo_se_livre(self, tipo, nome):
        if not self._um("SELECT 1 FROM produto_arquivos WHERE arquivo=?", (nome,)):
            try:
                self.caminho_arquivo(tipo, nome).unlink(missing_ok=True)
            except OSError:
                pass

    # --------------------------------------------------------- componentes
    def listar_componentes(self, busca="", tipo=None, so_baixo=False):
        sql = """SELECT c.*, (SELECT COUNT(*) FROM produto_componentes pc WHERE pc.componente_id=c.id) AS n_produtos
                 FROM componentes c
                 WHERE (c.nome LIKE ? OR IFNULL(c.codigo,'') LIKE ? OR IFNULL(c.especificacao,'') LIKE ?
                        OR IFNULL(c.fabricante,'') LIKE ?)"""
        b = self._like(busca)
        params = [b, b, b, b]
        if tipo:
            sql += " AND c.tipo=?"
            params.append(tipo)
        if so_baixo:
            sql += " AND c.quantidade <= c.estoque_minimo"
        sql += " ORDER BY c.nome COLLATE NOCASE"
        return self._q(sql, params)

    def obter_componente(self, cid):
        return self._um("SELECT * FROM componentes WHERE id=?", (cid,))

    def salvar_componente(self, dados, cid=None) -> int:
        return self._salvar("componentes", CAMPOS_COMPONENTE, dados, cid)

    def excluir_componente(self, cid):
        self.con.execute("DELETE FROM componentes WHERE id=?", (cid,))
        self.con.commit()

    def produtos_do_componente(self, cid):
        return self._q("""SELECT p.*, pc.quantidade AS qtd_no_produto, pc.observacao
                          FROM produto_componentes pc JOIN produtos p ON p.id=pc.produto_id
                          WHERE pc.componente_id=? ORDER BY p.nome""", (cid,))

    def ajustar_estoque_componente(self, cid, delta):
        self.con.execute("UPDATE componentes SET quantidade = quantidade + ? WHERE id=?", (delta, cid))
        self.con.commit()

    def tipos_componente_em_uso(self):
        usados = [r[0] for r in self._q("SELECT DISTINCT tipo FROM componentes WHERE IFNULL(tipo,'')<>''")]
        return list(dict.fromkeys(TIPOS_COMPONENTE + sorted(usados)))

    # ------------------------------------------------------------ clientes
    def listar_clientes(self, busca=""):
        b = self._like(busca)
        return self._q("""SELECT c.*, (SELECT COUNT(*) FROM ordens_servico o WHERE o.cliente_id=c.id) AS n_os
                          FROM clientes c
                          WHERE c.nome LIKE ? OR IFNULL(c.telefone,'') LIKE ? OR IFNULL(c.whatsapp,'') LIKE ?
                                OR IFNULL(c.documento,'') LIKE ? OR IFNULL(c.cidade,'') LIKE ?
                          ORDER BY c.nome COLLATE NOCASE""", (b, b, b, b, b))

    def obter_cliente(self, cid):
        return self._um("SELECT * FROM clientes WHERE id=?", (cid,))

    def salvar_cliente(self, dados, cid=None) -> int:
        return self._salvar("clientes", CAMPOS_CLIENTE, dados, cid)

    def excluir_cliente(self, cid) -> bool:
        if self._um("SELECT 1 FROM ordens_servico WHERE cliente_id=?", (cid,)):
            return False
        self.con.execute("DELETE FROM clientes WHERE id=?", (cid,))
        self.con.commit()
        return True

    # ------------------------------------------------------ ordens serviço
    _SQL_TOTAL = """(IFNULL((SELECT SUM(i.quantidade*i.valor_unitario) FROM os_itens i WHERE i.os_id=o.id),0)
                     + IFNULL(o.mao_de_obra,0) - IFNULL(o.desconto,0))"""

    def listar_os(self, busca="", status=None, cliente_id=None, limite=None):
        sql = f"""SELECT o.*, c.nome AS cliente_nome, c.telefone AS cliente_telefone, {self._SQL_TOTAL} AS total
                  FROM ordens_servico o LEFT JOIN clientes c ON c.id=o.cliente_id
                  WHERE (IFNULL(c.nome,'') LIKE ? OR IFNULL(o.equipamento,'') LIKE ? OR IFNULL(o.modelo,'') LIKE ?
                         OR IFNULL(o.marca,'') LIKE ? OR CAST(o.id AS TEXT) LIKE ?)"""
        b = self._like(busca)
        params = [b, b, b, b, b]
        if status:
            sql += " AND o.status=?"
            params.append(status)
        if cliente_id:
            sql += " AND o.cliente_id=?"
            params.append(cliente_id)
        sql += " ORDER BY o.id DESC"
        if limite:
            sql += f" LIMIT {int(limite)}"
        return self._q(sql, params)

    def contagem_status(self):
        return {r["status"]: r["n"] for r in self._q("SELECT status, COUNT(*) n FROM ordens_servico GROUP BY status")}

    def obter_os(self, oid):
        return self._um(f"""SELECT o.*, {self._SQL_TOTAL} AS total FROM ordens_servico o WHERE o.id=?""", (oid,))

    def itens_os(self, oid):
        return self._q("SELECT * FROM os_itens WHERE os_id=? ORDER BY id", (oid,))

    def historico_os(self, oid):
        return self._q("SELECT * FROM os_historico WHERE os_id=? ORDER BY id DESC", (oid,))

    def salvar_os(self, dados, itens, oid=None, obs_historico="") -> int:
        """itens: lista de dicts {componente_id, descricao, quantidade, valor_unitario}."""
        status_antigo = None
        if oid:
            antigo = self.obter_os(oid)
            status_antigo = antigo["status"] if antigo else None
        oid = self._salvar("ordens_servico", CAMPOS_OS, dados, oid)
        self.con.execute("DELETE FROM os_itens WHERE os_id=?", (oid,))
        for it in itens:
            self.con.execute("INSERT INTO os_itens(os_id, componente_id, descricao, quantidade, valor_unitario, unidade) "
                             "VALUES(?,?,?,?,?,?)", (oid, it.get("componente_id"), it["descricao"],
                                                     it.get("quantidade", 1), it.get("valor_unitario", 0),
                                                     it.get("unidade") or "un"))
        if status_antigo is None:
            self._registrar_historico(oid, dados["status"], obs_historico or "Ordem de serviço criada")
        elif status_antigo != dados["status"]:
            self._registrar_historico(oid, dados["status"], obs_historico or f"Status alterado de '{status_antigo}'")
        self.con.commit()
        return oid

    def alterar_status_os(self, oid, status, observacao=""):
        extra = ", data_saida=?" if status == "Entregue" else ""
        params = (status, hoje(), oid) if extra else (status, oid)
        self.con.execute(f"UPDATE ordens_servico SET status=?{extra} WHERE id=?", params)
        self._registrar_historico(oid, status, observacao)
        self.con.commit()

    def _registrar_historico(self, oid, status, obs):
        self.con.execute("INSERT INTO os_historico(os_id, data, status, observacao) VALUES(?,?,?,?)",
                         (oid, agora(), status, obs))

    def pecas_para_baixa(self, oid):
        """Peças do estoque usadas na OS ainda sem baixa."""
        os_ = self.obter_os(oid)
        if not os_ or os_["estoque_baixado"]:
            return []
        return self._q("""SELECT i.*, c.nome AS comp_nome, c.quantidade AS em_estoque
                          FROM os_itens i JOIN componentes c ON c.id=i.componente_id WHERE i.os_id=?""", (oid,))

    def baixar_estoque_os(self, oid):
        for it in self.pecas_para_baixa(oid):
            self.con.execute("UPDATE componentes SET quantidade = quantidade - ? WHERE id=?",
                             (it["quantidade"], it["componente_id"]))
        self.con.execute("UPDATE ordens_servico SET estoque_baixado=1 WHERE id=?", (oid,))
        self._registrar_historico(oid, self.obter_os(oid)["status"], "Baixa das peças no estoque")
        self.con.commit()

    def excluir_os(self, oid):
        self.con.execute("DELETE FROM ordens_servico WHERE id=?", (oid,))
        self.con.commit()

    # -------------------------------------------------------------- config
    def config(self) -> dict:
        return {r["chave"]: r["valor"] for r in self._q("SELECT chave, valor FROM config")}

    def salvar_config(self, dados: dict):
        for k, v in dados.items():
            self.con.execute("INSERT OR REPLACE INTO config(chave, valor) VALUES(?,?)", (k, v))
        self.con.commit()

    # ----------------------------------------------------------- dashboard
    def resumo(self) -> dict:
        marcas = ",".join("?" * len(STATUS_EM_ANDAMENTO))
        return {
            "produtos": self._um("SELECT COUNT(*) FROM produtos")[0],
            "componentes": self._um("SELECT COUNT(*) FROM componentes")[0],
            "baixo": self._um("SELECT COUNT(*) FROM componentes WHERE quantidade <= estoque_minimo")[0],
            "clientes": self._um("SELECT COUNT(*) FROM clientes")[0],
            "os_andamento": self._um(f"SELECT COUNT(*) FROM ordens_servico WHERE status IN ({marcas})",
                                     STATUS_EM_ANDAMENTO)[0],
            "os_concluidas": self._um("SELECT COUNT(*) FROM ordens_servico WHERE status='Concluída'")[0],
        }
