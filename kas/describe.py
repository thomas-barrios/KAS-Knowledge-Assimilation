"""Step 5.5/5.6: one structured Portuguese description per kept file and thread (local Ollama).

Writes `describe` (summary, client, key points, GTM value, dossier fields, model) and replaces
items.descr / messages.descr with the one-line description (descr_src='llm'). Resumable: refs
already in `describe` are skipped unless --redo. At most 4 requests run at once (GPU limit).

  python tools/index/local/describe.py --sample 200            # pilot night
  python tools/index/local/describe.py                         # full run
  python tools/index/local/describe.py --model qwen3:32b --sample 20 --redo
  python tools/index/local/describe.py --files-only              # routed file run (manifest / short / triage)
  python tools/index/local/describe.py --only manifest --sample 50 --redo --no-write   # measure one branch
"""
import argparse
import json
import random
import re
import statistics
import sys
import time
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import Run, canonical_client, chat_json, connect, now, ref_meta, ref_text, ref_texts, set_descr, work_refs  # noqa: E402

MODEL = "qwen3:14b"
MAX_PARALLEL = 8  # cap for --parallel (default 6); 8 only if the A/B wins (bb f60f9a4)
MAX_INPUT = 14000
MIN_TEXT = 200
RANK = {"baixo": 1, "medio": 2, "alto": 3}
GTM_FLOOR = {"proposal": "alto", "contract": "medio", "report": "medio", "presentation": "medio"}

SYSTEM = (
    "Você é um analista da Infonova Tecnologia (serviços de TI, Microsoft 365, suporte gerenciado) "
    "que cataloga documentos e e-mails para a estratégia comercial (GTM). Responda sempre em português do Brasil, "
    "apenas com o JSON pedido. Use somente fatos do texto; se algo não aparece, deixe vazio. "
    "Não invente nomes, valores ou datas.\n"
    "Regras:\n"
    "- descr: no máximo 15 palavras, no estilo 'Proposta comercial Copyline, rev 3, 2024-05'. Nunca o nome do arquivo sozinho. "
    "Data = período citado no texto (ex.: 'Ago 2016'); a data do arquivo só se o texto não tiver nenhuma. "
    "Nunca invente versão ('rev 1') que o texto não traz.\n"
    "- summary: 2 a 4 frases curtas. Não expanda siglas que o texto não expande.\n"
    "- client: nome da empresa cliente ou prospect externa (não o domínio de e-mail). A Infonova é a própria empresa, "
    "nunca o cliente. Vazio se o item for interno ou não citar cliente. Fatura, boleto ou nota emitida POR um fornecedor "
    "PARA a Infonova é custo da Infonova: o emissor é fornecedor, não cliente.\n"
    "- gtm_value: alto para propostas, cotações, contratos, negociações, preços, cases, dores de clientes e números financeiros; "
    "medio para relatórios técnicos ou de atendimento de clientes, diagnósticos, projetos com custo, planos (crescimento, "
    "marketing, comercial), indicadores e SLA; baixo só para itens sem relação com clientes, vendas, marketing ou finanças.\n"
    "- Texto muito curto (menos de ~200 caracteres), código, JSON, logs ou stubs: descreva só o que é, sem fatos e sem cliente "
    "inferido do caminho.\n"
    "- key_points: até 5 itens curtos.\n"
)


def short(s, words=18):
    w = (s or "").split()
    return " ".join(w[:words]) + ("…" if len(w) > words else "")

# Contract with the step 6 renderers (tools/index/render_common.py: dossier_facts):
# describe.dossier = {field: [{text, src, date}]} with these keys only; src = item:<id> / msg:<id> / path:<p>.
DOSSIER_FIELDS = ["wants", "dos", "donts", "pains", "needs", "stakeholders", "incidents", "renewals"]
FACT = {"type": "object", "properties": {"text": {"type": "string"}, "date": {"type": "string"}},
        "required": ["text", "date"]}
