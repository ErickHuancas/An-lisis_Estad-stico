import json
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st


st.set_page_config(
    page_title="AGRODATA · ENA 2024",
    page_icon="🌱",
    layout="wide",
    initial_sidebar_state="auto"
)

st.markdown(
    """
    <style>
        .block-container { padding-top: 2.3rem; padding-bottom: 2.3rem; }
        div[data-testid="stMetric"] {
            background-color: var(--secondary-background-color);
            border: 1px solid rgba(128, 128, 128, 0.25);
            padding: 10px 14px;
            border-radius: 10px;
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.55rem !important;
        }

        /* Ajustes específicos para tablets y celulares (no afecta PC) */
        @media (max-width: 768px) {
            .block-container {
                padding-top: 1.2rem;
                padding-left: 0.75rem;
                padding-right: 0.75rem;
            }
            /* KPIs en cuadrícula 2x2 */
            div[data-testid="stHorizontalBlock"]:first-of-type {
                display: grid !important;
                grid-template-columns: repeat(2, 1fr) !important;
                gap: 0.6rem !important;
            }
            div[data-testid="stHorizontalBlock"]:first-of-type > div:first-child {
                grid-column: 1 / -1 !important;
            }
            /* Fuerza que las columnas principales ocupen todo el ancho en celular */
            div[data-testid="stHorizontalBlock"]:not(:first-of-type) {
                flex-direction: column !important;
            }
            div[data-testid="stHorizontalBlock"]:not(:first-of-type) > div[data-testid="column"],
            div[data-testid="stHorizontalBlock"]:not(:first-of-type) > div[data-testid="stColumn"] {
                width: 100% !important;
                min-width: 100% !important;
                max-width: 100% !important;
                flex: 1 1 100% !important;
            }
            div[data-testid="stMetric"] {
                padding: 8px 10px;
            }
            div[data-testid="stMetricValue"] {
                font-size: 1.2rem !important;
            }
        }
    </style>
    """,
    unsafe_allow_html=True,
)


# CONFIGURACIÓN DE DATOS

BASE_DIR = Path(__file__).resolve().parent.parent

data_gn = BASE_DIR / "data" / "raw" / "03_CAP200AB.parquet"
data_fert = BASE_DIR / "data" / "raw" / "08_CAP300AB.parquet"
data_cat = BASE_DIR / "data" / "raw" / "CARATULA.parquet"

DEPTOS_OBJETIVO = ["PIURA", "LAMBAYEQUE", "LA LIBERTAD", "ANCASH"]


