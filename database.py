import os
import pymysql
import re
from dotenv import load_dotenv

load_dotenv("tesi_env/.env")

MYSQL_HOST = os.getenv("MYSQL_HOST")
MYSQL_USER = os.getenv("MYSQL_USER")
MYSQL_PASSWORD = os.getenv("MYSQL_PASSWORD")
MYSQL_DB = os.getenv("MYSQL_DB")
MYSQL_PORT = int(os.getenv("MYSQL_PORT"))

PESO_CRITICITA = {
    "verde": 1,
    "gialla": 2,
    "arancione": 3,
    "rossa": 4,
}

def get_db_connection():
    return pymysql.connect(
        host=MYSQL_HOST,
        user=MYSQL_USER,
        password=MYSQL_PASSWORD,
        database=MYSQL_DB,
        port=MYSQL_PORT,
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor
    )


def init_db():
    try:
        conn = get_db_connection()
        with conn.cursor() as cursor:
            cursor.execute("""
                CREATE TABLE IF NOT EXISTS reports (
                    id VARCHAR(36) PRIMARY KEY,
                    cap_identifier VARCHAR(255) NULL,
                    criticita VARCHAR(20) NULL,
                    html_content LONGTEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
            """)
        conn.close()
        print("[DATABASE] Connessione a MySQL riuscita e tabella 'reports' verificata.")
    except Exception as e:
        print(f"[DATABASE ERR] Errore di connessione a MySQL: {e}")

def estrai_criticita(valore: str | None) -> str | None:
    """Estrae 'Verde', 'Gialla', 'Arancione' o 'Rossa'. """
    if not valore:
        return None
    match = re.search(r"\b(verde|gialla|arancione|rossa)\b", valore, re.IGNORECASE)
    if match:
        return match.group(1).capitalize()
    pulito = valore.strip().capitalize()
    return pulito if pulito in {"Verde", "Gialla", "Arancione", "Rossa"} else None

def _normalizza_cap_id(valore: str | None) -> str | None:
    """Estrae l'identifier CAP sia da un ID diretto sia da una stringa CAP 'sender,id,sent'."""
    if not valore:
        return None
    primo_rif = valore.strip().split()[0]
    if "," in primo_rif:
        parti = [p.strip() for p in primo_rif.split(",")]
        return parti[1] if len(parti) > 1 and parti[1] else primo_rif
    return primo_rif

def salva_report_html(
    report_id: str,
    html_content: str,
    cap_identifier: str | None = None,
    criticita: str | None = None,
):
    cap_pulito = _normalizza_cap_id(cap_identifier)
    criticita_pulita = estrai_criticita(criticita)
    conn = get_db_connection()
    with conn.cursor() as cursor:
        sql = """
            INSERT INTO reports (id, cap_identifier, criticita, html_content)
            VALUES (%s, %s, %s, %s)
        """
        cursor.execute(sql, (report_id, cap_pulito, criticita_pulita, html_content))
    conn.close()

def ottieni_report_html(report_id: str):
    conn = get_db_connection()
    with conn.cursor() as cursor:
        sql = "SELECT html_content FROM reports WHERE id = %s"
        cursor.execute(sql, (report_id,))
        row = cursor.fetchone()       # estrae la prima riga
    conn.close()
    return row["html_content"] if row else None


def ottieni_criticita_per_cap(cap_identifier: str):
    """Recupera la criticità dell'ultimo report associato all'ID CAP indicato."""
    cap_pulito = _normalizza_cap_id(cap_identifier)
    if not cap_pulito:
        return None
    conn = get_db_connection()
    with conn.cursor() as cursor:
        sql = """
            SELECT criticita
            FROM reports
            WHERE cap_identifier = %s AND criticita IS NOT NULL
            ORDER BY created_at DESC
            LIMIT 1
        """
        cursor.execute(sql, (cap_pulito,))
        row = cursor.fetchone()
    conn.close()
    return row["criticita"] if row else None


def calcola_variazione_criticita(
    criticita_precedente: str | None,
    criticita_attuale: str | None,
) -> str:
    """Confronta criticità precedente e attuale (Verde, Gialla, Arancione, Rossa)."""
    prec_norm = estrai_criticita(criticita_precedente)
    att_norm = estrai_criticita(criticita_attuale)

    if not prec_norm or not att_norm:
        return "Nuova allerta"

    v_prec = PESO_CRITICITA.get(prec_norm.lower())
    v_att = PESO_CRITICITA.get(att_norm.lower())

    if v_prec is None or v_att is None:
        return "Non confrontabile"
    if v_att > v_prec:
        return "In aumento"
    if v_att < v_prec:
        return "In diminuzione"
    return "Invariata"