DOSSIER_HELP = (
    "- dossier (só sobre o cliente externo, só fatos do texto, listas vazias se não houver cliente; "
    "cada fato = {text, date}, date = data citada no texto ou vazio):\n"
    "  wants: o que o cliente quer ou pediu; dos: o que funciona com ele (preferências, forma de trabalhar); "
    "donts: o que evitar (reclamações, restrições); pains: dores e problemas do negócio; needs: necessidades "
    "de TI ou serviços; stakeholders: pessoas do cliente, com cargo; incidents: incidentes, falhas, chamados graves; "
    "renewals: contratos, vigências, renovações, reajustes, valores contratados.\n"
)
SYSTEM += DOSSIER_HELP


def src_of(con, ref):
    """Citable ref for renderers: threads cite their latest message."""
    if ref.startswith("thread:"):
        r = con.execute("SELECT id FROM messages WHERE thread=? ORDER BY date DESC LIMIT 1", (ref[7:],)).fetchone()
        return f"msg:{r[0]}" if r else ref
    return ref


def dossier_json(out, src):
    d = out.get("dossier") or {}
    res = {}
    for k in DOSSIER_FIELDS:
        facts = []
        for v in d.get(k) or []:
            text = (v.get("text") if isinstance(v, dict) else v) or ""
            if text.strip():
                facts.append({"text": text.strip(), "src": src, "date": (v.get("date") if isinstance(v, dict) else "") or None})
        res[k] = facts
    return res

SCHEMA = {
    "type": "object",
    "properties": {
        "descr": {"type": "string", "description": "uma linha, até 15 palavras: tipo, cliente, assunto, versão/data"},
        "summary": {"type": "string", "description": "2 a 4 frases"},
        "doc_type": {"type": "string"},
        "client": {"type": "string", "description": "empresa cliente ou prospect; vazio se interno ou incerto"},
        "key_points": {"type": "array", "items": {"type": "string"}, "maxItems": 6},
        "gtm_value": {"type": "string", "enum": ["alto", "medio", "baixo"]},
        "gtm_reason": {"type": "string"},
        "dossier": {
            "type": "object",
            "properties": {k: {"type": "array", "items": FACT, "maxItems": 8} for k in DOSSIER_FIELDS},
            "required": DOSSIER_FIELDS,
        },
    },
    "required": ["descr", "summary", "doc_type", "client", "key_points", "gtm_value", "gtm_reason", "dossier"],
}


# Low-value items: one line + client tag only (about 80 output tokens instead of about 500).
SHORT_SYSTEM = SYSTEM.split("- summary:")[0] + SYSTEM[SYSTEM.index("- client:"):SYSTEM.index("- key_points:")]
SHORT_SCHEMA = {
    "type": "object",
    "properties": {k: SCHEMA["properties"][k] for k in ("descr", "client", "gtm_value")},
    "required": ["descr", "client", "gtm_value"],
}


def prompt(meta, text):
    if len(text) > MAX_INPUT:
        text = text[: MAX_INPUT - 2000] + "\n[...]\n" + text[-2000:]
    lines = [f"Arquivo/assunto: {meta.get('name') or ''}", f"Caminho: {meta.get('path') or ''}",
             f"Data: {meta.get('modified') or ''}"]
    if meta.get("client"):
        lines.append(f"Cliente pelas regras de pasta: {meta['client']}")
    if meta.get("n"):
        lines.append(f"Thread de e-mail com {meta['n']} mensagens (caixa {meta.get('mailbox')})")
    return "\n".join(lines) + "\n\nTexto:\n" + text + "\n\nDescreva este item no JSON pedido."


