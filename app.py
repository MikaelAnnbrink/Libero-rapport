import streamlit as st
import pandas as pd
import sqlite3
import json
import os
from datetime import datetime
from streamlit_js_eval import streamlit_js_eval

DB_PATH = "libero_data.db"
PRODUCTS_PATH = "products.json"
FREIGHTS_PATH = "freights.json"

DEFAULT_PRODUCTS = [
    "50x70 Poster",
    "Fotokalender A4 Stående",
    "Hard Cover 200x200",
    "Name Tags",
    "Steel Magnets",
]

DEFAULT_FREIGHTS = [
    "BRING Libero DK",
    "BRING Libero FI",
    "Libero Brev FI,NO,DK",
    "Libero Brev SE",
    "Mypack Libero",
    "Varubrev Libero",
    "Varubrev NO Libero",
]

COUNTRY_MAP = {
    "sweden": "Sverige",
    "sverige": "Sverige",
    "se": "Sverige",
    "finland": "Finland",
    "suomi": "Finland",
    "fi": "Finland",
    "norway": "Norge",
    "norge": "Norge",
    "no": "Norge",
    "denmark": "Danmark",
    "danmark": "Danmark",
    "dk": "Danmark",
}

PURPLE = "#6626FF"

st.set_page_config(page_title="Libero försäljningsrapport", page_icon="📊", layout="wide")

st.markdown(f"""
<style>
    .stApp {{ background-color: #faf8ff; }}
    h1, h2, h3 {{ color: {PURPLE}; }}
    .stButton > button {{
        background-color: {PURPLE};
        color: white;
        border-radius: 8px;
        border: none;
        padding: 0.15rem 0.55rem;
        font-size: 0.78rem;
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
            delivery_country TEXT,
            product_name TEXT,
            quantity INTEGER,
            amount INTEGER,
            FOREIGN KEY(upload_id) REFERENCES uploads(id)
        )
    """)
    con.commit()
    con.close()


def load_list(path, default):
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                values = json.load(f)
            if isinstance(values, list):
                return values
        except Exception:
            pass
    return default.copy()


def save_list(path, values):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(values, f, ensure_ascii=False, indent=2)


def normalize(value):
    return str(value).strip().casefold()


def get_swedish_country(value):
    key = normalize(value)
    return COUNTRY_MAP.get(key, str(value).strip())


def read_excel(file):
    return pd.read_excel(file)


def copy_to_clipboard(value, key):
    clicked = st.button("Kopiera", key=key)
    if clicked:
        result = streamlit_js_eval(
            js_expressions=f"navigator.clipboard.writeText('{value}')",
            key=f"clipboard_{key}",
        )
        if result is None:
            st.toast("Kopierat till urklipp.", icon="✅")
        else:
            st.toast("Kopierat till urklipp.", icon="✅")
    return clicked


def format_number(value):
    return f"{int(value):,}".replace(",", " ")


def read_excel(file):
    return pd.read_excel(file)


