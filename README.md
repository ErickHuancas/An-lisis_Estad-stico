# 🌱 AGRODATA · ENA 2024 — Corredor Norte del Perú

Dashboard interactivo desarrollado en **Python** y **Streamlit** para el análisis geoespacial, productivo y de insumos de la **Encuesta Nacional Agropecuaria (ENA) 2024** del INEI, enfocado en los departamentos de **Piura, Lambayeque, La Libertad y Áncash**.

---

## 🚀 Características principales

- **Pipeline ETL & Caché en RAM (`@st.cache_data`):** Saneamiento de codificación UTF-8, conversión de unidades (`Produccion_t`, `Superficie_ha`), normalización de códigos de ubigeo (`CCDD`, `CCPP`) y persistencia en memoria para respuestas instantáneas.
- **Integración Relacional (`many_to_one`):** Fusión de los capítulos `03_CAP200AB` (cultivos, producción y afectaciones), `CARATULA` (coordenadas GPS) y `08_CAP300AB` (uso de fertilizantes y abonos) mediante la llave compuesta `NSEGM + ID_PROD + UA`.
- **Filtrado Reactivo en Cascada:** Selección dinámica por Departamento, Provincia, Top-6 de cultivos contextuales e indicador (`Producción (t)`, `Superficie (ha)` o `Registros`).
- **Visualización Geoespacial y Analítica:** Mapa coroplético departamental/provincial con capa de puntos georreferenciados, rankings territoriales, análisis de afectaciones climáticas/plagas y distribución de uso de fertilizantes y abonos.

---

## 📁 Estructura del repositorio

```text
agrodata-ena2024/
├── requirements.txt
├── README.md
├── scripts/
│   └── app.py
└── data/
    ├── raw/
    │   ├── 03_CAP200AB.parquet
    │   ├── 08_CAP300AB.parquet
    │   └── CARATULA.parquet
    └── processed/
        ├── LIM_DEPARTAMENTAL_PERU_MIN.json
        └── LIM_PROVINCIAL_PERU.json