# --- Manifest-guided output (MANIFEST § 1 Research and Mapping), approved 2026-11-26 ---
MANIFEST_FIELDS = {
    "kc_perfil": "porte, setor, origem da empresa cliente",
    "kc_ticket": "valor mensal/anual contratado ou proposto, orçamento do cliente",
    "kc_negociacao": "duração e etapas da negociação, quem decide",
    "kc_necessidade": "necessidade de TI ou serviço",
    "kc_desejo": "o que o cliente quer ou pediu",
    "kc_dor": "dor ou problema do negócio",
    "kc_objecao": "objeção, reclamação, restrição, motivo de perda ou saída",
    "kc_conversao_objecao": "como a objeção foi contornada",
    "kc_compra": "produtos e serviços que o cliente compra (de nós ou de outros)",
    "kp": "pessoa do cliente: nome, cargo, papel na compra (decisor, influenciador), canal preferido",
    "persona": "metas, medos, frustrações, dúvidas, linguagem ou jargão de quem compra",
    "solucao": "solução da Infonova: nome, escopo, como funciona, opções de contrato, preço",
    "caso": "caso de sucesso, resultado medido, depoimento",
    "concorrente": "concorrente ou fornecedor alternativo citado: nome, preço, posição",
    "oferta_termos": "termos de oferta: SLA, prazo, garantias, multa, reajuste, renovação",
    "diferencial": "prova de diferencial (número, certificação, caso) ou fraqueza explorável",
    "demanda": "demanda ou tendência: regulação (LGPD), tecnologia, sazonalidade, gatilho de compra",
    "cultura": "cultura do cliente: forma de decidir, formalidade, preferências, tabus",
    "interno": "força, fraqueza, recurso ou capacidade da própria Infonova",
}
# Renderer contract: render_common.dossier_facts reads the 8 legacy keys and ignores "manifest".
LEGACY = {"kc_desejo": "wants", "cultura": "dos", "kc_objecao": "donts", "kc_dor": "pains",
          "kc_necessidade": "needs", "kp": "stakeholders", "oferta_termos": "renewals", "kc_ticket": "renewals"}
MAX_FACTS = 10
MFACT = {"type": "object", "properties": {"field": {"type": "string", "enum": list(MANIFEST_FIELDS)},
         "text": {"type": "string"}, "who": {"type": "string"}, "date": {"type": "string"}},
         "required": ["field", "text", "who", "date"]}
MANIFEST_SCHEMA = {
    "type": "object",
    "properties": {**{k: SCHEMA["properties"][k] for k in ("descr", "summary", "doc_type", "client", "gtm_value", "gtm_reason")},
                   "facts": {"type": "array", "items": MFACT, "maxItems": MAX_FACTS}},
    "required": ["descr", "summary", "doc_type", "client", "gtm_value", "gtm_reason", "facts"],
}
MANIFEST_SYSTEM = SYSTEM.split("- dossier")[0].replace("- key_points: até 5 itens curtos.\n", "") + (
    "Documentos antigos e backups são fontes válidas: dores e necessidades antigas continuam relevantes.\n"
    f"- facts: até {MAX_FACTS} fatos para pesquisa de mercado e vendas, escritos explicitamente no texto. "
    "Zero fatos é normal: extratos, notas, senhas e planilhas operacionais em geral não têm nenhum. "
    "Nunca deduza, nunca escreva 'possível', 'pode oferecer' ou 'não há'; nada especulativo em solucao ou diferencial. "
    "kp só para pessoas com nome (nunca métricas, cargos sem nome ou empresas). Sem repetir. "
    "who = empresa ou pessoa a quem o fato se refere; date = data citada no texto ou vazio. field é um destes:\n"
    + "\n".join(f"  {k}: {v}" for k, v in MANIFEST_FIELDS.items()) + "\n")

SHORT_KINDS = {"invoice", "finance-statement"}
SHORT_NAME = re.compile(r"(?i)comprovante|recibo|receipt|extrato|statement|senha|acesso|credencia|password|login"
                        r"|\bNF[ _-]?\d|nota fiscal|fatura|invoice|boleto")
MANIFEST_DEPTS = {"Clientes", "Comercial", "Marketing", "Iniciativas", "Arquivo"}
MANIFEST_KINDS = {"proposal", "contract", "report", "presentation"}
MANIFEST_PATH = re.compile(r"(?i)/(vendas|comercial|marketing|iniciativas|propostas|clientes)\b")


SHORT_MAIL = {"prospect", "finance-vendor"}

# v2 routing (bb, user-accepted 2026-11-27; data/analysis/2026-11-27-20-45-v2-describe-routing-and-noise.md)
SKIP_KINDS = {"credential", "code", "transcript-json", "transcript-diar", "transcript-audio"}  # transcript companions: data only (81a3598)
AV_EXT = {"mp3", "mp4", "m4a", "wav", "wma", "wmv", "avi", "mov", "mkv", "ogg", "opus", "flac", "aac", "3gp", "webm", "mpg", "mpeg"}
HR_DEPTS = {"RH", "Pessoal"}
HR_PATH = re.compile(r"(?i)holerit|folha de pag|espelho de ponto|ponto eletr|benef[ií]cios[/\\]|informe de rend|[/\\]sele[cç][aã]o[/\\]"
                     r"|recrutamento|curr[ií]cul|\bCVs?\b|admiss[aã]o|f[eé]rias[/\\]|atestado")