def limpiar_texto_utf8(valor):
    """Repara textos con doble codificación."""

    reemplazos = {
        "Ã‘": "Ñ", "Ã±": "ñ",
        "Ã\x81": "Á", "Ã¡": "á",
        "Ã‰": "É", "Ã©": "é",
        "Ã\x8d": "Í", "Ã­": "í",
        "Ã“": "Ó", "Ã³": "ó",
        "Ãš": "Ú", "Ãº": "ú",
        "Â": ""
    }

    def _reparar(v):
        if not isinstance(v, str):
            return v

        try:
            v = v.encode("latin1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass

        for mal, bien in reemplazos.items():
            v = v.replace(mal, bien)

        return v.strip()

    if isinstance(valor, pd.Series):
        return valor.apply(_reparar)

    return _reparar(valor)


@st.cache_data
def cargar_datos(ruta_cap, ruta_car, ruta_fert):
    df_cap = pd.read_parquet(ruta_cap)
    df_car = pd.read_parquet(ruta_car)
    df_fert = pd.read_parquet(ruta_fert)

    cols_texto = ["NOMBREDD", "NOMBREPV", "NOMBREDI", "P204_NOM"]

    for df in (df_cap, df_car):
        for col in cols_texto:
            if col in df.columns:
                df[col] = limpiar_texto_utf8(df[col]).astype(str).str.strip()

        df["NOMBREDD"] = df["NOMBREDD"].str.upper().str.replace("Á", "A")

    # Filtrar los departamentos del corredor norte.
    df_cap = df_cap[df_cap["NOMBREDD"].isin(DEPTOS_OBJETIVO)].copy()
    df_car = df_car[df_car["NOMBREDD"].isin(DEPTOS_OBJETIVO)].copy()

    # Incorporar coordenadas geográficas.
    llaves = ["NSEGM", "ID_PROD", "UA"]

    for k in llaves:
        df_cap[k] = df_cap[k].astype(str).str.strip()
        df_car[k] = df_car[k].astype(str).str.strip()

    col_lat = next((c for c in df_car.columns if "LAT" in c.upper()), None)
    col_lon = next((c for c in df_car.columns if "LON" in c.upper()), None)

    if col_lat and col_lon:
        coords = (
            df_car[llaves + [col_lat, col_lon]]
            .drop_duplicates(subset=llaves)
            .rename(columns={
                col_lat: "LATITUD",
                col_lon: "LONGITUD"
            })
        )

        df_cap = df_cap.merge(coords, on=llaves, how="left")

        df_cap["LATITUD"] = pd.to_numeric(
            df_cap["LATITUD"], errors="coerce"
        )
        df_cap["LONGITUD"] = pd.to_numeric(
            df_cap["LONGITUD"], errors="coerce"
        )

    # Incorporar información de fertilizantes y abonos.
    for k in llaves:
        df_fert[k] = df_fert[k].astype(str).str.strip()

    df_fert = df_fert[
        llaves + ["P301A_13", "P301A_14"]
    ].copy()

    for col in ["P301A_13", "P301A_14"]:
        df_fert[col] = pd.to_numeric(
            df_fert[col], errors="coerce"
        )

    if df_fert.duplicated(subset=llaves).any():
        raise ValueError(
            "Existen llaves duplicadas en 08_CAP300AB.parquet. "
            "Es necesario revisar la relación entre los archivos."
        )

    df_cap = df_cap.merge(
        df_fert,
        on=llaves,
        how="left",
        validate="many_to_one"
    )

    # Calcular producción en toneladas.
    df_cap["Produccion_t"] = (
        pd.to_numeric(df_cap["P219_EQUIV_KG"], errors="coerce") / 1000.0
    )

    # Reconstruir superficie sembrada.
    ent = pd.to_numeric(
        df_cap["P210_SUP_1"], errors="coerce"
    ).fillna(0)

    dec_str = (
        df_cap["P210_SUP_2"]
        .fillna("0")
        .astype(str)
        .str.strip()
        .str.replace(r"[^0-9]", "", regex=True)
        .str.ljust(3, "0")
        .str[:3]
    )

    dec = pd.to_numeric(
        dec_str, errors="coerce"
    ).fillna(0) / 1000.0

    df_cap["Superficie_ha"] = ent + dec

    # Normalizar códigos geográficos.
    df_cap["CCDD"] = (
        df_cap["CCDD"]
        .astype(str)
        .str.split(".")
        .str[0]
        .str.strip()
        .str.zfill(2)
    )

    df_cap["CCPP"] = (
        df_cap["CCPP"]
        .astype(str)
        .str.split(".")
        .str[0]
        .str.strip()
        .str.zfill(2)
    )

    # Convertir factores de afectación a valores numéricos.
    for i in range(1, 9):
        col_f = f"P223B_{i}"

        if col_f in df_cap.columns:
            df_cap[col_f] = pd.to_numeric(
                df_cap[col_f], errors="coerce"
            ).fillna(0)

    return df_cap


@st.cache_data
def cargar_geojson(ruta):
    with open(ruta, "r", encoding="utf-8") as f:
        data = json.load(f)

    for feat in data.get("features", []):
        props = feat.get("properties", {})

        for k, v in props.items():
            if isinstance(v, str):
                props[k] = limpiar_texto_utf8(v)

        ccdd_val = str(
            props.get("CCDD") or props.get("IDDPTO") or ""
        ).strip().zfill(2)

        props["KEY_DEP_NORM"] = ccdd_val

        if "IDPROV" in props and props["IDPROV"]:
            idprov_val = str(props["IDPROV"]).strip().zfill(4)

        elif "CCDD" in props and "CCPP" in props:
            idprov_val = (
                str(props["CCDD"]).strip().zfill(2)
                + str(props["CCPP"]).strip().zfill(2)
            )

        else:
            idprov_val = str(
                props.get("CODPROV", "")
            ).strip().zfill(4)

        props["KEY_PROV_NORM"] = idprov_val

    return data


datos = cargar_datos(data_gn, data_cat, data_fert)

geojson_dep = cargar_geojson(
    BASE_DIR / "data" / "processed" / "LIM_DEPARTAMENTAL_PERU_MIN.json"
)

geojson_prov = cargar_geojson(
    BASE_DIR / "data" / "processed" / "LIM_PROVINCIAL_PERU.json"
)


# FILTROS

st.sidebar.header("FILTROS")

departamentos_disp = ["Todos"] + sorted(
    datos["NOMBREDD"].dropna().unique().tolist()
)

departamento = st.sidebar.selectbox(
    "Departamento",
    departamentos_disp
)

if departamento == "Todos":
    provincia = st.sidebar.selectbox(
        "Provincia",
        ["Todas"],
        disabled=True
    )

    df_filtrado = datos.copy()

else:
    provincias_disp = ["Todas"] + sorted(
        datos[datos["NOMBREDD"] == departamento]["NOMBREPV"]
        .dropna()
        .unique()
        .tolist()
    )

    provincia = st.sidebar.selectbox(
        "Provincia",
        provincias_disp
    )

    df_filtrado = datos[
        datos["NOMBREDD"] == departamento
    ].copy()

    if provincia != "Todas":
        df_filtrado = df_filtrado[
            df_filtrado["NOMBREPV"] == provincia
        ]

top6_cultivos = (
    df_filtrado["P204_NOM"]
    .dropna()
    .value_counts()
    .head(6)
    .index
    .tolist()
)

cultivos_disp = ["Todos"] + top6_cultivos

cultivo = st.sidebar.selectbox(
    "Cultivo",
    cultivos_disp
)

if cultivo != "Todos":
    df_filtrado = df_filtrado[
        df_filtrado["P204_NOM"] == cultivo
    ]

indicador = st.sidebar.selectbox(
    "Indicador",
    ["Producción (t)", "Superficie (ha)", "Registros"]
)

mostrar_puntos = st.sidebar.checkbox(
    "Mostrar puntos en el mapa",
    value=True
)

col_metrica = {
    "Producción (t)": "Produccion_t",
    "Superficie (ha)": "Superficie_ha",
    "Registros": "Produccion_t",
}[indicador]

agg_func = "count" if indicador == "Registros" else "sum"

unidad_str = (
    "t" if indicador == "Producción (t)"
    else "ha" if indicador == "Superficie (ha)"
    else "reg."
)


# INDICADORES PRINCIPALES

col_titulo, kpi1, kpi2, kpi3, kpi4 = st.columns(
    [2.0, 1, 1, 1, 1.15]
)

with col_titulo:
    st.markdown("## 🌱 AGRODATA")

    if departamento == "Todos":
        st.caption(
            "Análisis agrícola · ENA 2024 · "
            "Corredor Norte (Piura, Lambayeque, La Libertad, Áncash)"
        )

    else:
        sub_ubic = (
            f"{provincia} · {departamento}"
            if provincia != "Todas"
            else departamento
        )

        st.caption(
            f"Análisis agrícola · ENA 2024 · **{sub_ubic}**"
        )

n_deptos = df_filtrado["NOMBREDD"].nunique()
n_provs = df_filtrado["NOMBREPV"].nunique()
n_cultivos = df_filtrado["P204_NOM"].nunique()

valor_total = (
    len(df_filtrado)
    if indicador == "Registros"
    else df_filtrado[col_metrica].sum()
)

kpi1.metric("Departamentos", f"{n_deptos:02d}")
kpi2.metric("Provincias", f"{n_provs:02d}")
kpi3.metric("Cultivos", f"{n_cultivos}")

kpi4.metric(
    indicador,
    f"{valor_total:,.0f} {unidad_str}"
    if indicador != "Registros"
    else f"{valor_total:,}"
)

if df_filtrado.empty:
    st.warning("No hay datos para esta combinación de filtros.")
    st.stop()


# DISTRIBUCIÓN PRINCIPAL

col_mapa, col_centro, col_derecha = st.columns(
    [1.25, 1, 1.05]
)


# MAPA AGRÍCOLA

with col_mapa:
    st.markdown("**Mapa agrícola**")

    fig_mapa = go.Figure()

    peru_ids = [
        f["properties"]["KEY_DEP_NORM"]
        for f in geojson_dep["features"]
    ]

    fig_mapa.add_trace(
        go.Choroplethmap(
            geojson=geojson_dep,
            locations=peru_ids,
            z=[0] * len(peru_ids),
            featureidkey="properties.KEY_DEP_NORM",
            colorscale=[
                [0, "#1E293B"],
                [1, "#1E293B"]
            ],
            showscale=False,
            marker_line_color="#475569",
            marker_line_width=0.9,
            hoverinfo="skip",
        )
    )

    if departamento == "Todos":
        resumen_geo = (
            df_filtrado.groupby(
                ["CCDD", "NOMBREDD"]
            )[col_metrica]
            .agg(agg_func)
            .reset_index(name="Valor")
        )

        fig_mapa.add_trace(
            go.Choroplethmap(
                geojson=geojson_dep,
                locations=resumen_geo["CCDD"],
                z=resumen_geo["Valor"],
                featureidkey="properties.KEY_DEP_NORM",
                text=resumen_geo["NOMBREDD"],
                colorscale="Greens",
                showscale=False,
                marker_opacity=0.85,
                marker_line_color="#86EFAC",
                marker_line_width=1.4,
                hovertemplate=(
                    "<b>%{text}</b><br>"
                    "%{z:,.1f} " + unidad_str +
                    "<extra></extra>"
                ),
            )
        )

        centro_mapa = dict(lat=-9.3, lon=-75.5)
        zoom_mapa = 4.2

    else:
        resumen_geo = (
            df_filtrado.groupby(
                ["CCDD", "CCPP", "NOMBREPV"]
            )[col_metrica]
            .agg(agg_func)
            .reset_index(name="Valor")
        )

        resumen_geo["IDPROV"] = (
            resumen_geo["CCDD"] + resumen_geo["CCPP"]
        )

        ccdd_sel = df_filtrado["CCDD"].iloc[0]

        features_filtradas = [
            f for f in geojson_prov["features"]
            if f["properties"]["KEY_PROV_NORM"].startswith(ccdd_sel)
        ]

        fig_mapa.add_trace(
            go.Choroplethmap(
                geojson={
                    "type": "FeatureCollection",
                    "features": features_filtradas
                },
                locations=resumen_geo["IDPROV"],
                z=resumen_geo["Valor"],
                featureidkey="properties.KEY_PROV_NORM",
                text=resumen_geo["NOMBREPV"],
                colorscale="Greens",
                showscale=False,
                marker_opacity=0.85,
                marker_line_color="#86EFAC",
                marker_line_width=1.4,
                hovertemplate=(
                    "<b>%{text}</b><br>"
                    "%{z:,.1f} " + unidad_str +
                    "<extra></extra>"
                ),
            )
        )

        centro_mapa = dict(
            lat=df_filtrado["LATITUD"].mean(),
            lon=df_filtrado["LONGITUD"].mean()
        )

        zoom_mapa = 7.8 if provincia != "Todas" else 6.4

    if mostrar_puntos and "LATITUD" in df_filtrado.columns:
        df_pts = df_filtrado.dropna(
            subset=["LATITUD", "LONGITUD"]
        )

        df_pts = df_pts[
            df_pts["LATITUD"].between(-19, 0)
            & df_pts["LONGITUD"].between(-82, -68)
        ]

        if not df_pts.empty:
            pts_agrup = (
                df_pts.groupby(
                    ["LATITUD", "LONGITUD", "NOMBREPV", "NOMBREDI"],
                    dropna=False
                )
                .agg(
                    Valor=(col_metrica, agg_func),
                    Cultivos=(
                        "P204_NOM",
                        lambda x: ", ".join(x.dropna().unique()[:3])
                    ),
                )
                .reset_index()
            )

            fig_mapa.add_trace(
                go.Scattermap(
                    lat=pts_agrup["LATITUD"],
                    lon=pts_agrup["LONGITUD"],
                    mode="markers",
                    name="Puntos ENA",
                    marker=dict(
                        size=6,
                        color="#EF4444",
                        opacity=0.85
                    ),
                    customdata=pts_agrup[
                        ["NOMBREPV", "NOMBREDI", "Cultivos", "Valor"]
                    ],
                    hovertemplate=(
                        "<b>%{customdata[0]} - %{customdata[1]}</b><br>"
                        "Cultivos: %{customdata[2]}<br>"
                        f"{indicador}: "
                        "%{customdata[3]:,.1f} "
                        + unidad_str +
                        "<extra></extra>"
                    ),
                )
            )

    fig_mapa.update_layout(
        map=dict(
            style="carto-darkmatter",
            center=centro_mapa,
            zoom=zoom_mapa
        ),
        height=540,
        margin=dict(r=0, t=5, l=0, b=0),
        showlegend=False,
    )

    st.plotly_chart(
        fig_mapa,
        use_container_width=True,
        config={"scrollZoom": True}
    )


# ANÁLISIS TERRITORIAL Y CULTIVOS

with col_centro:
    if departamento == "Todos":
        nivel_1 = "NOMBREDD"
        titulo_1 = f"{indicador} por departamento"

    elif provincia == "Todas":
        nivel_1 = "NOMBREPV"
        titulo_1 = f"{indicador} por provincia"

    else:
        nivel_1 = "NOMBREDI"
        titulo_1 = f"{indicador} por distrito"

    st.markdown(f"**{titulo_1}**")

    df_terr = (
        df_filtrado.groupby(nivel_1)[col_metrica]
        .agg(agg_func)
        .reset_index(name="Valor")
        .sort_values("Valor", ascending=False)
        .head(6)
    )

    fig_terr = px.bar(
        df_terr.sort_values("Valor", ascending=True),
        x="Valor",
        y=nivel_1,
        orientation="h",
        color_discrete_sequence=["#2E7D32"],
    )

    fig_terr.update_layout(
        height=230,
        margin=dict(r=10, t=5, l=0, b=10),
        xaxis_title=None,
        yaxis_title=None,
    )

    st.plotly_chart(
        fig_terr,
        use_container_width=True,
        config={"displayModeBar": False}
    )

    if cultivo == "Todos":
        st.markdown("**Principales cultivos (Superficie ha)**")

        df_cult = (
            df_filtrado.groupby("P204_NOM")["Superficie_ha"]
            .sum()
            .reset_index(name="Valor")
            .sort_values("Valor", ascending=False)
            .head(6)
        )

        eje_y_cult = "P204_NOM"

    else:
        st.markdown(
            f"**Distritos líderes · {cultivo.title()} ({unidad_str})**"
        )

        df_cult = (
            df_filtrado.groupby("NOMBREDI")[col_metrica]
            .agg(agg_func)
            .reset_index(name="Valor")
            .sort_values("Valor", ascending=False)
            .head(6)
        )

        eje_y_cult = "NOMBREDI"

    fig_cult = px.bar(
        df_cult.sort_values("Valor", ascending=True),
        x="Valor",
        y=eje_y_cult,
        orientation="h",
        color_discrete_sequence=["#66BB6A"],
    )

    fig_cult.update_layout(
        height=240,
        margin=dict(r=10, t=5, l=0, b=0),
        xaxis_title=None,
        yaxis_title=None,
    )

    st.plotly_chart(
        fig_cult,
        use_container_width=True,
        config={"displayModeBar": False}
    )


# CLASIFICACIÓN DE USO DE FERTILIZANTES Y ABONOS

df_uso = df_filtrado[
    df_filtrado["P301A_13"].isin([1, 2])
    & df_filtrado["P301A_14"].isin([1, 2])
].copy()

condiciones = [
    (df_uso["P301A_14"] == 2) & (df_uso["P301A_13"] == 1),
    (df_uso["P301A_14"] == 1) & (df_uso["P301A_13"] == 2),
    (df_uso["P301A_14"] == 1) & (df_uso["P301A_13"] == 1),
    (df_uso["P301A_14"] == 2) & (df_uso["P301A_13"] == 2)
]

categorias = [
    "Fertilizantes",
    "Abonos",
    "Ambos",
    "Ninguno"
]

df_uso["Categoria"] = pd.Series(
    pd.NA,
    index=df_uso.index,
    dtype="object"
)

for condicion, categoria in zip(condiciones, categorias):
    df_uso.loc[condicion, "Categoria"] = categoria

df_uso_resumen = (
    df_uso["Categoria"]
    .value_counts()
    .reindex(categorias, fill_value=0)
    .reset_index()
)

df_uso_resumen.columns = [
    "Categoría",
    "Incidencias"
]


# FACTORES DE AFECTACIÓN Y RESUMEN

with col_derecha:
    st.markdown("**Factores de afectación**")

    c_sequia = int(
        (df_filtrado.get("P223B_1", 0) == 1).sum()
    )

    c_lluvias = int(
        (df_filtrado.get("P223B_6", 0) == 1).sum()
    )

    c_plagas = int(
        (df_filtrado.get("P223B_7", 0) == 1).sum()
    )

    cols_otros = [
        c for c in [
            "P223B_2",
            "P223B_3",
            "P223B_4",
            "P223B_5",
            "P223B_8"
        ]
        if c in df_filtrado.columns
    ]

    c_otros = (
        int((df_filtrado[cols_otros].eq(1).any(axis=1)).sum())
        if cols_otros
        else 0
    )

    df_afect = pd.DataFrame({
        "Factor": ["Sequía", "Plagas", "Lluvias", "Otros"],
        "Casos": [c_sequia, c_plagas, c_lluvias, c_otros],
    })

    df_afect = df_afect[
        df_afect["Casos"] > 0
    ]

    if not df_afect.empty:
        fig_donut = px.pie(
            df_afect,
            names="Factor",
            values="Casos",
            hole=0.55,
            color="Factor",
            color_discrete_map={
                "Sequía": "#D97706",
                "Plagas": "#475569",
                "Lluvias": "#2E7D32",
                "Otros": "#94A3B8",
            },
        )

        fig_donut.update_traces(
            textposition="inside",
            textinfo="percent",
            textfont=dict(color="white", size=11),
            insidetextorientation="horizontal",
        )

        fig_donut.update_layout(
            height=245,
            margin=dict(r=10, t=35, l=10, b=5),
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="center",
                x=0.5,
                font=dict(size=10)
            ),
        )

        st.plotly_chart(
            fig_donut,
            use_container_width=True,
            config={"displayModeBar": False}
        )

    else:
        st.info(
            "Sin registros de afectación climática o plagas en esta selección."
        )

