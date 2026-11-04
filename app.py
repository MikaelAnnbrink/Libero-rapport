
import streamlit as st
import pandas as pd
import sqlite3
import json
import os
from datetime import datetime
from io import BytesIO

DB_PATH = "libero_data.db"
CONFIG_PATH = "products.json"

DEFAULT_PRODUCTS = [
    "50x70 Poster",
    "Fotokalender A4 Stående",
    "Hard Cover 200x200",
    "Name Tags",
    "Steel Magnets",
]

FREIGHT_NAMES = [
    "BRING Libero DK",
    "Libero Brev FI,NO,DK",
    "Libero Brev SE",
    "Mypack Libero",
    "Varubrev Libero",
    "Varubrev NO Libero",
]

PURPLE = "#6626FF"  # Libero Cyan-motsvarighet i RGB: 60M / 85C / 0Y / 0K

st.set_page_config(page_title="Libero försäljningsrapport", page_icon="📊", layout="wide")

st.markdown(f"""
<style>
    .stApp {{ background-color: #faf8ff; }}
    h1, h2, h3 {{ color: {PURPLE}; }}
    .stButton > button {{
        background-color: {PURPLE};
        color: white;
        border-radius: 10px;
        border: none;
    }}
    .stButton > button:hover {{
        background-color: #521ccf;
        color: white;
    }}
    div[data-testid="stDataFrame"] {{
        border: 1px solid #e5dcff;
        border-radius: 12px;
    }}
</style>
""", unsafe_allow_html=True)