INVOICE_PATH = re.compile(r"(?i)comprovante|recibo|receipt|boleto|extrato|\bDARF\b|\bGPS\b|guia ")
MAIL_MANIFEST = {"client", "external", "finance"}
GTM_KW = re.compile(r"\b(propostas?|contratos?|contratua\w*|orcamentos?|precos?|precificac\w*|renovac\w*|cancelamentos?"
                    r"|concorren\w*|campanhas?|leads?|ofertas?)\b")
_client_rx = None


def fold(t):
    return unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()


def client_rx():
    """clients.yaml names + aliases, folded, >= 4 chars, not ambiguous, whole words (bb's known-client rule)."""
    global _client_rx
    if _client_rx is None:
        import yaml
        data = yaml.safe_load((Path(__file__).resolve().parent / "clients.yaml").read_text(encoding="utf-8"))["clients"]
        keys = {fold(a).strip() for c in data if not c.get("ambiguous") for a in [c["name"], *c.get("aliases", [])]}
        keys = sorted((k for k in keys if len(k) >= 4 and k not in {"infonova", "plenti", "plenty", "teste", "total"}), key=len, reverse=True)
        _client_rx = re.compile(r"\b(" + "|".join(map(re.escape, keys)) + r")\b")
    return _client_rx


def internal_mode(meta, text):
    t = fold(f"{meta.get('name') or ''} {text or ''}")
    return "manifest" if GTM_KW.search(t) or client_rx().search(t) else "short"

# Mail prefilter (option C, user 2026-11-27; data/analysis/2026-11-27-09-50-mail-run-shorten.md).
# A thread matches a rule only when every message matches, so a real reply keeps it in.
M_ALERT = re.compile(r"(?i)^\s*((re|res|fw|fwd|enc)\s*:\s*)*(problem|resolved|problema|resolvido|alert|alerta|warning|critical"
                     r"|recovery)\b\s*[:\-\[]|zabbix|nagios|prtg|is unreachable|service is down|cpu usage|disk space"
                     r"|free disk|memory usage|high utilization|backup (job|report)|veeam")
M_OOO = re.compile(r"(?i)out of office|resposta autom|automatic reply|ausente|undeliverable|n.o entregue|delivery status")
M_SYS = re.compile(r"(?i)omie\.com|questorpublico|onvio\.com|thomsonreuters|contaazul|enotas")
M_NOREPLY = re.compile(r"(?i)no-?reply|nao-?responda|naoresponda|mailer-daemon|postmaster|notifica|newsletter|news@|marketing@"
                       r"|bounce|do-?not-?reply|calendar|sharepoint@|teams@|linkedin|@google|microsoft")
M_LEADS = re.compile(r"(?i)download material")
M_CAL = re.compile(r"(?i)^(aceito|accepted|recusado|declined|tentativ|convite|invitation|updated invitation|convite atualizado)\b")
M_BILL = re.compile(r"(?i)boleto|nota fiscal|nf-?e\b|fatura|cobran|2a via|segunda via|vencimento|recibo|comprovante")
M_BILL_FOLDER = re.compile(r"(?i)boletos|onvio|omie|faturamento|clm contab|contabil")
DROP_DESCR = {"alert": "Alerta de monitoramento automático", "auto-reply": "Resposta automática ou aviso de entrega",
              "system": "Notificação de sistema ERP/contábil", "no-reply": "Notificação automática (no-reply)",
              "leads": "Lead de download de material de marketing"}