def calculate(df, products, freights):
    required = ["OrderLineProductName", "QuantityOrdered", "RowTotal", "DeliveryCountry"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError("Saknade kolumner: " + ", ".join(missing))

    df = df.copy()
    df["OrderLineProductName"] = df["OrderLineProductName"].astype(str).str.strip()
    df["DeliveryCountry"] = df["DeliveryCountry"].astype(str).str.strip()
    df["DeliveryCountrySwedish"] = df["DeliveryCountry"].map(get_swedish_country)
    df["QuantityOrdered"] = pd.to_numeric(df["QuantityOrdered"], errors="coerce").fillna(0)
    df["RowTotal"] = pd.to_numeric(df["RowTotal"], errors="coerce").fillna(0)

    normalized_products = {normalize(p): p for p in products}
    normalized_freights = {normalize(f): f for f in freights}
    df["_normalized_name"] = df["OrderLineProductName"].map(normalize)

    freight_mask = df["_normalized_name"].isin(normalized_freights.keys())
    product_mask = df["_normalized_name"].isin(normalized_products.keys())
    unknown = sorted(set(df.loc[~freight_mask & ~product_mask, "OrderLineProductName"]))

    countries = sorted(df["DeliveryCountrySwedish"].dropna().unique())
    country_results = {}
    sorted_products = sorted(products, key=lambda x: x.casefold())

    for country in countries:
        country_df = df[df["DeliveryCountrySwedish"] == country]
        rows = []

        freight = country_df[freight_mask]
        rows.append({
            "Produktnamn": "Frakter",
            "Antal produkter": int(freight["QuantityOrdered"].sum()),
            "Summa RowTotal (SEK)": int(round(freight["RowTotal"].sum())),
        })

        for product in sorted_products:
            sub = country_df[country_df["_normalized_name"] == normalize(product)]
            rows.append({
                "Produktnamn": product,
                "Antal produkter": int(sub["QuantityOrdered"].sum()),
                "Summa RowTotal (SEK)": int(round(sub["RowTotal"].sum())),
            })

        rows.append({
            "Produktnamn": "TOTAL",
            "Antal produkter": int(country_df["QuantityOrdered"].sum()),
            "Summa RowTotal (SEK)": int(round(country_df["RowTotal"].sum())),
        })

        country_results[country] = pd.DataFrame(rows)

    country_totals = []
    for country in countries:
        country_df = df[df["DeliveryCountrySwedish"] == country]
        country_totals.append({
            "Leveransland": country,
            "Antal produkter": int(country_df["QuantityOrdered"].sum()),
            "Summa RowTotal (SEK)": int(round(country_df["RowTotal"].sum())),
        })

    country_totals = pd.DataFrame(country_totals)

    totals = {
        "quantity": int(df["QuantityOrdered"].sum()),
        "amount": int(round(df["RowTotal"].sum())),
    }

    return country_results, unknown, totals, countries, country_totals


def save_result(file_name, user_name, country_results):
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    total_quantity = sum(int(r.loc[r["Produktnamn"] == "TOTAL", "Antal produkter"].sum()) for r in country_results.values())
    total_amount = sum(int(r.loc[r["Produktnamn"] == "TOTAL", "Summa RowTotal (SEK)"].sum()) for r in country_results.values())

    cur.execute(
        "INSERT INTO uploads (uploaded_at, file_name, user_name, total_quantity, total_amount) VALUES (?, ?, ?, ?, ?)",
        (now, file_name, user_name, total_quantity, total_amount),
    )
    upload_id = cur.lastrowid

    for country, result in country_results.items():
        for _, row in result.iterrows():
            if row["Produktnamn"] == "TOTAL":
                continue
            cur.execute(
                "INSERT INTO results (upload_id, delivery_country, product_name, quantity, amount) VALUES (?, ?, ?, ?, ?)",
                (upload_id, country, row["Produktnamn"], row["Antal produkter"], row["Summa RowTotal (SEK)"]),
            )

    con.commit()
    con.close()


init_db()
products = load_list(PRODUCTS_PATH, DEFAULT_PRODUCTS)
freights = load_list(FREIGHTS_PATH, DEFAULT_FREIGHTS)

if "BRING Libero FI" not in freights:
    freights.append("BRING Libero FI")
    save_list(FREIGHTS_PATH, freights)

st.title("📊 Libero försäljningsrapport")
st.caption("Ladda upp en Excel-fil för att räkna ihop antal produkter och försäljning per produkt och leveransland.")

with st.sidebar:
    st.header("Inloggning")
    user_name = st.text_input("Ditt namn", value="")

    st.divider()
    st.header("Produkter")
    product_editor = st.data_editor(
        pd.DataFrame({"Produktnamn": products}),
        num_rows="dynamic",
        use_container_width=True,
        key="product_editor",
    )
    if st.button("Spara produktlista"):
        new_products = [p.strip() for p in product_editor["Produktnamn"].dropna().tolist() if p.strip()]
        save_list(PRODUCTS_PATH, new_products)
        st.success("Produktlistan är sparad.")
        st.rerun()

    st.divider()
    st.header("Fraktsätt")
    st.caption("Alla namn här räknas ihop till Frakter. Skriv namnet exakt som i Excel-filen.")
    freight_editor = st.data_editor(
        pd.DataFrame({"Fraktnamn": freights}),
        num_rows="dynamic",
        use_container_width=True,
        key="freight_editor",
    )
    if st.button("Spara fraktsätt"):
        new_freights = [p.strip() for p in freight_editor["Fraktnamn"].dropna().tolist() if p.strip()]
        save_list(FREIGHTS_PATH, new_freights)
        st.success("Fraktlistan är sparad. Ladda upp Excel-filen igen för att se den uppdaterade beräkningen.")
        st.rerun()

tab1, tab2 = st.tabs(["Ny rapport", "Sparade rapporter"])

with tab1:
    uploaded = st.file_uploader("Ladda upp Excel-fil", type=["xlsx", "xls"])

    if uploaded is not None:
        try:
            df = read_excel(uploaded)
            country_results, unknown, totals, countries, country_totals = calculate(df, products, freights)

            if unknown:
                st.warning("Okända produktnamn hittades och ingår inte i någon rad: " + ", ".join(unknown))

            if not countries:
                st.warning("Inga leveransländer hittades i kolumnen DeliveryCountry.")

            c1, c2, c3 = st.columns(3)
            c1.metric("Antal leveransländer", len(countries))
            c2.metric("Totalt antal produkter", format_number(totals["quantity"]))
            c3.metric("Total försäljning", f"{format_number(totals['amount'])} SEK")

            st.subheader("Total per leveransland")
            for _, row in country_totals.iterrows():
                country = row["Leveransland"]
                quantity = int(row["Antal produkter"])
                amount = int(row["Summa RowTotal (SEK)"])

                col_country, col_qty, col_amount, col_copy_qty, col_copy_amount = st.columns([3, 2, 2, 1, 1])
                col_country.write(f"**{country}**")
                col_qty.write(format_number(quantity))
                col_amount.write(format_number(amount))
                copy_to_clipboard(str(quantity), f"country_qty_{country}")
                copy_to_clipboard(str(amount), f"country_amount_{country}")

            st.subheader("Resultat per leveransland")
            for country in countries:
                result = country_results[country]
                with st.container(border=True):
                    st.markdown(f"### {country}")

                    for _, row in result.iterrows():
                        product = row["Produktnamn"]
                        quantity = int(row["Antal produkter"])
                        amount = int(row["Summa RowTotal (SEK)"])

                        col_product, col_qty, col_amount, col_copy_qty, col_copy_amount = st.columns([3, 2, 2, 1, 1])
                        col_product.write(f"**{product}**")
                        col_qty.write(format_number(quantity))
                        col_amount.write(format_number(amount))
                        copy_to_clipboard(str(quantity), f"{country}_qty_{product}")
                        copy_to_clipboard(str(amount), f"{country}_amount_{product}")

            if st.button("Spara rapporten"):
                if not user_name.strip():
                    st.error("Skriv ditt namn i sidomenyn innan du sparar.")
                else:
                    save_result(uploaded.name, user_name.strip(), country_results)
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
                "SELECT delivery_country, product_name, quantity, amount FROM results WHERE upload_id = ? ORDER BY delivery_country, product_name",
                con,
                params=(selected_id,),
            )
            details.columns = ["Leveransland", "Produktnamn", "Antal produkter", "Summa RowTotal (SEK)"]
            st.subheader(f"Rapport {selected_id}")

            for country in details["Leveransland"].unique():
                country_details = details[details["Leveransland"] == country].drop(columns=["Leveransland"])
                total_row = pd.DataFrame([{
                    "Produktnamn": "TOTAL",
                    "Antal produkter": int(country_details["Antal produkter"].sum()),
                    "Summa RowTotal (SEK)": int(country_details["Summa RowTotal (SEK)"].sum()),
                }])
                country_details = pd.concat([country_details, total_row], ignore_index=True)

                with st.container(border=True):
                    st.markdown(f"### {country}")
                    for _, row in country_details.iterrows():
                        product = row["Produktnamn"]
                        quantity = int(row["Antal produkter"])
                        amount = int(row["Summa RowTotal (SEK)"])

                        col_product, col_qty, col_amount, col_copy_qty, col_copy_amount = st.columns([3, 2, 2, 1, 1])
                        col_product.write(f"**{product}**")
                        col_qty.write(format_number(quantity))
                        col_amount.write(format_number(amount))
                        copy_to_clipboard(str(quantity), f"saved_{selected_id}_{country}_qty_{product}")
                        copy_to_clipboard(str(amount), f"saved_{selected_id}_{country}_amount_{product}")

    con.close()    