# Gráfico de uso de fertilizantes y abonos.
    st.markdown("**Uso de fertilizantes y abonos**")

    if df_uso_resumen["Incidencias"].sum() > 0:
        fig_uso = px.pie(
            df_uso_resumen,
            names="Categoría",
            values="Incidencias",
            hole=0.55,
            color="Categoría",
            color_discrete_map={
                "Fertilizantes": "#2E7D32",
                "Abonos": "#66BB6A",
                "Ambos": "#1E40AF",
                "Ninguno": "#94A3B8"
            }
        )

        fig_uso.update_traces(
            textposition="inside",
            textinfo="percent",
            textfont=dict(color="white", size=11),
            insidetextorientation="horizontal",
        )

        fig_uso.update_layout(
            height=245,
            margin=dict(r=10, t=35, l=10, b=5),
            legend=dict(
                orientation="h",
                yanchor="bottom",
                y=1.02,
                xanchor="center",
                x=0.5,
                font=dict(size=10)
            )
        )

        st.plotly_chart(
            fig_uso,
            use_container_width=True,
            config={"displayModeBar": False}
        )

    else:
        st.info(
            "No hay registros válidos de uso de fertilizantes o abonos."
        )

    # Resumen territorial.
    st.markdown("**Resumen provincial**")

    grupo_tabla = (
        ["NOMBREDD", "NOMBREPV"]
        if departamento == "Todos"
        else ["NOMBREPV", "NOMBREDI"]
    )

    resumen_prov = (
        df_filtrado.groupby(
            grupo_tabla + ["P204_NOM"]
        )[col_metrica]
        .agg(agg_func)
        .reset_index(name="Valor")
        .sort_values("Valor", ascending=False)
    )

    if departamento == "Todos":
        top_por_depto = (
            resumen_prov
            .drop_duplicates(subset=["NOMBREDD"])
            .head(4)
        )

        tabla_final = top_por_depto[
            ["NOMBREDD", "NOMBREPV", "P204_NOM"]
        ].rename(
            columns={
                "NOMBREDD": "Departamento",
                "NOMBREPV": "Provincia líder",
                "P204_NOM": "Cultivo destacado",
            }
        )

    else:
        top_prov = (
            resumen_prov
            .drop_duplicates(subset=[grupo_tabla[1]])
            .head(5)
        )

        tabla_final = top_prov[
            [grupo_tabla[0], grupo_tabla[1], "P204_NOM"]
        ].rename(
            columns={
                grupo_tabla[0]: "Provincia",
                grupo_tabla[1]: "Distrito",
                "P204_NOM": "Cultivo destacado",
            }
        )

    st.dataframe(
        tabla_final,
        hide_index=True,
        use_container_width=True,
        height=175,
        column_config={
            "Departamento": st.column_config.TextColumn("Depto.", width="small"),
            "Provincia líder": st.column_config.TextColumn("Provincia", width="medium"),
            "Cultivo destacado": st.column_config.TextColumn("Cultivo líder", width="medium"),
        }
    )