def mail_prefilter(con):
    """thread:<id> -> 'drop:<rule>' | 'short' for threads matched by the option C rules."""
    th = {}
    for t, subj, folder, sender, dom in con.execute(
            "SELECT thread, subject, folder, sender, sender_domain FROM messages WHERE tier=1 AND thread IS NOT NULL"):
        th.setdefault(f"thread:{t}", []).append((subj or "", folder or "", f"{sender or ''} {dom or ''}"))
    res = {}
    for ref, ms in th.items():
        if all(M_ALERT.search(s) for s, _, _ in ms):
            res[ref] = "drop:alert"
        elif all(M_OOO.search(s) for s, _, _ in ms):
            res[ref] = "drop:auto-reply"
        elif all(M_SYS.search(x) for _, _, x in ms):
            res[ref] = "drop:system"
        elif all(M_NOREPLY.search(x) for _, _, x in ms):
            res[ref] = "drop:no-reply"
        elif any(M_LEADS.search(f) for _, f, _ in ms):
            res[ref] = "drop:leads"
        elif all(M_CAL.search(s) for s, _, _ in ms):
            res[ref] = "short"
        elif (any(M_BILL_FOLDER.search(f) for _, f, _ in ms) or len(ms) == 1) and any(M_BILL.search(s) for s, _, _ in ms):
            res[ref] = "short"
    return res


def write_rule_rows(con, drops):
    """Dropped threads get a rule description and a describe row, so resumed runs skip them."""
    t = now()
    for ref, rule in drops:
        line = DROP_DESCR[rule]
        con.execute("INSERT OR REPLACE INTO describe (ref, summary, client, key_points, gtm_value, dossier, model, reviewed, at) "
                    "VALUES (?,?,NULL,'[]',?,'{}','rule',0,?)", (ref, line, f"baixo: regra {rule} [saida: rule]", t))
        con.execute("UPDATE messages SET descr=?, descr_src='rule', descr_at=? WHERE thread=?", (line, t, ref[7:]))
    con.commit()


def route(meta):
    """manifest | short | triage (short first; upgraded to manifest when it says alto/medio).
    Mail (meta has 'classes'): short only when every sender class is prospect / finance-vendor (user, 2026-11-26)."""
    if "classes" in meta:
        classes = {c for c in (meta.get("classes") or "").split(",") if c}
        if classes and classes <= SHORT_MAIL:
            return "short"
        if not classes or classes & (MAIL_MANIFEST | SHORT_MAIL):
            return "manifest"
        return "internal" if "internal" in classes else "short"  # internal: resolved on subject+body (internal_mode)
    path, name = meta.get("path") or "", meta.get("name") or ""
    if meta.get("kind") in SKIP_KINDS or Path(name).suffix.lstrip(".").lower() in AV_EXT:
        return "skip"  # credentials never; audio/video: transcribe first
    if meta.get("dept") in HR_DEPTS or HR_PATH.search(path) or HR_PATH.search(name):
        return "short"
    if meta.get("kind") in SHORT_KINDS or SHORT_NAME.search(name) or INVOICE_PATH.search(path):
        return "short"
    if (meta.get("dept") in MANIFEST_DEPTS or meta.get("kind") in MANIFEST_KINDS
            or MANIFEST_PATH.search(path)):
        return "manifest"
    return "short" if meta.get("tier") == 3 else "triage"


def manifest_dossier(out, src):
    res = {k: [] for k in DOSSIER_FIELDS}
    facts = []
    for f in out.get("facts") or []:
        text = (f.get("text") or "").strip()
        if not text or f.get("field") not in MANIFEST_FIELDS:
            continue
        date = f.get("date") or None
        facts.append({"field": f["field"], "text": text, "who": f.get("who") or "", "src": src, "date": date})
        if f["field"] in LEGACY:
            res[LEGACY[f["field"]]].append({"text": text, "src": src, "date": date})
    res["manifest"] = facts
    return res


def call(mode, meta, text, model):
    if mode == "short":
        return chat_json(model, SHORT_SYSTEM, prompt(meta, text), SHORT_SCHEMA, num_predict=300)
    if mode == "manifest":
        return chat_json(model, MANIFEST_SYSTEM, prompt(meta, text), MANIFEST_SCHEMA)
    return chat_json(model, SYSTEM, prompt(meta, text), SCHEMA)