def init_db():
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS uploads (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uploaded_at TEXT,
            file_name TEXT,
            user_name TEXT,
            total_quantity INTEGER,
            total_amount INTEGER
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS results (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            upload_id INTEGER,
            product_name TEXT,
            quantity INTEGER,
            amount INTEGER,
            FOREIGN KEY(upload_id) REFERENCES uploads(id)
        )
    """)
    con.commit()
    con.close()


def load_products():
    if os.path.exists(CONFIG_PATH):
        with open(CONFIG_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    return DEFAULT_PRODUCTS.copy()


def save_products(products):
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(products, f, ensure_ascii=False, indent=2)


def read_excel(file):
    return pd.read_excel(file)


def calculate(df, products):
    required = ["OrderLineProductName", "QuantityOrdered", "RowTotal"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError("Saknade kolumner: " + ", ".join(missing))

    df = df.copy()
    df["OrderLineProductName"] = df["OrderLineProductName"].astype(str).str.strip()
    df["QuantityOrdered"] = pd.to_numeric(df["QuantityOrdered"], errors="coerce").fillna(0)
    df["RowTotal"] = pd.to_numeric(df["RowTotal"], errors="coerce").fillna(0)

    product_set = set(products)
    freight_mask = df["OrderLineProductName"].isin(FREIGHT_NAMES)
    known_mask = df["OrderLineProductName"].isin(product_set)
    unknown = sorted(set(df.loc[~freight_mask & ~known_mask, "OrderLineProductName"]))

    rows = []
    for product in products:
        sub = df[df["OrderLineProductName"] == product]
        rows.append({
            "Produktnamn": product,
            "Antal produkter": int(sub["QuantityOrdered"].sum()),
            "Summa RowTotal (SEK)": int(round(sub["RowTotal"].sum())),
        })

    freight = df[freight_mask]
    rows.append({
        "Produktnamn": "Frakter",
        "Antal produkter": int(freight["QuantityOrdered"].sum()),
        "Summa RowTotal (SEK)": int(round(freight["RowTotal"].sum())),
    })

    result = pd.DataFrame(rows)
    totals = {
        "quantity": int(result["Antal produkter"].sum()),
        "amount": int(result["Summa RowTotal (SEK)"].sum()),
    }
    return result, unknown, totals


def save_result(file_name, user_name, result, totals):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur.execute(
        "INSERT INTO uploads (uploaded_at, file_name, user_name, total_quantity, total_amount) VALUES (?, ?, ?, ?, ?)",
        (now, file_name, user_name, totals["quantity"], totals["amount"]),
    )
    upload_id = cur.lastrowid
    for _, row in result.iterrows():
        cur.execute(
            "INSERT INTO results (upload_id, product_name, quantity, amount) VALUES (?, ?, ?, ?)",
            (upload_id, row["Produktnamn"], row["Antal produkter"], row["Summa RowTotal (SEK)"]),
        )
    con.commit()
    con.close()
    return upload_id


init_db()
products = load_products()

st.title("📊 Libero försäljningsrapport")
st.caption("Ladda upp en Excel-fil för att räkna ihop antal produkter och försäljning per produkt.")

with st.sidebar:
    st.header("Inloggning")
    user_name = st.text_input("Ditt namn", value="")
    st.divider()
    st.header("Produkter")
    st.caption("Här kan du lägga till eller ta bort produkter för framtida filer.")
    edited = st.data_editor(
        pd.DataFrame({"Produktnamn": products}),
        num_rows="dynamic",
        use_container_width=True,
        key="product_editor",
    )
    if st.button("Spara produktlista"):
        new_products = [p.strip() for p in edited["Produktnamn"].dropna().tolist() if p.strip()]
        save_products(new_products)
        st.success("Produktlistan är sparad.")
        st.rerun()

tab1, tab2 = st.tabs(["Ny rapport", "Sparade rapporter"])

with tab1:
    uploaded = st.file_uploader("Ladda upp Excel-fil", type=["xlsx", "xls"])

    if uploaded is not None:
        try:
            df = read_excel(uploaded)
            result, unknown, totals = calculate(df, products)

            if unknown:
                st.warning("Okända produktnamn hittades och ingår inte i någon rad: " + ", ".join(unknown))

            c1, c2 = st.columns(2)
            c1.metric("Totalt antal produkter", f"{totals['quantity']:,}".replace(",", " "))
            c2.metric("Total försäljning", f"{totals['amount']:,} SEK".replace(",", " "))

            st.subheader("Resultat per produkt")
            styled = result.style.format({
                "Antal produkter": "{:,}".format,
                "Summa RowTotal (SEK)": "{:,}".format,
            }).set_properties(**{"text-align": "right"})
            st.dataframe(styled, use_container_width=True, hide_index=True)

            if st.button("Spara rapporten"):
                if not user_name.strip():
                    st.error("Skriv ditt namn i sidomenyn innan du sparar.")
                else:
                    save_result(uploaded.name, user_name.strip(), result, totals)
                    st.success("Rapporten är sparad.")
        except Exception as e:
            st.error(f"Kunde inte läsa filen: {e}")

with tab2:
    con = sqlite3.connect(DB_PATH)
    uploads = pd.read_sql_query(
        "SELECT id, uploaded_at, file_name, user_name, total_quantity, total_amount FROM uploads ORDER BY id DESC",
        con,
    )

    if uploads.empty:
        st.info("Inga rapporter har sparats ännu.")
    else:
        uploads_display = uploads.copy()
        uploads_display.columns = ["ID", "Uppladdad", "Filnamn", "Användare", "Antal produkter", "Försäljning (SEK)"]
        st.dataframe(uploads_display, use_container_width=True, hide_index=True)

        selected_id = st.selectbox("Välj rapport att visa", uploads["id"].tolist(), format_func=lambda x: f"Rapport {x}")
        if selected_id:
            details = pd.read_sql_query(
                "SELECT product_name, quantity, amount FROM results WHERE upload_id = ?",
                con,
                params=(selected_id,),
            )
            details.columns = ["Produktnamn", "Antal produkter", "Summa RowTotal (SEK)"]
            st.subheader(f"Rapport {selected_id}")
            st.dataframe(details, use_container_width=True, hide_index=True)

    con.close()
