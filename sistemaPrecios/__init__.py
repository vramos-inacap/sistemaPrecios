# PyMySQL es un conector MySQL escrito 100% en Python: se instala sin
# compiladores en Windows y se registra como reemplazo de "mysqlclient".
try:
    import pymysql

    pymysql.install_as_MySQLdb()
except ImportError:  # pragma: no cover - solo si se usa SQLite
    pass
