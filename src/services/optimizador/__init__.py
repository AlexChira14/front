"""Optimizador de elegibilidad de carteras pignoradas.

- datos.py     Fuente de datos: PostgreSQL (modelos SQLAlchemy) o, si no hay conexión, los JSON de data/optimizador.
- motor.py     Similitud entre activos, selección de sustituciones y comentarios del optimizador.
- cargas.py    Lectura y persistencia de las carteras subidas en CSV.
- semilla.py   Generador determinista de los datos de demostración (mismas columnas que las tablas).
- cargar_bbdd.py  Vuelca los JSON de data/optimizador en PostgreSQL.
"""