def describe_one(ref, meta, text, model, mode="full"):
    """Returns (ref, out, secs, tok_s, mode_used). mode: full | short | manifest | triage."""
    t0 = time.time()
    used = "short" if mode == "triage" else mode
    out, res = call(used, meta, text, model)
    if mode == "triage" and out.get("gtm_value") in ("alto", "medio"):
        used = "triage>manifest"
        out, res = call("manifest", meta, text, model)
    tok_s = res.get("eval_count", 0) / max(res.get("eval_duration", 1) / 1e9, 1e-6)
    return ref, out, time.time() - t0, tok_s, used


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--sample", type=int, help="random N refs (pilot)")
    ap.add_argument("--seed", type=int, default=5)
    ap.add_argument("--limit", type=int)
    ap.add_argument("--parallel", type=int, default=6)
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--redo-before", help="also redo refs described before this UTC ISO time (old prompt)")
    ap.add_argument("--mode", choices=["route", "full", "short", "manifest", "triage"], default="route",
                    help="route (default): manifest / short / triage per item; others force one output")
    ap.add_argument("--short", action="store_true", help="same as --mode short")
    ap.add_argument("--only", choices=["manifest", "short", "triage"], help="routed refs of one branch only (measuring)")
    ap.add_argument("--files-only", action="store_true", help="item: refs only (no mail)")
    ap.add_argument("--mail-only", action="store_true", help="msg: / thread: refs only")
    ap.add_argument("--no-write", action="store_true", help="measure only; describe/descr rows untouched")
    ap.add_argument("--refs", help="file of refs to describe (any tier; skips work_refs and the Tier 1 filter)")
    ap.add_argument("--no-prefilter", action="store_true", help="skip the mail prefilter (option C)")
    a = ap.parse_args()
    if a.short:
        a.mode = "short"
    par = max(1, min(a.parallel, MAX_PARALLEL))
    con = connect(a.db)
    refs = Path(a.refs).read_text(encoding="utf-8").split() if a.refs else work_refs(con)
    if a.files_only:
        refs = [r for r in refs if r.startswith("item:")]
    if a.mail_only:
        refs = [r for r in refs if r.startswith(("msg:", "thread:"))]
    # Current Tier 1 only: rows re-tiered after extraction (e.g. classify false hits) drop out here.
    t1_items = {f"item:{r[0]}" for r in con.execute("SELECT id FROM items WHERE tier=1 AND dup_of IS NULL")}
    t1_msgs = {f"msg:{r[0]}" for r in con.execute("SELECT id FROM messages WHERE tier=1 AND dup_of IS NULL")}
    t1_threads = {f"thread:{r[0]}" for r in con.execute("SELECT DISTINCT thread FROM messages WHERE tier=1 AND thread IS NOT NULL")}
    before = len(refs)
    if not a.refs:
        refs = [r for r in refs if r in t1_items or r in t1_msgs or r in t1_threads or r.split(":")[0] not in ("item", "msg", "thread")]
    print(f"{before - len(refs)} refs dropped: no longer Tier 1")
    if not a.redo:
        if a.redo_before:
            have = {r[0] for r in con.execute("SELECT ref FROM describe WHERE at >= ?", (a.redo_before,))}
        else:
            have = {r[0] for r in con.execute("SELECT ref FROM describe")}
        refs = [r for r in refs if r not in have]
    pre = {} if a.no_prefilter or a.files_only else mail_prefilter(con)
    drops = [(r, pre[r][5:]) for r in refs if pre.get(r, "").startswith("drop:")]
    if pre:
        n_short = sum(1 for r in refs if pre.get(r) == "short")
        print(f"prefilter: {len(drops)} dropped {dict(Counter(k for _, k in drops))}, {n_short} forced short")
        if drops and not a.no_write and not a.sample:
            write_rule_rows(con, drops)
        dropped = {r for r, _ in drops}
        refs = [r for r in refs if r not in dropped]
    jobs = []
    for ref in refs:
        meta = ref_meta(con, ref)
        mode = route(meta) if a.mode == "route" else a.mode
        if a.mode == "route" and pre.get(ref) == "short":
            mode = "short"
        if mode == "skip" or (a.only and mode not in (a.only, "internal")):
            continue
        jobs.append((ref, meta, mode))
    if a.sample:
        random.Random(a.seed).shuffle(jobs)
        jobs = jobs[: a.sample]
    if a.limit:
        jobs = jobs[: a.limit]
    texts = ref_texts(con, [ref for ref, _, _ in jobs])
    jobs = [(ref, meta, internal_mode(meta, texts.get(ref)) if mode == "internal" else mode, texts.get(ref)) for ref, meta, mode in jobs]
    if a.only:
        jobs = [j for j in jobs if j[2] == a.only]
    jobs = [j for j in jobs if j[3] and j[3].strip()]
    # Stubs and near-empty text carry no facts: short output only (bb spot check, 2026-11-26).
    jobs = [(r, m, "short" if len(t.strip()) < MIN_TEXT and mode != "short" else mode, t) for r, m, mode, t in jobs]
    counts = {}
    for j in jobs:
        counts[j[2]] = counts.get(j[2], 0) + 1
    tag = (("-pilot" if a.sample else "") + (f"-{a.only or a.mode}" if (a.only or a.mode != "route") else "")
           + ("-measure" if a.no_write else ""))
    run = Run(con, "5-describe" + tag, f"{len(jobs)} refs {counts}, {a.model}, {par} parallel")
    print(f"{len(jobs)} to describe with {a.model}, {par} parallel, {counts}{', no write' if a.no_write else ''}")
    lat, toks, used_n, t_start = [], [], {}, time.time()
    metas = {ref: meta for ref, meta, _, _ in jobs}
    with ThreadPoolExecutor(max_workers=par) as ex:
        futs = [ex.submit(describe_one, ref, meta, text, a.model, mode) for ref, meta, mode, text in jobs]
        for f in as_completed(futs):
            try:
                ref, out, secs, tok_s, used = f.result()
            except Exception as e:
                print(f"FAIL: {type(e).__name__}: {e}"[:300])
                run.beat(failed=1)
                continue
            lat.append(secs)
            toks.append(tok_s)
            used_n[used] = used_n.get(used, 0) + 1
            run.beat(done=1, notes=f"{len(lat)}/{len(jobs)} done, {len(lat) / (time.time() - t_start):.2f} items/s {used_n}")
            if a.no_write:
                continue
            meta = metas[ref]
            client = canonical_client(meta.get("client")) or canonical_client(out.get("client"))
            src = src_of(con, ref)
            kind = used.split(">")[-1]
            # gtm_value floor by kind: the model under-rates priced proposals and client reports (bb spot check).
            floor = GTM_FLOOR.get(meta.get("kind"))
            if floor and RANK.get(out.get("gtm_value"), 0) < RANK[floor]:
                out = {**out, "gtm_value": floor, "gtm_reason": f"{out.get('gtm_reason', '')} (piso por tipo: {meta.get('kind')})"}
            if kind == "short":
                out = {**out, "summary": out.get("descr"), "gtm_reason": "schema curto", "doc_type": ""}
                dossier = {}
            elif kind == "manifest":
                dossier = manifest_dossier(out, src)
            else:
                dossier = dossier_json(out, src)
            con.execute(
                "INSERT OR REPLACE INTO describe (ref, summary, client, key_points, gtm_value, dossier, model, reviewed, at) "
                "VALUES (?,?,?,?,?,?,?,0,?)",
                (ref, out.get("summary"), client, json.dumps(out.get("key_points", []), ensure_ascii=False),
                 f"{out.get('gtm_value', '')}: {out.get('gtm_reason', '')} [tipo: {out.get('doc_type', '')}] [saida: {used}]",
                 json.dumps(dossier, ensure_ascii=False), a.model, now()),
            )
            set_descr(con, ref, short(out.get("descr") or out.get("summary")))
            con.commit()
    wall = time.time() - t_start
    stats = (f"{len(lat)} done, {run.failed} failed, wall {wall:.0f}s, {len(lat) / max(wall, 1e-6):.2f} items/s, "
             f"latency p50 {statistics.median(lat) if lat else 0:.1f}s, gen {statistics.mean(toks) if toks else 0:.0f} tok/s/request, "
             f"outputs {used_n}")
    run.end(stats)
    print(stats)


if __name__ == "__main__":
    main()
